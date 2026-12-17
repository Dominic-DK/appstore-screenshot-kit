"""Universal iOS Simulator build adapters, deterministic source hashing, and disk headroom guard."""

from __future__ import annotations

from dataclasses import dataclass
import fnmatch
import json
import os
from pathlib import Path
import plistlib
import shutil
import signal
import subprocess
from typing import Any

from .runtime_guard import utc_now
from .schema import BuildAdapterConfig, sha256_file

SAFE_ENV_KEYS = {
    "PATH",
    "HOME",
    "USER",
    "LOGNAME",
    "TMPDIR",
    "SHELL",
    "LANG",
    "DEVELOPER_DIR",
    "SDKROOT",
    "__CF_USER_TEXT_ENCODING",
    "PUB_CACHE",
    "FLUTTER_ROOT",
    "NODE_BINARY",
}

DEFAULT_EXCLUDES = (
    ".git/**",
    ".derivedData/**",
    "build/**",
    "Build/**",
    "Pods/**",
    "node_modules/**",
    ".DS_Store",
    "**/__pycache__/**",
)


@dataclass
class BuildReceipt:
    adapter_kind: str
    app_bundle_path: str
    source_sha256: dict[str, str]
    executable_sha256: str
    debug_dylib_sha256: str | None
    built_at: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "adapter_kind": self.adapter_kind,
            "app_bundle_path": self.app_bundle_path,
            "source_sha256": self.source_sha256,
            "executable_sha256": self.executable_sha256,
            "debug_dylib_sha256": self.debug_dylib_sha256,
            "built_at": self.built_at,
        }


def check_disk_headroom(path: Path, min_free_gb: float = 15.0) -> dict[str, float]:
    """Fail closed before Xcode/simulator builds if local disk headroom is below safety floor."""
    probe = path if path.exists() else path.parent
    while not probe.exists() and probe != probe.parent:
        probe = probe.parent
    usage = shutil.disk_usage(probe)
    free_gb = round(usage.free / (1024**3), 2)
    total_gb = round(usage.total / (1024**3), 2)
    if free_gb < min_free_gb:
        raise RuntimeError(
            f"Insufficient disk space ({free_gb:.2f} GB free < {min_free_gb:.1f} GB required) at {probe}"
        )
    return {"free_gb": free_gb, "total_gb": total_gb, "min_free_gb": min_free_gb}


def _is_excluded(rel_str: str, exclude_globs: tuple[str, ...]) -> bool:
    return any(fnmatch.fnmatch(rel_str, pat) or Path(rel_str).name.startswith(".") for pat in exclude_globs)


def compute_source_hashes(
    root: Path,
    watch_paths: list[str],
    exclude_globs: tuple[str, ...] = DEFAULT_EXCLUDES,
) -> dict[str, str]:
    """Compute sorted relative-path SHA-256 digests across watched source trees/files."""
    files: list[Path] = []
    for raw in watch_paths:
        target = Path(raw)
        target = target if target.is_absolute() else (root / target)
        if target.is_file():
            files.append(target)
        elif target.is_dir():
            for item in target.rglob("*"):
                if item.is_file():
                    rel = str(item.relative_to(root))
                    if not _is_excluded(rel, exclude_globs):
                        files.append(item)
    unique = sorted({p.resolve() for p in files})
    result: dict[str, str] = {}
    resolved_root = root.resolve()
    for p in unique:
        try:
            key = str(p.relative_to(resolved_root))
        except ValueError:
            key = str(p)
        result[key] = sha256_file(p)
    return result


def run_bounded(
    cmd: list[str],
    *,
    cwd: Path,
    timeout: int = 1200,
    log_path: Path | None = None,
    check: bool = True,
) -> str:
    """Execute a subprocess in its own process group with deterministic timeout and clean termination."""
    env = {k: v for k, v in os.environ.items() if k in SAFE_ENV_KEYS}
    log_file = log_path.open("w", encoding="utf-8") if log_path else None
    try:
        proc = subprocess.Popen(
            cmd,
            cwd=str(cwd),
            env=env,
            text=True,
            stdout=log_file or subprocess.PIPE,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
        try:
            stdout, _ = proc.communicate(timeout=timeout)
        except BaseException:
            try:
                os.killpg(proc.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                proc.wait()
            raise
        if check and proc.returncode != 0:
            tail = (stdout or f"see log {log_path}")[-1200:]
            raise RuntimeError(f"{cmd[0]} exited {proc.returncode}: {tail}")
        return stdout or ""
    finally:
        if log_file is not None:
            log_file.close()


def _locate_app_bundle(search_dir: Path, preferred_name: str | None = None) -> Path:
    if preferred_name:
        candidate = search_dir / (preferred_name if preferred_name.endswith(".app") else f"{preferred_name}.app")
        if candidate.is_dir():
            return candidate
    matches = sorted(search_dir.glob("*.app"))
    if matches:
        return matches[0]
    raise FileNotFoundError(f"Built .app bundle not found under {search_dir}")


def _hash_app_binaries(app_bundle: Path) -> tuple[str, str | None]:
    """Hash the real executable named by CFBundleExecutable, which often differs from the bundle's file name."""
    plist = app_bundle / "Info.plist"
    name = app_bundle.stem
    if plist.is_file():
        name = plistlib.loads(plist.read_bytes()).get("CFBundleExecutable") or name
    exe = app_bundle / name
    if not exe.is_file():
        raise FileNotFoundError(f"App executable {name!r} not found inside {app_bundle}")
    debug_dylib = app_bundle / f"{name}.debug.dylib"
    return sha256_file(exe), sha256_file(debug_dylib) if debug_dylib.is_file() else None


def find_adapter_problems(root: Path, adapter: BuildAdapterConfig) -> list[str]:
    """List build inputs that are missing, so a run stops before a long build or a silently disabled gate."""
    problems: list[str] = []

    def need_path(key: str, value: str | None) -> None:
        if not value:
            problems.append(f"adapter.{key} is not set (required for kind={adapter.kind!r})")
        elif not (root / value).exists():
            problems.append(f"adapter.{key} does not exist: {value}")

    def need_tool(name: str) -> None:
        if not shutil.which(name):
            problems.append(f"{name!r} is not on PATH (required for kind={adapter.kind!r})")

    kind = adapter.kind
    if kind in ("xcode", "react-native"):
        need_path("workspace" if adapter.workspace else "project", adapter.workspace or adapter.project)
    elif kind == "xcodegen":
        need_tool("xcodegen")
        need_path("xcodegen_spec", adapter.xcodegen_spec or "ios/project.yml")
    elif kind == "swiftpm":
        need_path("Package.swift", "Package.swift")
    elif kind == "flutter":
        need_tool(adapter.flutter_bin)
    elif kind == "prebuilt":
        need_path("prebuilt_app", adapter.prebuilt_app)
    if kind in ("xcode", "xcodegen", "swiftpm", "react-native"):
        need_tool("xcodebuild")
        if not adapter.scheme:
            problems.append(f"adapter.scheme is not set (required for kind={kind!r})")

    for watched in adapter.watch_paths:
        if not compute_source_hashes(root, [watched]):
            problems.append(f"adapter.watch_paths entry matches no files, so source drift would go unnoticed: {watched}")
    return problems


def build_commands_for_adapter(
    root: Path,
    adapter: BuildAdapterConfig,
    derived_data: Path,
) -> list[list[str]]:
    """Return ordered deterministic build commands for any supported iOS Simulator framework."""
    kind = adapter.kind.lower()
    if kind == "prebuilt":
        return []

    if kind == "flutter":
        return [[adapter.flutter_bin, "build", "ios", "--simulator", "--debug", "--no-codesign"]]

    cmds: list[list[str]] = []
    if kind == "xcodegen":
        spec = adapter.xcodegen_spec or "ios/project.yml"
        cmds.append(["xcodegen", "generate", "--spec", spec])

    if kind in ("xcode", "xcodegen", "swiftpm", "react-native"):
        cmd = ["xcodebuild", "build"]
        if adapter.workspace:
            cmd.extend(["-workspace", adapter.workspace])
        elif adapter.project:
            cmd.extend(["-project", adapter.project])
        if adapter.scheme:
            cmd.extend(["-scheme", adapter.scheme])
        cmd.extend(
            [
                "-configuration",
                adapter.configuration,
                "-destination",
                "generic/platform=iOS Simulator",
                "-derivedDataPath",
                str(derived_data),
                # Ad-hoc signing needs no account, and unlike CODE_SIGNING_ALLOWED=NO it keeps the App Group
                # entitlement that `simulator.app_group` depends on.
                "CODE_SIGN_IDENTITY=-",
                "CODE_SIGN_STYLE=Manual",
                "DEVELOPMENT_TEAM=",
                "PROVISIONING_PROFILE_SPECIFIER=",
            ]
        )
        if kind == "react-native":
            cmd.append("FORCE_BUNDLING=1")
        cmd.extend(adapter.extra_xcodebuild_args)
        cmds.append(cmd)
        return cmds

    raise ValueError(f"Unsupported build adapter kind: {adapter.kind!r}")


def build_or_verify_app(
    root: Path,
    adapter: BuildAdapterConfig,
    *,
    skip_build: bool = False,
    log_dir: Path | None = None,
    runner=run_bounded,
) -> BuildReceipt:
    """Build or verify a cached iOS Simulator .app with strict source & binary SHA-256 checks."""
    derived = Path(adapter.derived_data)
    derived = derived if derived.is_absolute() else (root / derived)
    derived.mkdir(parents=True, exist_ok=True)
    receipt_path = derived / "build-receipt.json"

    if not skip_build:
        check_disk_headroom(derived, adapter.min_free_disk_gb)
        for watched in adapter.watch_paths:
            if not compute_source_hashes(root, [watched]):
                raise FileNotFoundError(f"adapter.watch_paths entry matches no files: {watched}")
        before_hashes = compute_source_hashes(root, adapter.watch_paths)
        cmds = build_commands_for_adapter(root, adapter, derived)
        for idx, cmd in enumerate(cmds):
            log_path = (log_dir / f"build-{idx:02d}.log") if log_dir else None
            runner(cmd, cwd=root, timeout=1200, log_path=log_path, check=True)
        after_hashes = compute_source_hashes(root, adapter.watch_paths)
        if before_hashes != after_hashes:
            raise RuntimeError("Source files changed during compilation; rerun once edits settle")

        if adapter.kind.lower() == "prebuilt":
            if not adapter.prebuilt_app:
                raise ValueError("adapter.prebuilt_app is required for kind='prebuilt'")
            app_path = Path(adapter.prebuilt_app)
            app_path = app_path if app_path.is_absolute() else (root / app_path)
            if not app_path.is_dir():
                raise FileNotFoundError(f"Prebuilt .app bundle not found: {app_path}")
        elif adapter.kind.lower() == "flutter":
            app_path = _locate_app_bundle(root / "build/ios/iphonesimulator", adapter.app_name or "Runner")
        else:
            products = derived / f"Build/Products/{adapter.configuration}-iphonesimulator"
            app_path = _locate_app_bundle(products, adapter.app_name)

        exe_sha, dylib_sha = _hash_app_binaries(app_path)
        receipt = BuildReceipt(
            adapter_kind=adapter.kind,
            app_bundle_path=str(app_path),
            source_sha256=before_hashes,
            executable_sha256=exe_sha,
            debug_dylib_sha256=dylib_sha,
            built_at=utc_now(),
        )
        tmp = receipt_path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(receipt.to_dict(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        tmp.replace(receipt_path)
        return receipt

    if not receipt_path.is_file():
        raise FileNotFoundError(f"Cannot --skip-build without existing build receipt: {receipt_path}")
    saved = json.loads(receipt_path.read_text(encoding="utf-8"))
    app_path = Path(saved["app_bundle_path"])
    if not app_path.is_dir():
        raise FileNotFoundError(f"Cached .app bundle missing: {app_path}")
    current_hashes = compute_source_hashes(root, adapter.watch_paths)
    if saved.get("source_sha256") != current_hashes:
        raise RuntimeError("Source hash drift detected since last build; rerun without --skip-build")
    exe_sha, dylib_sha = _hash_app_binaries(app_path)
    if saved.get("executable_sha256") != exe_sha or saved.get("debug_dylib_sha256") != dylib_sha:
        raise RuntimeError("Binary hash drift detected since last build; rerun without --skip-build")
    return BuildReceipt(**saved)


def clean_derived_intermediates(derived_data: Path) -> bool:
    """Remove bulky Xcode Build/Intermediates.noindex while preserving build-receipt.json."""
    intermediates = derived_data / "Build/Intermediates.noindex"
    if intermediates.is_dir():
        shutil.rmtree(intermediates)
        return True
    return False

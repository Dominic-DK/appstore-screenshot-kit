"""Bounded deterministic screenshot pipeline orchestrator agent with JSONL ledger and flock safety."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import fcntl
import json
import logging
from pathlib import Path
import time
from typing import Any
import uuid

from .adapters import check_disk_headroom, find_adapter_problems
from .backgrounds import process_backgrounds
from .blender_rig import (
    DEFAULT_RENDER_DIR,
    find_blender_executable,
    load_device_renders,
    pages_needing_devices,
    render_project_devices,
)
from .compositor import compose_family, design_problems
from .runtime_guard import SimulatorCrashError, capture_evidence, utc_now
from .schema import ProjectConfig, load_project_config
from .sheets import generate_review_sheets
from .simulator import capture_family
from .validator import validate_pack

logger = logging.getLogger("screenshot_kit.orchestrator")

STAGES: tuple[str, ...] = (
    "preflight",
    "copy_lock",
    "capture",
    "backgrounds",
    "render_3d",
    "compose",
    "sheets",
    "validate",
)

STAGE_AGENT_ROLES: dict[str, str] = {
    "preflight": "screenshot-engineer",
    "copy_lock": "screenshot-director",
    "capture": "screenshot-engineer",
    "backgrounds": "screenshot-compositor",
    "render_3d": "screenshot-compositor",
    "compose": "screenshot-compositor",
    "sheets": "screenshot-qa",
    "validate": "screenshot-qa",
}

# Only stages that talk to the simulator or Blender can fail by chance. The rest are deterministic, so
# running them again would only repeat the same error.
RETRYABLE_STAGES = frozenset({"capture", "render_3d"})


@dataclass
class StageResult:
    stage: str
    agent_id: str
    status: str  # completed | skipped | failed
    duration_sec: float
    detail: dict[str, Any] = field(default_factory=dict)
    error: str | None = None


@dataclass
class OrchestratorState:
    app_name: str
    config_path: str
    dry_run: bool
    design: str
    families: list[str]
    max_steps: int
    max_retries: int
    timeout_sec: int
    started_at: str
    preset: str | None = None
    run_id: str = ""
    finished_at: str | None = None
    status: str = "running"  # running | passed | dry_run | failed
    next_steps: list[str] = field(default_factory=list)
    stages: list[StageResult] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "app_name": self.app_name,
            "config_path": self.config_path,
            "dry_run": self.dry_run,
            "design": self.design,
            "preset": self.preset,
            "families": self.families,
            "max_steps": self.max_steps,
            "max_retries": self.max_retries,
            "timeout_sec": self.timeout_sec,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "status": self.status,
            "next_steps": self.next_steps,
            "stages": [asdict(s) for s in self.stages],
        }


def _append_ledger(ledger_path: Path, record: dict[str, Any]) -> None:
    ledger_path.parent.mkdir(parents=True, exist_ok=True)
    with ledger_path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")


class ScreenshotOrchestrator:
    """Bounded stage-machine orchestrator coordinating director, engineer, compositor, and QA."""

    def __init__(
        self,
        root: Path,
        config: ProjectConfig,
        *,
        design: str = "classic",
        preset: str | None = None,
        render_dir: Path | None = None,
        flat_devices: bool = False,
        families: list[str] | None = None,
        locales: list[str] | None = None,
        skip_capture: bool = False,
        skip_build: bool = False,
        observe_known_system_crashes: bool = False,
        dry_run: bool = False,
        max_steps: int = 16,
        max_retries: int = 1,
        timeout: int = 1800,
        ledger_path: Path | None = None,
    ) -> None:
        self.root = root.resolve()
        self.config = config
        if preset and design == "blender-3d":
            raise ValueError("Choose either --design blender-3d or --preset, not both")
        self.design = design
        self.preset = preset
        self.render_root = render_dir or self.root / DEFAULT_RENDER_DIR
        self.flat_devices = flat_devices
        self.families, self.locales = config.select_scope(families, locales)
        self.skip_capture = skip_capture
        self.skip_build = skip_build
        self.observe_known_system_crashes = observe_known_system_crashes
        self.dry_run = dry_run
        self.max_steps = max(1, int(max_steps))
        self.max_retries = max(0, int(max_retries))
        self.timeout = max(30, int(timeout))
        self.ledger_path = ledger_path or (self.root / "_workspace" / "screenshot_ledger.jsonl")

    @property
    def _needs_3d(self) -> bool:
        wants_hardware = bool(self.preset) and not self.flat_devices or self.design == "blender-3d"
        return wants_hardware and "iphone" in self.families

    def _look_for(self, family: str) -> tuple[str, str | None]:
        """Presets and 3D spreads draw iPhone hardware, so iPad cards fall back to a framed design."""
        if family == "iphone":
            return ("classic" if self.preset else self.design), self.preset
        return ("classic" if self.design == "blender-3d" else self.design), None

    def _run_stage(self, stage: str) -> dict[str, Any]:
        if stage == "preflight":
            disk = check_disk_headroom(self.root, self.config.adapter.min_free_disk_gb)
            problems = [] if self.skip_capture else find_adapter_problems(self.root, self.config.adapter)
            if not self.skip_capture and not self.config.bundle_id:
                problems.append("bundle_id is not set")
            if "iphone" in self.families:
                problems += design_problems(self.config, *self._look_for("iphone"))
            if self._needs_3d:
                try:
                    find_blender_executable()
                except FileNotFoundError as exc:
                    problems.append(str(exc))
            if problems:
                raise ValueError("; ".join(problems))
            return {"disk": disk, "families": self.families, "locales": self.locales}

        if stage == "copy_lock":
            return {
                "copy_sha256": self.config.copy_sha256(),
                "locales": len(self.config.release_locales),
                "pages": len(self.config.pages),
            }

        if stage == "capture" and self.skip_capture:
            return {"skipped": True, "reason": "skip_capture"}
        if stage == "render_3d" and not self._needs_3d:
            return {"skipped": True, "reason": "no 3D hardware in this design"}
        if self.dry_run:
            return {"skipped": True, "reason": "dry_run"}

        if stage == "capture":
            captured: dict[str, Any] = {}
            for i, fam in enumerate(self.families):
                # One simulator build serves both families; the second pass only re-verifies its hashes.
                rep = capture_family(
                    self.root,
                    self.config,
                    fam,
                    locales=self.locales,
                    skip_build=self.skip_build or i > 0,
                    observe_known_system_crashes=self.observe_known_system_crashes,
                )
                evidence = capture_evidence(rep)
                captured[fam] = {"evidence": evidence, "count": len(rep.get("captures", []))}
                if evidence == "unusable":
                    raise SimulatorCrashError(
                        f"Capture of {fam} finished as {rep.get('status')}: {rep.get('runtime_status')}"
                    )
            return captured

        if stage == "backgrounds":
            return process_backgrounds(self.root, self.config)

        if stage == "render_3d":
            stale = [loc for loc in self.locales if not self._renders_are_current(loc)]
            if not stale:
                return {"skipped": True, "reason": "renders already match the current captures"}
            return render_project_devices(
                self.root, self.config, preset=self.preset, locales=stale, render_root=self.render_root
            )

        if stage == "compose":
            composed: dict[str, Any] = {}
            for fam in self.families:
                design, preset = self._look_for(fam)
                m = compose_family(
                    self.root,
                    self.config,
                    fam,
                    design=design,
                    preset=preset,
                    locales=self.locales,
                    pose_manifest_dir=self.render_root,
                    device_renders_by_locale={} if self.flat_devices else None,
                    allow_flat_devices=self.flat_devices,
                )
                composed[fam] = {"cards": len(m["cards"]), "design": m["design"]}
            return composed

        if stage == "sheets":
            return generate_review_sheets(self.root, self.config, families=self.families, locales=self.locales)

        if stage == "validate":
            rep = validate_pack(self.root, self.config, families=self.families, locales=self.locales)
            if not rep["passed"]:
                raise RuntimeError(f"Validation failed with {len(rep['issues'])} issues: {rep['issues'][:3]}")
            return rep

        raise ValueError(f"Unknown orchestrator stage: {stage!r}")

    def _renders_are_current(self, locale: str) -> bool:
        try:
            renders = load_device_renders(self.root, self.config, locale, self.render_root, preset=self.preset)
        except (ValueError, KeyError):
            return False
        return set(renders) == set(pages_needing_devices(self.config, self.preset))

    def _next_steps(self) -> list[str]:
        if self.dry_run:
            return ["Run the same command without --dry-run"]
        partial = set(self.families) != set(self.config.targets) or set(self.locales) != set(self.config.release_locales)
        if partial:
            return ["Run again without --families/--locales: approval covers the full pack from one run"]
        return [
            f"Open every contact sheet in {self.config.review_dir}",
            f"approve --reviewer <name> --sheets {self.config.review_dir}/*.jpg",
            "validate --release",
        ]

    def run(self) -> OrchestratorState:
        """Execute bounded pipeline stages sequentially with flock protection and JSONL audit log."""
        lock_path = self.root / "_workspace" / "orchestrator.lock"
        lock_path.parent.mkdir(parents=True, exist_ok=True)
        lock_fh = lock_path.open("a+", encoding="utf-8")
        try:
            fcntl.flock(lock_fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            lock_fh.close()
            raise RuntimeError("Another screenshot orchestrator run is active in this workspace") from exc

        state = OrchestratorState(
            app_name=self.config.app_name,
            config_path=str(self.config.config_path),
            dry_run=self.dry_run,
            design=self.design,
            preset=self.preset,
            families=self.families,
            max_steps=self.max_steps,
            max_retries=self.max_retries,
            timeout_sec=self.timeout,
            started_at=utc_now(),
            run_id=uuid.uuid4().hex[:12],
        )
        deadline = time.monotonic() + self.timeout
        step = 0

        try:
            while step < len(STAGES):
                if step >= self.max_steps:
                    raise RuntimeError(f"Exceeded orchestrator max_steps={self.max_steps}")
                if time.monotonic() > deadline:
                    raise TimeoutError(f"Orchestrator exceeded timeout={self.timeout}s before stage {STAGES[step]}")

                stage = STAGES[step]
                agent_id = STAGE_AGENT_ROLES[stage]
                allowed = 1 + (self.max_retries if stage in RETRYABLE_STAGES else 0)
                t0 = time.monotonic()
                detail: dict[str, Any] = {}
                last_error: str | None = None
                for attempt in range(1, allowed + 1):
                    logger.info(
                        "run=%s stage=%s agent=%s attempt=%d/%d dry_run=%s",
                        state.run_id, stage, agent_id, attempt, allowed, self.dry_run,
                    )
                    try:
                        detail, last_error = self._run_stage(stage), None
                        break
                    except Exception as exc:
                        last_error = f"{type(exc).__name__}: {exc}"
                        if isinstance(exc, SimulatorCrashError):
                            allowed = attempt
                        logger.warning("run=%s stage=%s failed (%d/%d): %s", state.run_id, stage, attempt, allowed, last_error)
                        if attempt >= allowed:
                            break

                status = "failed" if last_error else "skipped" if detail.get("skipped") else "completed"
                result = StageResult(
                    stage=stage,
                    agent_id=agent_id,
                    status=status,
                    duration_sec=round(time.monotonic() - t0, 3),
                    detail=detail,
                    error=last_error,
                )
                state.stages.append(result)
                _append_ledger(
                    self.ledger_path,
                    {
                        "at": utc_now(),
                        "run_id": state.run_id,
                        "agent_id": agent_id,
                        "stage": stage,
                        "status": status,
                        "attempts": attempt,
                        # A skipped stage proved nothing, so it neither passed nor failed its gate.
                        "gate_passed": None if status == "skipped" else status == "completed",
                        "dry_run": self.dry_run,
                        "duration_sec": result.duration_sec,
                        "error": last_error,
                    },
                )
                if last_error:
                    state.status = "failed"
                    return state
                step += 1

            state.status = "dry_run" if self.dry_run else "passed"
            state.next_steps = self._next_steps()
            return state
        except (RuntimeError, TimeoutError):
            state.status = "failed"
            raise
        finally:
            state.finished_at = utc_now()
            (self.root / "_workspace" / "orchestrator_state.json").write_text(
                json.dumps(state.to_dict(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
            fcntl.flock(lock_fh, fcntl.LOCK_UN)
            lock_fh.close()


def run_orchestrator_from_config(
    config_path: Path,
    *,
    root: Path | None = None,
    **kwargs: Any,
) -> OrchestratorState:
    cfg = load_project_config(config_path)
    repo_root = root or config_path.resolve().parent.parent
    orch = ScreenshotOrchestrator(repo_root, cfg, **kwargs)
    return orch.run()

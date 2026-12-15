"""Bounded deterministic screenshot pipeline orchestrator agent with JSONL ledger and flock safety."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import fcntl
import json
import logging
import os
from pathlib import Path
import time
from typing import Any

from .adapters import check_disk_headroom
from .backgrounds import process_backgrounds
from .compositor import compose_family
from .runtime_guard import utc_now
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
    "compose",
    "sheets",
    "validate",
)

STAGE_AGENT_ROLES: dict[str, str] = {
    "preflight": "screenshot-engineer",
    "copy_lock": "screenshot-director",
    "capture": "screenshot-engineer",
    "backgrounds": "screenshot-compositor",
    "compose": "screenshot-compositor",
    "sheets": "screenshot-qa",
    "validate": "screenshot-qa",
}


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
    finished_at: str | None = None
    status: str = "running"
    stages: list[StageResult] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "app_name": self.app_name,
            "config_path": self.config_path,
            "dry_run": self.dry_run,
            "design": self.design,
            "families": self.families,
            "max_steps": self.max_steps,
            "max_retries": self.max_retries,
            "timeout_sec": self.timeout_sec,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "status": self.status,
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
        families: list[str] | None = None,
        locales: list[str] | None = None,
        skip_capture: bool = False,
        skip_build: bool = False,
        dry_run: bool = False,
        release: bool = False,
        max_steps: int = 16,
        max_retries: int = 1,
        timeout: int = 1800,
        ledger_path: Path | None = None,
    ) -> None:
        self.root = root.resolve()
        self.config = config
        self.design = design
        self.families = families or list(config.targets.keys())
        self.locales = locales
        self.skip_capture = skip_capture
        self.skip_build = skip_build
        self.dry_run = dry_run
        self.release = release
        self.max_steps = max(len(STAGES), int(max_steps))
        self.max_retries = max(0, int(max_retries))
        self.timeout = max(30, int(timeout))
        self.ledger_path = ledger_path or (self.root / "_workspace" / "screenshot_ledger.jsonl")

    def _run_stage(self, stage: str) -> dict[str, Any]:
        if stage == "preflight":
            disk = check_disk_headroom(self.root, self.config.adapter.min_free_disk_gb)
            return {"disk": disk, "families": self.families, "locales": self.locales or self.config.release_locales}

        if stage == "copy_lock":
            return {
                "copy_sha256": self.config.copy_sha256(),
                "locales": len(self.config.release_locales),
                "pages": len(self.config.pages),
            }

        if stage == "capture":
            if self.skip_capture or self.dry_run:
                return {"skipped": True, "reason": "dry_run" if self.dry_run else "skip_capture"}
            captured: dict[str, Any] = {}
            for fam in self.families:
                rep = capture_family(
                    self.root,
                    self.config,
                    fam,
                    locales=self.locales,
                    skip_build=self.skip_build,
                )
                captured[fam] = {"status": rep.get("status"), "count": len(rep.get("captures", []))}
            return captured

        if stage == "backgrounds":
            if self.dry_run:
                return {"skipped": True, "reason": "dry_run"}
            return process_backgrounds(self.root, self.config)

        if stage == "compose":
            if self.dry_run:
                return {"skipped": True, "reason": "dry_run", "design": self.design}
            composed: dict[str, Any] = {}
            for fam in self.families:
                m = compose_family(self.root, self.config, fam, design=self.design, locales=self.locales)
                composed[fam] = {"cards": len(m["cards"]), "design": m["design"]}
            return composed

        if stage == "sheets":
            if self.dry_run:
                return {"skipped": True, "reason": "dry_run"}
            return generate_review_sheets(self.root, self.config)

        if stage == "validate":
            if self.dry_run:
                return {"skipped": True, "reason": "dry_run", "release": self.release}
            rep = validate_pack(self.root, self.config, release=self.release)
            if not rep["passed"]:
                raise RuntimeError(f"Validation failed with {len(rep['issues'])} issues: {rep['issues'][:3]}")
            return rep

        raise ValueError(f"Unknown orchestrator stage: {stage!r}")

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
            families=self.families,
            max_steps=self.max_steps,
            max_retries=self.max_retries,
            timeout_sec=self.timeout,
            started_at=utc_now(),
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
                t0 = time.monotonic()
                attempts = 0
                last_error: str | None = None

                while attempts <= self.max_retries:
                    attempts += 1
                    try:
                        logger.info("Running stage=%s agent=%s attempt=%d dry_run=%s", stage, agent_id, attempts, self.dry_run)
                        detail = self._run_stage(stage)
                        dur = round(time.monotonic() - t0, 3)
                        res = StageResult(stage=stage, agent_id=agent_id, status="completed", duration_sec=dur, detail=detail)
                        state.stages.append(res)
                        _append_ledger(
                            self.ledger_path,
                            {
                                "at": utc_now(),
                                "agent_id": agent_id,
                                "stage": stage,
                                "status": "completed",
                                "cli_returncode": 0,
                                "gate_passed": True,
                                "dry_run": self.dry_run,
                                "duration_sec": dur,
                            },
                        )
                        last_error = None
                        break
                    except Exception as exc:
                        last_error = f"{type(exc).__name__}: {exc}"
                        logger.warning("Stage %s failed (attempt %d/%d): %s", stage, attempts, self.max_retries + 1, last_error)

                if last_error is not None:
                    dur = round(time.monotonic() - t0, 3)
                    state.stages.append(
                        StageResult(stage=stage, agent_id=agent_id, status="failed", duration_sec=dur, error=last_error)
                    )
                    _append_ledger(
                        self.ledger_path,
                        {
                            "at": utc_now(),
                            "agent_id": agent_id,
                            "stage": stage,
                            "status": "failed",
                            "cli_returncode": 1,
                            "gate_passed": False,
                            "error": last_error,
                        },
                    )
                    state.status = "failed"
                    state.finished_at = utc_now()
                    return state

                step += 1

            state.status = "passed"
            state.finished_at = utc_now()
            state_path = self.root / "_workspace" / "orchestrator_state.json"
            state_path.write_text(json.dumps(state.to_dict(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            return state
        finally:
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

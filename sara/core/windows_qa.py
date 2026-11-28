"""Evidence-oriented Windows GUI QA scenario runner.

This module intentionally executes a small allow-list of GUI actions. It does
not execute scenario-provided Python/shell snippets. A screenshot is evidence
of capture only; visual correctness requires an explicit VisionAdapter.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from hashlib import sha256
import json
import math
import platform
import re
from pathlib import Path
import time
from typing import Any, Protocol


class WindowsQAError(RuntimeError):
    pass


class WindowsEnvironmentRequired(WindowsQAError):
    pass


class UIActionAdapter(Protocol):
    def click(self, x: int, y: int) -> None: ...
    def write(self, text: str, interval: float = 0.0) -> None: ...
    def press(self, key: str) -> None: ...
    def hotkey(self, *keys: str) -> None: ...


class VisionAdapter(Protocol):
    def analyze(self, image_path: str, expectation: str) -> dict[str, Any]: ...


class PyAutoGUIAdapter:
    """Optional real desktop adapter; imported only when instantiated."""
    def __init__(self):
        try:
            import pyautogui
        except ImportError as exc:
            raise WindowsQAError("برای کنترل رابط ویندوز باید pyautogui نصب باشد.") from exc
        self._pg = pyautogui

    def click(self, x: int, y: int) -> None:
        self._pg.click(x=x, y=y)

    def write(self, text: str, interval: float = 0.0) -> None:
        self._pg.write(text, interval=interval)

    def press(self, key: str) -> None:
        self._pg.press(key)

    def hotkey(self, *keys: str) -> None:
        self._pg.hotkey(*keys)


@dataclass
class EvidenceItem:
    kind: str
    path: str = ""
    sha256: str = ""
    captured_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    verified: bool = False
    details: dict[str, Any] = field(default_factory=dict)


@dataclass
class StepResult:
    step_id: str
    action: str
    status: str
    started_at: str
    finished_at: str
    output: dict[str, Any] = field(default_factory=dict)
    error: str = ""


@dataclass
class ScenarioReport:
    scenario_id: str
    status: str
    environment: dict[str, Any]
    steps: list[StepResult]
    evidence: list[EvidenceItem]
    limitations: list[str]
    started_at: str
    finished_at: str
    schema_version: int = 1

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "scenario_id": self.scenario_id,
            "status": self.status,
            "environment": self.environment,
            "steps": [asdict(x) for x in self.steps],
            "evidence": [asdict(x) for x in self.evidence],
            "limitations": list(self.limitations),
            "started_at": self.started_at,
            "finished_at": self.finished_at,
        }


class WindowsQAScenarioRunner:
    ACTIONS = {"launch", "click", "type_text", "press", "hotkey", "wait",
               "screenshot", "assert_file_exists", "assert_file_contains",
               "vision_check"}

    def __init__(self, *, windows_lab, ui: UIActionAdapter | None = None,
                 vision: VisionAdapter | None = None, evidence_dir: str | Path,
                 report_dir: str | Path, workspace_root: str | Path | None = None,
                 approval_callback=None, platform_name: str | None = None):
        self.lab = windows_lab
        self.ui = ui
        self.vision = vision
        self.workspace_root = Path(workspace_root or Path(evidence_dir).parent).resolve()
        self.evidence_dir = Path(evidence_dir).resolve()
        self.report_dir = Path(report_dir).resolve()
        for managed_dir in (self.evidence_dir, self.report_dir):
            try:
                managed_dir.relative_to(self.workspace_root)
            except ValueError as exc:
                raise ValueError("مسیر گزارش و شواهد باید داخل Workspace باشد") from exc
        self.approval_callback = approval_callback
        self.platform_name = platform_name or platform.system()

    @staticmethod
    def _now() -> str:
        return datetime.now(timezone.utc).isoformat()

    @staticmethod
    def _validate(scenario: dict[str, Any]) -> tuple[str, list[dict[str, Any]]]:
        if not isinstance(scenario, dict):
            raise ValueError("سناریو باید یک شیء باشد")
        scenario_id = str(scenario.get("scenario_id", "")).strip()
        steps = scenario.get("steps")
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}", scenario_id) or scenario_id in {".", ".."}:
            raise ValueError("scenario_id فقط شناسه امن ۱ تا ۸۰ کاراکتری می‌پذیرد")
        if not isinstance(steps, list) or not steps or len(steps) > 200:
            raise ValueError("فهرست steps باید بین ۱ تا ۲۰۰ مرحله داشته باشد")
        seen: set[str] = set()
        for step in steps:
            if not isinstance(step, dict):
                raise ValueError("هر مرحله باید یک شیء باشد")
            step_id = str(step.get("id", "")).strip()
            action = step.get("action")
            if not step_id or step_id in seen:
                raise ValueError("شناسه مراحل باید غیرخالی و یکتا باشد")
            if action not in WindowsQAScenarioRunner.ACTIONS:
                raise ValueError(f"اقدام پشتیبانی‌نشده: {action}")
            seen.add(step_id)
            if action == "launch":
                command = step.get("command")
                if not isinstance(command, list) or not command or not all(isinstance(x, str) for x in command):
                    raise ValueError("launch فقط command به‌شکل آرایه رشته‌ای می‌پذیرد؛ shell command مجاز نیست")
                if not str(step.get("cwd", "")).strip():
                    raise ValueError("برای launch مقدار cwd الزامی است")
            if action == "click" and not all(isinstance(step.get(k), int) for k in ("x", "y")):
                raise ValueError("click به مختصات عددی x و y نیاز دارد")
            if action == "type_text" and not isinstance(step.get("text"), str):
                raise ValueError("type_text به text نیاز دارد")
            if action in {"press", "hotkey"} and not step.get("keys"):
                raise ValueError("کلید یا کلیدهای ورودی الزامی است")
        return scenario_id, steps

    def _workspace_path(self, raw_path: str) -> Path:
        target = Path(raw_path).expanduser().resolve()
        try:
            target.relative_to(self.workspace_root)
        except ValueError as exc:
            raise WindowsQAError("دسترسی سناریو به مسیر خارج از Workspace مجاز نیست") from exc
        return target

    def run(self, scenario: dict[str, Any], *, coordinator=None) -> ScenarioReport:
        scenario_id, steps = self._validate(scenario)
        if self.platform_name.lower() != "windows":
            raise WindowsEnvironmentRequired("اجرای GUI واقعی فقط روی Windows پشتیبانی می‌شود؛ این اجرا انجام نشد.")
        started = self._now()
        self.evidence_dir.mkdir(parents=True, exist_ok=True)
        self.report_dir.mkdir(parents=True, exist_ok=True)
        results: list[StepResult] = []
        evidence: list[EvidenceItem] = []
        limitations: list[str] = []
        overall = "passed"

        for index, step in enumerate(steps):
            step_id, action = step["id"], step["action"]
            step_started = self._now()
            output: dict[str, Any] = {}
            error = ""
            status = "passed"
            try:
                if coordinator is not None:
                    coordinator.safe_point(f"Windows QA: {step_id}", {"scenario_id": scenario_id, "completed_steps": index})
                if action == "launch":
                    timeout = float(step.get("timeout", 120))
                    if not math.isfinite(timeout) or timeout <= 0 or timeout > 600:
                        raise ValueError("timeout اجرای برنامه باید بین ۰ و ۶۰۰ ثانیه باشد")
                    if self.approval_callback is None or not self.approval_callback({"scenario_id": scenario_id, "step": step}):
                        raise WindowsQAError("اجرای برنامه بدون تأیید صریح مجاز نیست")
                    safe_cwd = self._workspace_path(step["cwd"])
                    output = self.lab.run(step["command"], str(safe_cwd), timeout=timeout,
                                          workspace_root=self.workspace_root, approved=True)
                    if output.get("returncode") != 0:
                        raise WindowsQAError(f"فرمان با کد {output.get('returncode')} خاتمه یافت")
                elif action in {"click", "type_text", "press", "hotkey"}:
                    if self.ui is None:
                        raise WindowsQAError("UI adapter پیکربندی نشده است")
                    if action == "click":
                        self.ui.click(step["x"], step["y"]); output = {"x": step["x"], "y": step["y"]}
                    elif action == "type_text":
                        self.ui.write(step["text"], float(step.get("interval", 0.0))); output = {"characters": len(step["text"])}
                    elif action == "press":
                        self.ui.press(str(step["keys"])); output = {"key": str(step["keys"])}
                    else:
                        keys = step["keys"] if isinstance(step["keys"], list) else [step["keys"]]
                        self.ui.hotkey(*[str(x) for x in keys]); output = {"keys": keys}
                elif action == "wait":
                    seconds = float(step.get("seconds", 0))
                    if not math.isfinite(seconds) or seconds < 0 or seconds > 60:
                        raise ValueError("wait باید بین صفر تا ۶۰ ثانیه باشد")
                    time.sleep(seconds); output = {"seconds": seconds}
                elif action == "screenshot":
                    path = self.lab.screenshot(self.evidence_dir)
                    path = Path(path).resolve()
                    try:
                        path.relative_to(self.evidence_dir)
                    except ValueError as exc:
                        raise WindowsQAError("screenshot خارج از پوشه شواهد مجاز است") from exc
                    if not path.is_file():
                        raise WindowsQAError("فایل screenshot تولید نشد")
                    digest = sha256(path.read_bytes()).hexdigest()
                    item = EvidenceItem("screenshot", str(path), digest, verified=False,
                                        details={"step_id": step_id, "meaning": "capture_only_not_visual_validation"})
                    evidence.append(item)
                    output = {"evidence_path": str(path), "sha256": digest}
                elif action == "assert_file_exists":
                    target = self._workspace_path(step["path"])
                    if not target.is_file():
                        raise AssertionError(f"فایل مورد انتظار وجود ندارد: {target}")
                    output = {"path": str(target), "exists": True}
                elif action == "assert_file_contains":
                    target = self._workspace_path(step["path"])
                    if not target.is_file():
                        raise AssertionError(f"فایل وجود ندارد: {target}")
                    needle = str(step.get("text", ""))
                    content = target.read_text(encoding="utf-8", errors="replace")
                    if needle not in content:
                        raise AssertionError("متن مورد انتظار در فایل پیدا نشد")
                    output = {"path": str(target), "contains": needle}
                elif action == "vision_check":
                    image_path = str(self._workspace_path(str(step.get("image_path", "")))) if step.get("image_path") else ""
                    expectation = str(step.get("expectation", "")).strip()
                    if not image_path or not expectation:
                        raise ValueError("vision_check به image_path و expectation نیاز دارد")
                    if not Path(image_path).is_file():
                        raise FileNotFoundError("تصویر ورودی Vision وجود ندارد")
                    if self.vision is None:
                        status = "unverified"
                        limitations.append(f"مرحله {step_id}: موتور بینایی متصل نیست؛ تحلیل تصویر انجام نشد.")
                        output = {"analysis": "not_run", "reason": "vision_adapter_unavailable"}
                    else:
                        vision_result = self.vision.analyze(image_path, expectation)
                        if not isinstance(vision_result, dict) or "status" not in vision_result:
                            raise WindowsQAError("پاسخ VisionAdapter ساختار معتبر ندارد")
                        output = {"vision": vision_result}
                        if vision_result["status"] not in {"passed", "failed", "unverified"}:
                            raise WindowsQAError("وضعیت خروجی Vision نامعتبر است")
                        status = vision_result["status"]
                if status in {"failed", "unverified"}:
                    overall = "failed" if status == "failed" else ("unverified" if overall == "passed" else overall)
            except Exception as exc:
                status = "failed"
                error = f"{type(exc).__name__}: {exc}"
                overall = "failed"
            results.append(StepResult(step_id, action, status, step_started, self._now(), output, error))
            if status == "failed":
                break

        if any(x.status == "unverified" for x in results) and overall == "passed":
            overall = "unverified"
        report = ScenarioReport(scenario_id, overall,
            {"platform": self.platform_name, "python": platform.python_version(),
             "windows_host": platform.system().lower() == "windows",
             "real_windows_execution": (platform.system().lower() == "windows"
                 and type(self.lab).__name__ == "WindowsLab"
                 and type(self.ui).__name__ == "PyAutoGUIAdapter"),
             "ui_adapter": type(self.ui).__name__ if self.ui is not None else None,
             "vision_adapter": type(self.vision).__name__ if self.vision is not None else None},
            results, evidence, limitations, started, self._now())
        report_path = self.report_dir / f"{scenario_id}_report.json"
        report_path.write_text(json.dumps(report.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
        return report

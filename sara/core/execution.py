"""Cooperative execution coordination with durable, atomic safe checkpoints.

Long-running workflows must call safe_point() between atomic operations. This
module never interrupts a thread in the middle of a file write or tool call.
"""
from __future__ import annotations
from dataclasses import dataclass, asdict
from enum import Enum
from pathlib import Path
from threading import Condition, Event, Thread
from typing import Any, Callable
import json, os, tempfile, time, uuid

class ExecutionState(str, Enum):
    IDLE = "Idle"
    RUNNING = "Running"
    PAUSE_REQUESTED = "Pause Requested"
    PAUSED = "Paused"
    AWAITING_USER = "Awaiting User"
    APPLYING_CHANGE = "Applying Change"
    TESTING = "Testing"
    RESUMING = "Resuming"
    COMPLETED = "Completed"
    FAILED = "Failed"
    CANCELLED = "Cancelled"

@dataclass(frozen=True)
class ExecutionSnapshot:
    task_id: str
    state: str
    step: str
    checkpoint: dict[str, Any]
    updated_at: float
    error: str | None = None

class ExecutionCoordinator:
    """Runs one workflow in a worker and pauses only at explicit safe points."""
    TERMINAL = {ExecutionState.COMPLETED, ExecutionState.FAILED, ExecutionState.CANCELLED}
    def __init__(self, checkpoint_path: str | Path):
        self.path = Path(checkpoint_path)
        self._cv = Condition()
        self._state = ExecutionState.IDLE
        self._task_id: str | None = None
        self._step = ""
        self._checkpoint: dict[str, Any] = {}
        self._error: str | None = None
        self._pause = False
        self._cancel = False
        self._thread: Thread | None = None

    @property
    def state(self) -> ExecutionState:
        with self._cv: return self._state

    def snapshot(self) -> ExecutionSnapshot:
        with self._cv:
            return ExecutionSnapshot(self._task_id or "", self._state.value, self._step,
                                     dict(self._checkpoint), time.time(), self._error)

    def _persist_locked(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = asdict(ExecutionSnapshot(self._task_id or "", self._state.value, self._step,
                                           self._checkpoint, time.time(), self._error))
        fd, tmp = tempfile.mkstemp(prefix=self.path.name + ".", suffix=".tmp", dir=self.path.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                json.dump(payload, stream, ensure_ascii=False, indent=2)
                stream.flush(); os.fsync(stream.fileno())
            os.replace(tmp, self.path)
        finally:
            if os.path.exists(tmp): os.unlink(tmp)

    def start(self, workflow: Callable[["ExecutionCoordinator"], Any]) -> str:
        with self._cv:
            if self._thread and self._thread.is_alive():
                raise RuntimeError("یک اجرای دیگر هنوز فعال است")
            self._task_id = uuid.uuid4().hex
            self._step, self._checkpoint, self._error = "شروع", {}, None
            self._pause = self._cancel = False
            self._state = ExecutionState.RUNNING
            self._persist_locked()
            self._thread = Thread(target=self._run, args=(workflow,), name="SaraWorkflow", daemon=True)
            self._thread.start()
            return self._task_id

    def start_recovered(self, workflow: Callable[["ExecutionCoordinator"], Any]) -> str:
        """Explicitly restart a workflow from its last durable safe checkpoint.

        The workflow callback is responsible for interpreting the checkpoint and
        continuing from the last completed atomic boundary. This method never
        guesses how to replay an in-flight external side effect.
        """
        with self._cv:
            if self._thread and self._thread.is_alive():
                raise RuntimeError("یک اجرای دیگر هنوز فعال است")
            if not self.path.is_file():
                raise FileNotFoundError("checkpoint_not_found")
            try:
                payload = json.loads(self.path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as exc:
                raise RuntimeError("checkpoint_unreadable") from exc
            required = {"task_id", "state", "step", "checkpoint", "updated_at", "error"}
            if not isinstance(payload, dict) or not required.issubset(payload):
                raise RuntimeError("checkpoint_schema_invalid")
            if not isinstance(payload["checkpoint"], dict) or not isinstance(payload["task_id"], str):
                raise RuntimeError("checkpoint_payload_invalid")
            if payload["state"] in {state.value for state in self.TERMINAL}:
                raise RuntimeError("checkpoint_is_terminal")
            if not payload["task_id"]:
                raise RuntimeError("checkpoint_task_id_missing")
            self._task_id = payload["task_id"]
            self._step = str(payload["step"])
            self._checkpoint = dict(payload["checkpoint"])
            self._error = payload.get("error")
            self._pause = False
            self._cancel = False
            self._state = ExecutionState.RUNNING
            self._persist_locked()
            self._thread = Thread(target=self._run, args=(workflow,), name="SaraWorkflowRecovery", daemon=True)
            self._thread.start()
            return self._task_id

    def read_persisted_snapshot(self) -> ExecutionSnapshot | None:
        """Read the last checkpoint without starting or mutating a workflow."""
        if not self.path.is_file():
            return None
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
            required = {"task_id", "state", "step", "checkpoint", "updated_at", "error"}
            if not isinstance(payload, dict) or not required.issubset(payload):
                return None
            if not isinstance(payload["checkpoint"], dict):
                return None
            return ExecutionSnapshot(
                str(payload["task_id"]), str(payload["state"]), str(payload["step"]),
                dict(payload["checkpoint"]), float(payload["updated_at"]), payload.get("error")
            )
        except (OSError, ValueError, TypeError, json.JSONDecodeError):
            return None

    def _run(self, workflow):
        try:
            workflow(self)
            with self._cv:
                if self._state not in self.TERMINAL:
                    self._state = ExecutionState.CANCELLED if self._cancel else ExecutionState.COMPLETED
                self._persist_locked(); self._cv.notify_all()
        except _WorkflowCancelled:
            with self._cv:
                self._state = ExecutionState.CANCELLED
                self._persist_locked(); self._cv.notify_all()
        except Exception as exc:
            with self._cv:
                self._error = f"{type(exc).__name__}: {exc}"
                self._state = ExecutionState.FAILED
                self._persist_locked(); self._cv.notify_all()

    def request_pause(self) -> None:
        with self._cv:
            if self._state == ExecutionState.RUNNING:
                self._pause = True; self._state = ExecutionState.PAUSE_REQUESTED
                self._persist_locked(); self._cv.notify_all()

    def safe_point(self, step: str, checkpoint: dict[str, Any] | None = None) -> None:
        """Call only after the current atomic operation/write has fully finished."""
        with self._cv:
            if self._cancel: raise _WorkflowCancelled()
            self._step = str(step)
            if checkpoint is not None: self._checkpoint = dict(checkpoint)
            self._persist_locked()
            if self._pause:
                self._state = ExecutionState.PAUSED
                self._persist_locked(); self._cv.notify_all()
                while self._pause and not self._cancel:
                    self._cv.wait()
                if self._cancel: raise _WorkflowCancelled()
                self._state = ExecutionState.RESUMING
                self._persist_locked(); self._cv.notify_all()
                self._state = ExecutionState.RUNNING

    def wait_until_paused(self, timeout: float | None = None) -> bool:
        deadline = None if timeout is None else time.monotonic() + timeout
        with self._cv:
            while self._state not in (ExecutionState.PAUSED, *self.TERMINAL):
                remaining = None if deadline is None else deadline - time.monotonic()
                if remaining is not None and remaining <= 0: return False
                self._cv.wait(remaining)
            return self._state == ExecutionState.PAUSED

    def set_interaction_state(self, state: ExecutionState) -> None:
        if state not in {ExecutionState.AWAITING_USER, ExecutionState.APPLYING_CHANGE, ExecutionState.TESTING}:
            raise ValueError("حالت تعاملی نامعتبر است")
        with self._cv:
            if self._state != ExecutionState.PAUSED: raise RuntimeError("ابتدا باید در نقطه امن مکث شود")
            self._state = state; self._persist_locked(); self._cv.notify_all()

    def resume(self) -> None:
        with self._cv:
            if self._state not in {ExecutionState.PAUSED, ExecutionState.AWAITING_USER, ExecutionState.APPLYING_CHANGE, ExecutionState.TESTING}:
                raise RuntimeError("اجرا در وضعیت قابل ادامه نیست")
            self._pause = False
            self._state = ExecutionState.RESUMING
            self._persist_locked(); self._cv.notify_all()

    def wait_for_completion(self, timeout: float | None = None) -> bool:
        """Join the current workflow thread; return whether it has finished."""
        with self._cv:
            thread = self._thread
        if thread is None:
            return True
        thread.join(timeout=timeout)
        return not thread.is_alive()

    def cancel(self) -> None:
        """Request cooperative cancellation; terminal state is set by the worker.

        Never report Cancelled while an atomic operation may still be running.
        The workflow observes this request at its next safe_point.
        """
        with self._cv:
            if self._state in self.TERMINAL:
                return
            self._cancel = True
            self._pause = False
            self._cv.notify_all()
            self._persist_locked()

class _WorkflowCancelled(Exception): pass

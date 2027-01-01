"""
Production Task Scheduler for Octopussy.
Supports:
- One-off delayed or exact-timestamp execution
- Periodic interval-based execution
- Periodic scheduling driven by a real background thread
- Execution logging, error tracking, and run statistics
- Dynamic task registration, deletion, and manual triggering via API
- Persistence: with a persistence_path (scheduler.persistence_path, default
  <data_dir>/scheduler/tasks.json) tasks survive restarts. Tasks whose handler is a
  Python closure (schedule_once/interval/on_event with a function, patterns with a
  custom_action) cannot be written to disk and stay in memory only.
"""

import json
import os
import time
import threading
import logging
from dataclasses import dataclass, asdict
from typing import Callable, List, Optional, Dict, Any

logger = logging.getLogger("octopussy.scheduler")

@dataclass
class ScheduledTask:
    id: str
    name: str
    action_type: str  # "agent_task", "system_diagnosis", "wiki_index", "custom_fn"
    action_payload: Dict[str, Any]
    trigger_type: str  # "once", "interval", "event"
    interval_seconds: float = 0.0
    execute_at: float = 0.0
    event_name: Optional[str] = None
    last_run: float = 0.0
    run_count: int = 0
    last_status: str = "pending"  # "pending", "success", "failed", "running"
    last_error: Optional[str] = None
    enabled: bool = True
    created_at: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "action_type": self.action_type,
            "action_payload": self.action_payload,
            "trigger_type": self.trigger_type,
            "interval_seconds": self.interval_seconds,
            "execute_at": self.execute_at,
            "event_name": self.event_name,
            "last_run": self.last_run,
            "run_count": self.run_count,
            "last_status": self.last_status,
            "last_error": self.last_error,
            "enabled": self.enabled,
            "created_at": self.created_at
        }

class TaskScheduler:
    """
    Thread-safe Scheduled task executor.
    Singleton-capable, provides lifecycle controls and execution monitoring.
    """
    _instance = None

    def __init__(self, persistence_path: Optional[str] = None, tick_interval: float = 0.5):
        self.tasks: Dict[str, ScheduledTask] = {}
        self._action_handlers: Dict[str, Callable[[Dict[str, Any]], Any]] = {}
        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._lock = threading.RLock()
        self.execution_history: List[Dict[str, Any]] = []
        self.persistence_path = persistence_path
        self.tick_interval = max(0.05, float(tick_interval))
        self._transient: set = set()   # task ids with closure handlers (not persisted)

        # Register default standard action handlers
        self._register_default_handlers()
        if self.persistence_path:
            self.load()

    @classmethod
    def get_instance(cls) -> 'TaskScheduler':
        """Shared scheduler configured from the `scheduler` section (persistent)."""
        if cls._instance is None:
            from octopussy.config import get_config
            cfg = get_config()
            cls._instance = TaskScheduler(persistence_path=cfg.scheduler_path(),
                                          tick_interval=cfg.scheduler.tick_interval)
        return cls._instance

    # -- persistence ----------------------------------------------------------------
    def mark_transient(self, task_id: str) -> None:
        """The task's handler is a closure: keep it in memory only."""
        with self._lock:
            self._transient.add(task_id)
        self.save()

    def save(self) -> None:
        if not self.persistence_path:
            return
        with self._lock:
            records = []
            for t in self.tasks.values():
                if t.id in self._transient or t.action_type.startswith("fn_"):
                    continue
                rec = t.to_dict()
                rec["action_payload"] = {k: v for k, v in t.action_payload.items() if k != "event_arg"}
                records.append(rec)
            os.makedirs(os.path.dirname(os.path.abspath(self.persistence_path)), exist_ok=True)
            tmp = f"{self.persistence_path}.tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump({"version": 1, "tasks": records}, f, indent=2, default=str)
            os.replace(tmp, self.persistence_path)

    def load(self) -> int:
        """Load persisted tasks and restore the handlers of the pattern tasks. Returns the count."""
        if not self.persistence_path or not os.path.exists(self.persistence_path):
            return 0
        try:
            with open(self.persistence_path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError) as e:
            logger.error("Scheduler file %s unreadable: %s", self.persistence_path, e)
            return 0
        fields = set(ScheduledTask.__dataclass_fields__)
        loaded = 0
        with self._lock:
            for rec in data.get("tasks", []):
                try:
                    task = ScheduledTask(**{k: v for k, v in rec.items() if k in fields})
                except TypeError as e:
                    logger.warning("Scheduled task skipped: %s", e)
                    continue
                if task.last_status == "running":
                    task.last_status = "interrupted"
                self.tasks[task.id] = task
                loaded += 1
        from octopussy.scheduler.patterns import restore_pattern_handlers
        restore_pattern_handlers(self)
        logger.info("Scheduler: %d tasks loaded from %s", loaded, self.persistence_path)
        return loaded

    def _register_default_handlers(self):
        def _diag_handler(payload):
            from octopussy.doctor.self_diagnosis import SelfDiagnosisEngine
            return SelfDiagnosisEngine.diagnose_and_repair(auto_repair=True)

        def _agent_handler(payload):
            task_instruction = payload.get("task", "Perform background health audit")
            from octopussy.runtime import run_agent_task
            return run_agent_task(task_instruction, user_id="scheduler", role="user",
                                  instructions="You are Octopussy, running as a background worker.")

        def _wiki_handler(payload):
            from octopussy.memory.wiki import KarpathyLLMWiki
            from octopussy.config import get_config
            cfg = get_config()
            wiki = KarpathyLLMWiki(cfg.resolve(payload["wiki_dir"]) if payload.get("wiki_dir") else cfg.wiki_path())
            titles = wiki.reindex()
            return f"Wiki index rebuilt: {len(titles)} pages"

        self.register_handler("system_diagnosis", _diag_handler)
        self.register_handler("agent_task", _agent_handler)
        self.register_handler("wiki_index", _wiki_handler)

    def register_handler(self, action_type: str, handler: Callable[[Dict[str, Any]], Any]):
        self._action_handlers[action_type] = handler

    def add_task(self,
                 task_id: str,
                 name: str,
                 action_type: str,
                 action_payload: Optional[Dict[str, Any]] = None,
                 trigger_type: str = "interval",
                 interval_seconds: float = 60.0,
                 delay_seconds: float = 0.0,
                 event_name: Optional[str] = None,
                 execute_at: Optional[float] = None) -> ScheduledTask:
        with self._lock:
            now = time.time()
            if execute_at is None:
                execute_at = now + (delay_seconds if trigger_type == "once" else interval_seconds)

            task = ScheduledTask(
                id=task_id,
                name=name,
                action_type=action_type,
                action_payload=action_payload or {},
                trigger_type=trigger_type,
                interval_seconds=interval_seconds,
                execute_at=execute_at,
                event_name=event_name,
                created_at=now,
                enabled=True
            )
            self.tasks[task_id] = task
            self._transient.discard(task_id)
            logger.info(f"Scheduled task '{task_id}' ('{name}') added.")
        self.save()
        return task

    def remove_task(self, task_id: str) -> bool:
        with self._lock:
            if task_id not in self.tasks:
                return False
            del self.tasks[task_id]
            self._transient.discard(task_id)
        self.save()
        return True

    def toggle_task(self, task_id: str, enabled: Optional[bool] = None) -> bool:
        with self._lock:
            if task_id not in self.tasks:
                return False
            if enabled is None:
                self.tasks[task_id].enabled = not self.tasks[task_id].enabled
            else:
                self.tasks[task_id].enabled = enabled
            state = self.tasks[task_id].enabled
        self.save()
        return state

    def list_tasks(self) -> List[Dict[str, Any]]:
        with self._lock:
            return [t.to_dict() for t in self.tasks.values()]

    def run_task_now(self, task_id: str) -> Dict[str, Any]:
        task = None
        with self._lock:
            task = self.tasks.get(task_id)
        if not task:
            raise KeyError(f"Task {task_id} not found")

        return self._execute_task(task)

    def _execute_task(self, task: ScheduledTask) -> Dict[str, Any]:
        handler = self._action_handlers.get(task.action_type)
        now = time.time()
        result = None
        error = None
        task.last_status = "running"
        try:
            if not handler:
                raise LookupError(f"No handler registered for action type '{task.action_type}'")
            result = handler(task.action_payload)
            task.last_status = "success"
            task.last_error = None
        except Exception as e:
            logger.exception(f"Error running scheduled task {task.id}")
            task.last_status = "failed"
            task.last_error = str(e)
            error = str(e)

        task.last_run = now
        task.run_count += 1

        record = {
            "task_id": task.id,
            "name": task.name,
            "timestamp": now,
            "status": task.last_status,
            "result": str(result)[:300] if result else None,
            "error": error
        }
        with self._lock:
            self.execution_history.append(record)
            if len(self.execution_history) > 50:
                self.execution_history.pop(0)
        try:
            self.save()
        except OSError as e:
            logger.error("Scheduler state not saved: %s", e)
        return record

    def schedule_once(self, task_id: str, fn: Callable, delay_seconds: float = 0.0):
        action_type = f"fn_{task_id}"
        self.register_handler(action_type, lambda payload: fn())
        return self.add_task(
            task_id=task_id,
            name=task_id,
            action_type=action_type,
            trigger_type="once",
            delay_seconds=delay_seconds
        )  # fn_* tasks are never persisted (closure handler)

    def schedule_interval(self, task_id: str, fn: Callable, interval_seconds: float = 60.0):
        action_type = f"fn_{task_id}"
        self.register_handler(action_type, lambda payload: fn())
        return self.add_task(
            task_id=task_id,
            name=task_id,
            action_type=action_type,
            trigger_type="interval",
            interval_seconds=interval_seconds
        )

    def schedule_on_event(self, task_id: str, fn: Callable, event_name: str):
        action_type = f"fn_{task_id}"
        self.register_handler(action_type, lambda payload: fn(payload.get("event_arg")))
        return self.add_task(
            task_id=task_id,
            name=task_id,
            action_type=action_type,
            trigger_type="event",
            event_name=event_name
        )

    def trigger_event(self, event_name: str, event_arg: Any = None):
        with self._lock:
            matched = [t for t in self.tasks.values() if t.trigger_type == "event" and t.event_name == event_name]
        results = []
        for task in matched:
            task.action_payload["event_arg"] = event_arg
            results.append(self._execute_task(task))
        return results

    def tick(self):
        now = time.time()
        to_execute = []
        with self._lock:
            for task in list(self.tasks.values()):
                if not task.enabled:
                    continue
                if task.trigger_type in ("once", "interval") and now >= task.execute_at:
                    to_execute.append(task)
                    if task.trigger_type == "once":
                        task.enabled = False
                    elif task.trigger_type == "interval":
                        task.execute_at = now + task.interval_seconds

        for task in to_execute:
            self._execute_task(task)

    def start(self):
        with self._lock:
            if self._running:
                return
            self._running = True
        def _loop():
            while self._running:
                try:
                    self.tick()
                except Exception as e:
                    logger.error(f"Scheduler tick error: {e}")
                time.sleep(self.tick_interval)
        self._thread = threading.Thread(target=_loop, daemon=True)
        self._thread.start()
        logger.info("TaskScheduler daemon thread started.")

    def stop(self):
        with self._lock:
            self._running = False

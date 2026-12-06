"""
Production Task Scheduler for Octopussy.
Supports:
- One-off delayed or exact-timestamp execution
- Periodic interval-based execution
- Cron-like or simulated periodic scheduling
- Execution logging, error tracking, and run statistics
- Dynamic task registration, deletion, and manual triggering via API
"""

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

    def __init__(self):
        self.tasks: Dict[str, ScheduledTask] = {}
        self._action_handlers: Dict[str, Callable[[Dict[str, Any]], Any]] = {}
        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()
        self.execution_history: List[Dict[str, Any]] = []

        # Register default standard action handlers
        self._register_default_handlers()

    @classmethod
    def get_instance(cls) -> 'TaskScheduler':
        if cls._instance is None:
            cls._instance = TaskScheduler()
        return cls._instance

    def _register_default_handlers(self):
        def _diag_handler(payload):
            from octopussy.doctor.self_diagnosis import SelfDiagnosisEngine
            return SelfDiagnosisEngine.diagnose_and_repair(auto_repair=True)

        def _agent_handler(payload):
            task_instruction = payload.get("task", "Perform background health audit")
            from octopussy.llm.factory import create_llm_provider
            from octopussy.llm.base import Message
            llm = create_llm_provider()
            res = llm.generate([
                Message(role="system", content="You are Octopussy background autonomous worker."),
                Message(role="user", content=task_instruction)
            ])
            return res.content

        def _wiki_handler(payload):
            from octopussy.memory.wiki import KarpathyLLMWiki
            wiki = KarpathyLLMWiki()
            return wiki.read_page("INDEX") or "Wiki index validated"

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
            logger.info(f"Scheduled task '{task_id}' ('{name}') added.")
            return task

    def remove_task(self, task_id: str) -> bool:
        with self._lock:
            if task_id in self.tasks:
                del self.tasks[task_id]
                return True
            return False

    def toggle_task(self, task_id: str, enabled: Optional[bool] = None) -> bool:
        with self._lock:
            if task_id in self.tasks:
                if enabled is None:
                    self.tasks[task_id].enabled = not self.tasks[task_id].enabled
                else:
                    self.tasks[task_id].enabled = enabled
                return self.tasks[task_id].enabled
            return False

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
            if handler:
                result = handler(task.action_payload)
            else:
                result = f"No handler registered for action type '{task.action_type}'"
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
        )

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
                time.sleep(0.5)
        self._thread = threading.Thread(target=_loop, daemon=True)
        self._thread.start()
        logger.info("TaskScheduler daemon thread started.")

    def stop(self):
        with self._lock:
            self._running = False

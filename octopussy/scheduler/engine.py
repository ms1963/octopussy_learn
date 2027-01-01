"""
Production Task Scheduler for Octopussy.
Supports:
- One-off delayed or exact-timestamp execution ("once", e.g. at="16:00" or
  at="2027-01-05 16:00")
- Periodic interval-based execution ("interval", every N seconds)
- Daily execution at a wall-clock time ("daily", time_of_day="08:00",
  optional weekdays [0=Mon .. 6=Sun])
- A task description: for agent_task this is the exact instruction the agent gets
- Run history with the full result of every run, kept in
  <data_dir>/scheduler/history.jsonl next to tasks.json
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
import re
import time
import threading
import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Callable, List, Optional, Dict, Any

logger = logging.getLogger("octopussy.scheduler")

TRIGGER_TYPES = ("once", "interval", "daily", "event")
WEEKDAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
MAX_RESULT_CHARS = 20000      # per run in the history file
MAX_HISTORY_RECORDS = 500     # runs kept in history.jsonl (all tasks together)
_TIME_RE = re.compile(r"^\s*([01]?\d|2[0-3])[:.]([0-5]\d)\s*$")


def _tz(name: Optional[str] = None):
    """Time zone for wall-clock schedules: scheduler.timezone or the system zone."""
    if name:
        try:
            from zoneinfo import ZoneInfo
            return ZoneInfo(name)
        except Exception:
            logger.warning("Unknown scheduler timezone %r, using the system time zone", name)
    return None  # naive datetimes = system local time


def _now_dt(tz) -> datetime:
    return datetime.now(tz) if tz else datetime.now()


def _from_ts(ts: float, tz) -> datetime:
    return datetime.fromtimestamp(ts, tz) if tz else datetime.fromtimestamp(ts)


def parse_time_of_day(value: str) -> str:
    """'8:00', '08.00', '08:00' -> '08:00'. Raises ValueError otherwise."""
    m = _TIME_RE.match(str(value or ""))
    if not m:
        raise ValueError(f"time must be HH:MM (24 h), got {value!r}")
    return f"{int(m.group(1)):02d}:{m.group(2)}"


def parse_weekdays(value: Any) -> List[int]:
    """[0, 2], 'mon,wed', 'Mon Wed', '0,2' -> [0, 2] (0 = Monday). Empty = every day."""
    if value in (None, "", []):
        return []
    items = value if isinstance(value, (list, tuple)) else re.split(r"[\s,;]+", str(value).strip())
    days = set()
    for item in items:
        if item in ("", None):
            continue
        if isinstance(item, int) or str(item).isdigit():
            n = int(item)
            if not 0 <= n <= 6:
                raise ValueError(f"weekday number must be 0 (Mon) .. 6 (Sun), got {n}")
            days.add(n)
            continue
        key = str(item).strip().lower()[:3]
        names = [d.lower() for d in WEEKDAY_NAMES]
        if key not in names:
            raise ValueError(f"unknown weekday {item!r}")
        days.add(names.index(key))
    return sorted(days)


def parse_at(value: Any, now: Optional[float] = None, tz=None) -> float:
    """
    Point in time for a one-time task as epoch seconds.
    - epoch number
    - 'HH:MM': today at that time, tomorrow if it has already passed
    - 'YYYY-MM-DD HH:MM' or ISO 8601 'YYYY-MM-DDTHH:MM[:SS][+01:00]'
    """
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value or "").strip()
    if not text:
        raise ValueError("'at' is empty")
    now_dt = _from_ts(now, tz) if now is not None else _now_dt(tz)
    if _TIME_RE.match(text):
        hh, mm = map(int, parse_time_of_day(text).split(":"))
        target = now_dt.replace(hour=hh, minute=mm, second=0, microsecond=0)
        if target.timestamp() <= now_dt.timestamp():
            target += timedelta(days=1)
        return target.timestamp()
    try:
        dt = datetime.fromisoformat(text.replace(" ", "T", 1) if "T" not in text else text)
    except ValueError:
        raise ValueError(f"'at' must be HH:MM or YYYY-MM-DD HH:MM, got {value!r}") from None
    if dt.tzinfo is None and tz is not None:
        dt = dt.replace(tzinfo=tz)
    return dt.timestamp()


def next_daily_run(time_of_day: str, weekdays: Optional[List[int]] = None,
                   after: Optional[float] = None, tz=None) -> float:
    """Next epoch time strictly after `after` at HH:MM on one of the weekdays."""
    hh, mm = map(int, parse_time_of_day(time_of_day).split(":"))
    base = _from_ts(after, tz) if after is not None else _now_dt(tz)
    for add in range(0, 8):
        day = (base + timedelta(days=add)).replace(hour=hh, minute=mm, second=0, microsecond=0)
        if day.timestamp() <= base.timestamp():
            continue
        if weekdays and day.weekday() not in weekdays:
            continue
        return day.timestamp()
    raise ValueError("no matching weekday")  # unreachable with valid weekdays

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
    description: str = ""          # what the task does; for agent_task the agent's instruction
    time_of_day: str = ""          # "HH:MM" for trigger_type "daily"
    weekdays: List[int] = field(default_factory=list)  # 0=Mon..6=Sun, empty = every day
    last_result: Optional[str] = None  # start of the last result (full text in the history)

    def schedule_text(self, tz=None) -> str:
        """Human-readable schedule, e.g. 'daily at 08:00 (Mon, Fri)'."""
        if self.trigger_type == "interval":
            return f"every {self.interval_seconds:g} s"
        if self.trigger_type == "daily":
            days = ", ".join(WEEKDAY_NAMES[d] for d in self.weekdays) if self.weekdays else "every day"
            return f"daily at {self.time_of_day} ({days})"
        if self.trigger_type == "once":
            return "once at " + _from_ts(self.execute_at, tz).strftime("%Y-%m-%d %H:%M")
        if self.trigger_type == "event":
            return f"on event '{self.event_name}'"
        return self.trigger_type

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
            "created_at": self.created_at,
            "description": self.description,
            "time_of_day": self.time_of_day,
            "weekdays": list(self.weekdays),
            "last_result": self.last_result,
            "schedule": self.schedule_text(),
            "next_run": self.execute_at if self.enabled and self.trigger_type != "event" else None,
        }

class TaskScheduler:
    """
    Thread-safe Scheduled task executor.
    Singleton-capable, provides lifecycle controls and execution monitoring.
    """
    _instance = None

    def __init__(self, persistence_path: Optional[str] = None, tick_interval: float = 0.5,
                 timezone: Optional[str] = None):
        self.tasks: Dict[str, ScheduledTask] = {}
        self._action_handlers: Dict[str, Callable[[Dict[str, Any]], Any]] = {}
        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._lock = threading.RLock()
        self.execution_history: List[Dict[str, Any]] = []
        self.persistence_path = persistence_path
        self.tick_interval = max(0.05, float(tick_interval))
        self._transient: set = set()   # task ids with closure handlers (not persisted)
        self._active: set = set()      # task ids running right now
        self._tasks_mtime = None       # to notice changes by another process (CLI)
        self._history_mtime = None
        self.tz = _tz(timezone)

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
                                          tick_interval=cfg.scheduler.tick_interval,
                                          timezone=getattr(cfg.scheduler, "timezone", "") or None)
        return cls._instance

    # -- persistence ----------------------------------------------------------------
    @property
    def history_path(self) -> Optional[str]:
        if not self.persistence_path:
            return None
        return os.path.join(os.path.dirname(os.path.abspath(self.persistence_path)), "history.jsonl")

    def _load_history(self) -> None:
        path = self.history_path
        if not path or not os.path.exists(path):
            return
        records = []
        try:
            self._history_mtime = os.path.getmtime(path)
            with open(path, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line:
                        try:
                            records.append(json.loads(line))
                        except ValueError:
                            continue
        except OSError as e:
            logger.error("Scheduler history %s unreadable: %s", path, e)
            return
        self.execution_history = records[-MAX_HISTORY_RECORDS:]

    def _append_history(self, record: Dict[str, Any]) -> None:
        with self._lock:
            self.execution_history.append(record)
            trimmed = len(self.execution_history) > MAX_HISTORY_RECORDS
            if trimmed:
                self.execution_history = self.execution_history[-MAX_HISTORY_RECORDS:]
            path = self.history_path
            if not path:
                return
            try:
                os.makedirs(os.path.dirname(path), exist_ok=True)
                if trimmed:
                    tmp = path + ".tmp"
                    with open(tmp, "w", encoding="utf-8") as f:
                        for r in self.execution_history:
                            f.write(json.dumps(r, ensure_ascii=False, default=str) + "\n")
                    os.replace(tmp, path)
                else:
                    with open(path, "a", encoding="utf-8") as f:
                        f.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")
                self._history_mtime = os.path.getmtime(path)
            except OSError as e:
                logger.error("Scheduler history not saved: %s", e)

    def history(self, task_id: Optional[str] = None, limit: int = 50) -> List[Dict[str, Any]]:
        """Runs, newest first, optionally of one task only."""
        path = self.history_path
        if path and os.path.exists(path):
            try:
                if os.path.getmtime(path) != self._history_mtime:
                    with self._lock:
                        self._load_history()  # runs written by another process
            except OSError:
                pass
        with self._lock:
            runs = [r for r in self.execution_history if task_id in (None, r.get("task_id"))]
        return list(reversed(runs))[:max(1, int(limit))]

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
            self._tasks_mtime = os.path.getmtime(self.persistence_path)

    def reload_if_changed(self) -> bool:
        """Pick up tasks another process (e.g. `octopussy schedule add`) wrote to tasks.json."""
        path = self.persistence_path
        if not path or not os.path.exists(path):
            return False
        try:
            mtime = os.path.getmtime(path)
        except OSError:
            return False
        if mtime == self._tasks_mtime:
            return False
        with self._lock:
            keep = {tid: t for tid, t in self.tasks.items()
                    if tid in self._transient or t.action_type.startswith("fn_") or tid in self._active}
            self.tasks = {}
            self.load(history=False)
            self.tasks.update(keep)
        return True

    def load(self, history: bool = True) -> int:
        """Load persisted tasks and restore the handlers of the pattern tasks. Returns the count."""
        if not self.persistence_path or not os.path.exists(self.persistence_path):
            if history:
                self._load_history()
            return 0
        try:
            self._tasks_mtime = os.path.getmtime(self.persistence_path)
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
                if task.trigger_type == "daily" and task.enabled and task.time_of_day:
                    # Missed days while the server was down are skipped, not run in a burst.
                    if task.execute_at < time.time() - 60:
                        task.execute_at = next_daily_run(task.time_of_day, task.weekdays, tz=self.tz)
                self.tasks[task.id] = task
                loaded += 1
        if history:
            self._load_history()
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
                 execute_at: Optional[float] = None,
                 description: str = "",
                 at: Any = None,
                 time_of_day: str = "",
                 weekdays: Any = None) -> ScheduledTask:
        """
        Add or replace a task.
        - trigger_type "interval": every `interval_seconds`
        - "once": at `at` ('16:00' = next 16:00, or 'YYYY-MM-DD HH:MM'), `execute_at`
          (epoch) or after `delay_seconds`
        - "daily": at `time_of_day` ('08:00'), optionally only on `weekdays`
        - "event": when trigger_event(event_name) is called
        For agent_task, `description` is the instruction the agent receives
        (stored as action_payload["task"]).
        """
        if trigger_type not in TRIGGER_TYPES:
            raise ValueError(f"trigger_type must be one of {TRIGGER_TYPES}, got {trigger_type!r}")
        action_payload = dict(action_payload or {})
        description = (description or "").strip()
        if action_type == "agent_task":
            if description:
                action_payload["task"] = description
            elif action_payload.get("task"):
                description = str(action_payload["task"])
            else:
                raise ValueError("agent_task needs a description: the instruction for the agent")
        days = parse_weekdays(weekdays)
        tod = ""
        if trigger_type == "interval" and float(interval_seconds) <= 0:
            raise ValueError("interval_seconds must be greater than 0")
        with self._lock:
            now = time.time()
            if trigger_type == "daily":
                tod = parse_time_of_day(time_of_day)
                execute_at = next_daily_run(tod, days, after=now, tz=self.tz)
            elif trigger_type == "once" and at not in (None, ""):
                execute_at = parse_at(at, now=now, tz=self.tz)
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
                enabled=True,
                description=description,
                time_of_day=tod,
                weekdays=days,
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

        return self._execute_task(task, trigger="manual")

    def _execute_task(self, task: ScheduledTask, trigger: str = "schedule") -> Dict[str, Any]:
        handler = self._action_handlers.get(task.action_type)
        now = time.time()
        with self._lock:
            self._active.add(task.id)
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

        finished = time.time()
        task.last_run = now
        task.run_count += 1
        text = None
        if result is not None and result != "":
            text = result if isinstance(result, str) else json.dumps(result, ensure_ascii=False, default=str)
            if len(text) > MAX_RESULT_CHARS:
                text = text[:MAX_RESULT_CHARS] + f"\n...[truncated to {MAX_RESULT_CHARS} chars]"
        task.last_result = (text or error or "")[:500] or None

        record = {
            "task_id": task.id,
            "name": task.name,
            "description": task.description,
            "trigger": trigger,
            "timestamp": now,
            "duration_s": round(finished - now, 2),
            "status": task.last_status,
            "result": text,
            "error": error
        }
        with self._lock:
            self._active.discard(task.id)
        self._append_history(record)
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
            results.append(self._execute_task(task, trigger="event"))
        return results

    def tick(self, wait: bool = True):
        """Run due tasks. Each runs in its own thread so a long agent task does not
        delay the others; with wait=True tick() returns when they are finished."""
        try:
            self.reload_if_changed()
        except Exception as e:  # a half-written file must not stop the scheduler
            logger.warning("Scheduler reload failed: %s", e)
        now = time.time()
        to_execute = []
        with self._lock:
            for task in list(self.tasks.values()):
                if not task.enabled or task.id in self._active:
                    continue
                if task.trigger_type in ("once", "interval", "daily") and now >= task.execute_at:
                    to_execute.append(task)
                    self._active.add(task.id)
                    if task.trigger_type == "once":
                        task.enabled = False
                    elif task.trigger_type == "interval":
                        task.execute_at = now + task.interval_seconds
                    elif task.trigger_type == "daily":
                        task.execute_at = next_daily_run(task.time_of_day, task.weekdays, after=now, tz=self.tz)

        threads = []
        for task in to_execute:
            th = threading.Thread(target=self._execute_task, args=(task,), daemon=True,
                                  name=f"octopussy-task-{task.id}")
            th.start()
            threads.append(th)
        if wait:
            for th in threads:
                th.join()
        return len(to_execute)

    def start(self):
        with self._lock:
            if self._running:
                return
            self._running = True
        def _loop():
            while self._running:
                try:
                    self.tick(wait=False)
                except Exception as e:
                    logger.error(f"Scheduler tick error: {e}")
                time.sleep(self.tick_interval)
        self._thread = threading.Thread(target=_loop, daemon=True)
        self._thread.start()
        logger.info("TaskScheduler daemon thread started.")

    def stop(self):
        with self._lock:
            self._running = False

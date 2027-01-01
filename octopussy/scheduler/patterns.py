"""
High-Level Autonomous Scheduler Patterns & Helpers for Octopussy.

Includes convenience builders for:
1. Periodic Recurring Tasks (e.g., Every N hours collect web news & create newsletter)
2. One-Time Tasks (e.g., At a specific clock time like 13:00, compose and send an email)
3. Event-Driven Tasks (e.g., Whenever an email arrives, trigger an immediate notification via Telegram)
"""

import time
import datetime
from typing import Dict, Any, Optional, Callable
from octopussy.scheduler.engine import TaskScheduler, ScheduledTask

# Default handlers of the patterns. They depend only on the task payload, so the
# scheduler can restore them after a restart (restore_pattern_handlers).
_DEFAULT_TOPIC = "Agentic AI news on the web"
_DEFAULT_FORMAT = "small markdown newsletter"


def newsletter_handler(payload: Dict[str, Any]) -> Any:
    from octopussy.runtime import run_agent_task
    search_query = payload.get("topic", _DEFAULT_TOPIC)
    return run_agent_task(
        f"Research the latest developments on: {search_query}. Use the available tools "
        f"(web_search, web_fetch, wiki_search, MCP tools) to collect current sources, then write "
        f"a concise newsletter with key takeaways and source links. "
        f"Format: {payload.get('format', _DEFAULT_FORMAT)}.",
        instructions="You are a professional automated tech curator. Only report facts found with tools.",
        user_id="scheduler", role="user")


def email_handler(payload: Dict[str, Any]) -> Any:
    from octopussy.llm.factory import create_llm_provider
    from octopussy.llm.budgeted import with_budget
    from octopussy.llm.base import Message
    from octopussy.channels.gateway import ChannelGateway

    user_prompt = payload.get("prompt") or (f"Compose an executive status update email to "
                                            f"{payload.get('recipient')} regarding {payload.get('subject')}.")
    llm = with_budget(create_llm_provider(), "scheduler")
    resp = llm.generate([
        Message(role="system", content="You are Octopussy Autonomous Mail Dispatcher."),
        Message(role="user", content=user_prompt)
    ])
    mail_body = resp.content
    gateway = ChannelGateway.get_instance()
    dispatch_res = gateway.send_message("email", payload.get("recipient"), mail_body, subject=payload.get("subject"))
    return {"recipient": payload.get("recipient"), "subject": payload.get("subject"),
            "email_body": mail_body, "dispatched": dispatch_res}


def telegram_alert_handler(payload: Dict[str, Any]) -> Any:
    event_arg = payload.get("event_arg") or {}
    sender = event_arg.get("sender", "Unknown Sender")
    subject = event_arg.get("subject", "No Subject")
    preview = event_arg.get("preview", "")[:120]
    telegram_msg = (
        f"🚨 [Octopussy Alert] New Email Received!\n"
        f"• From: {sender}\n"
        f"• Subject: {subject}\n"
        f"• Preview: {preview}..."
    )
    from octopussy.channels.gateway import ChannelGateway
    gateway = ChannelGateway.get_instance()
    alert_res = gateway.send_message("telegram", payload.get("chat_id"), telegram_msg)
    return {"event": "mail_arrived", "chat_id": payload.get("chat_id"), "alert": telegram_msg,
            "dispatched": alert_res}


_PATTERN_HANDLERS = {"newsletter_": newsletter_handler, "email_": email_handler,
                     "telegram_alert_": telegram_alert_handler}


def restore_pattern_handlers(scheduler: TaskScheduler) -> int:
    """Register the default handlers for persisted pattern tasks that have none. Returns the count."""
    restored = 0
    for task in list(scheduler.tasks.values()):
        if task.action_type in scheduler._action_handlers:
            continue
        for prefix, handler in _PATTERN_HANDLERS.items():
            if task.action_type.startswith(prefix):
                scheduler.register_handler(task.action_type, handler)
                restored += 1
                break
    return restored


def _register(sched: TaskScheduler, action_type: str, default_handler, custom_action) -> bool:
    """Register the handler; returns True when it is a closure (task must not be persisted)."""
    if custom_action:
        sched.register_handler(action_type, custom_action)
        return True
    sched.register_handler(action_type, default_handler)
    return False

class AutonomousSchedulerPatterns:
    """Convenience builder and runner for production autonomous scheduling patterns."""

    @staticmethod
    def calculate_next_time_epoch(target_time_str: str) -> float:
        """
        Calculates the timestamp for the next occurrence of a 'HH:MM' or 'HH:MM:SS' time string.
        If the target time today has already elapsed, schedules it for the same time tomorrow.
        """
        parts = [int(p) for p in target_time_str.strip().split(":")]
        target_hour = parts[0]
        target_minute = parts[1] if len(parts) > 1 else 0
        target_second = parts[2] if len(parts) > 2 else 0

        now = datetime.datetime.now()
        target_dt = now.replace(hour=target_hour, minute=target_minute, second=target_second, microsecond=0)
        if target_dt.timestamp() <= now.timestamp():
            target_dt += datetime.timedelta(days=1)
        return target_dt.timestamp()

    @staticmethod
    def schedule_recurring_news_digest(
        scheduler: Optional[TaskScheduler] = None,
        task_id: str = "recurring_agentic_ai_newsletter",
        interval_hours: float = 6.0,
        topic: str = "Agentic AI news on the web",
        newsletter_format: str = "small markdown newsletter",
        custom_action: Optional[Callable[[Dict[str, Any]], Any]] = None
    ) -> ScheduledTask:
        """
        Example 1 (Regular tasks):
        From now, every N hours (default: 6 hours), collect news and present it in a newsletter.
        """
        sched = scheduler or TaskScheduler.get_instance()
        action_type = f"newsletter_{task_id}"
        transient = _register(sched, action_type, newsletter_handler, custom_action)

        interval_seconds = interval_hours * 3600.0
        task = sched.add_task(
            task_id=task_id,
            name=f"Recurring Newsletter: {topic} (Every {interval_hours}h)",
            action_type=action_type,
            action_payload={"topic": topic, "format": newsletter_format},
            trigger_type="interval",
            interval_seconds=interval_seconds,
            execute_at=time.time() + interval_seconds
        )
        if transient:
            sched.mark_transient(task_id)
        return task

    @staticmethod
    def schedule_one_time_email(
        scheduler: Optional[TaskScheduler] = None,
        task_id: str = "onetime_email_dispatch",
        target_time: str = "13:00",
        recipient: str = "user_x@example.com",
        subject: str = "Autonomous Progress Report",
        prompt: Optional[str] = None,
        custom_action: Optional[Callable[[Dict[str, Any]], Any]] = None
    ) -> ScheduledTask:
        """
        Example 2 (One time tasks):
        At a specified time (e.g. 13:00), create an email to user X and dispatch it.
        """
        sched = scheduler or TaskScheduler.get_instance()
        action_type = f"email_{task_id}"
        transient = _register(sched, action_type, email_handler, custom_action)
        execute_timestamp = AutonomousSchedulerPatterns.calculate_next_time_epoch(target_time)

        task = sched.add_task(
            task_id=task_id,
            name=f"One-Time Email Dispatch to {recipient} at {target_time}",
            action_type=action_type,
            action_payload={"recipient": recipient, "subject": subject, "prompt": prompt},
            trigger_type="once",
            execute_at=execute_timestamp
        )
        if transient:
            sched.mark_transient(task_id)
        return task

    @staticmethod
    def schedule_email_to_telegram_alert(
        scheduler: Optional[TaskScheduler] = None,
        task_id: str = "event_email_arrived_telegram_alert",
        telegram_chat_id: str = "@my_telegram_channel",
        custom_action: Optional[Callable[[Dict[str, Any]], Any]] = None
    ) -> ScheduledTask:
        """
        Example 3 (Event based):
        Whenever an email arrives ('mail_arrived' event), send a short notice via Telegram.
        """
        sched = scheduler or TaskScheduler.get_instance()
        action_type = f"telegram_alert_{task_id}"
        event_name = "mail_arrived"
        transient = _register(sched, action_type, telegram_alert_handler, custom_action)

        task = sched.add_task(
            task_id=task_id,
            name=f"Telegram Alert on Mail Arrival -> {telegram_chat_id}",
            action_type=action_type,
            action_payload={"chat_id": telegram_chat_id},
            trigger_type="event",
            event_name=event_name
        )
        if transient:
            sched.mark_transient(task_id)
        return task

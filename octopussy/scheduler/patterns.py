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

        def _handler(payload):
            if custom_action:
                return custom_action(payload)
            from octopussy.llm.factory import create_llm_provider
            from octopussy.llm.base import Message
            from octopussy.tools.builtin import create_default_registry

            reg = create_default_registry()
            # Perform search if wiki/web tool is available
            search_query = payload.get("topic", topic)
            tool_res = ""
            if reg.has("wiki_search"):
                tool_res = reg.execute("wiki_search", query=search_query)

            llm = create_llm_provider()
            prompt = (
                f"You are the Octopussy Autonomous Research Agent. "
                f"Topic: {search_query}. "
                f"Format: {payload.get('format', newsletter_format)}. "
                f"Local context: {tool_res}. "
                f"Synthesize the latest developments into a concise, punchy executive newsletter with key takeaways."
            )
            resp = llm.generate([
                Message(role="system", content="You are a professional automated tech curator."),
                Message(role="user", content=prompt)
            ])
            return resp.content

        sched.register_handler(action_type, _handler)

        interval_seconds = interval_hours * 3600.0
        return sched.add_task(
            task_id=task_id,
            name=f"Recurring Newsletter: {topic} (Every {interval_hours}h)",
            action_type=action_type,
            action_payload={"topic": topic, "format": newsletter_format},
            trigger_type="interval",
            interval_seconds=interval_seconds,
            execute_at=time.time() + interval_seconds
        )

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

        def _handler(payload):
            if custom_action:
                return custom_action(payload)
            from octopussy.llm.factory import create_llm_provider
            from octopussy.llm.base import Message
            from octopussy.channels.gateway import ChannelGateway

            user_prompt = payload.get("prompt") or f"Compose an executive status update email to {payload.get('recipient')} regarding {payload.get('subject')}."
            llm = create_llm_provider()
            resp = llm.generate([
                Message(role="system", content="You are Octopussy Autonomous Mail Dispatcher."),
                Message(role="user", content=user_prompt)
            ])
            mail_body = resp.content

            # Dispatch via email channel gateway adapter if active
            gateway = ChannelGateway.get_instance()
            dispatch_res = gateway.send_message(
                channel="email",
                recipient=payload.get("recipient"),
                content=mail_body,
                metadata={"subject": payload.get("subject")}
            )
            return {
                "recipient": payload.get("recipient"),
                "subject": payload.get("subject"),
                "email_body": mail_body,
                "dispatched": dispatch_res
            }

        sched.register_handler(action_type, _handler)
        execute_timestamp = AutonomousSchedulerPatterns.calculate_next_time_epoch(target_time)

        return sched.add_task(
            task_id=task_id,
            name=f"One-Time Email Dispatch to {recipient} at {target_time}",
            action_type=action_type,
            action_payload={"recipient": recipient, "subject": subject, "prompt": prompt},
            trigger_type="once",
            execute_at=execute_timestamp
        )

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

        def _handler(payload):
            if custom_action:
                return custom_action(payload)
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
            alert_res = gateway.send_message(
                channel="telegram",
                recipient=payload.get("chat_id", telegram_chat_id),
                content=telegram_msg
            )
            return {
                "event": "mail_arrived",
                "chat_id": payload.get("chat_id"),
                "alert": telegram_msg,
                "dispatched": alert_res
            }

        sched.register_handler(action_type, _handler)

        return sched.add_task(
            task_id=task_id,
            name=f"Telegram Alert on Mail Arrival -> {telegram_chat_id}",
            action_type=action_type,
            action_payload={"chat_id": telegram_chat_id},
            trigger_type="event",
            event_name=event_name
        )

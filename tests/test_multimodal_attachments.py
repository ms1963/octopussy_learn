import os
import base64
import tempfile
from octopussy.llm.attachment import Attachment
from octopussy.llm.base import Message, LLMResponse, BaseLLMProvider
from octopussy.memory.working import WorkingMemory
from octopussy.llm.openrouter import OpenRouterProvider
from octopussy.scheduler.engine import TaskScheduler
from octopussy.scheduler.patterns import AutonomousSchedulerPatterns

def test_attachment_creation_and_text_decoding():
    raw_text = "Octopussy Autonomous Agent Task Specification v1.0"
    att = Attachment.from_text(raw_text, filename="spec.txt")
    assert att.type == "text"
    assert att.filename == "spec.txt"
    assert att.mime_type == "text/plain"
    assert att.text_content == raw_text
    assert "--- Attached Text Document: spec.txt" in att.format_as_text_context()
    assert att.data_bytes == raw_text.encode("utf-8")
    assert att.data_base64 is not None

def test_attachment_from_temp_file():
    with tempfile.NamedTemporaryFile(suffix=".json", mode="w", delete=False) as f:
        f.write('{"key": "value", "status": "active"}')
        temp_path = f.name

    try:
        att = Attachment.from_file(temp_path)
        assert att.type == "text"
        assert att.mime_type == "application/json"
        assert '{"key": "value"' in att.text_content
        d = att.to_dict()
        assert d["type"] == "text"
        assert d["filename"] == os.path.basename(temp_path)
    finally:
        os.remove(temp_path)

def test_attachment_image_and_base64_multimodal_part():
    fake_png = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    att = Attachment(type="image", filename="sample.png", data_bytes=fake_png)
    assert att.mime_type == "image/png"
    assert att.data_base64 is not None

    openrouter_part = att.to_openrouter_part()
    assert openrouter_part["type"] == "image_url"
    assert openrouter_part["image_url"]["url"].startswith("data:image/png;base64,")

def test_attachment_audio_and_video():
    # Audio
    fake_audio = b"ID3\x03\x00\x00\x00\x00\x00\x00"
    audio_att = Attachment(type="audio", filename="memo.mp3", data_bytes=fake_audio)
    assert audio_att.mime_type == "audio/mpeg"
    part = audio_att.to_openrouter_part()
    assert part["type"] == "input_audio"
    assert part["input_audio"]["format"] == "mp3"

    # Video
    video_att = Attachment(
        type="video",
        filename="demo.mp4",
        mime_type="video/mp4",
        metadata={"duration": "45s"}
    )
    context_str = video_att.format_as_text_context()
    assert "[Attached Video Media: demo.mp4" in context_str
    assert "duration: 45s" in context_str

def test_message_with_attachments_context():
    msg = Message(role="user", content="Review these system documents and diagram:")
    doc_att = Attachment.from_text("Database schema: tables=users, sessions", filename="schema.sql")
    img_att = Attachment(type="image", filename="arch.png", data_bytes=b"dummy_png_bytes")

    msg.add_attachment(doc_att)
    msg.add_attachment(img_att)

    assert len(msg.attachments) == 2
    full_text = msg.get_full_text()
    assert "Review these system documents" in full_text
    assert "Database schema: tables=users, sessions" in full_text
    assert "[Attached Image: arch.png" in full_text

def test_openrouter_payload_formatting():
    client = OpenRouterProvider(api_key="test-key", model="openai/gpt-4o")
    img_att = Attachment(
        type="image",
        filename="diagram.jpg",
        mime_type="image/jpeg",
        data_base64="aGVsbG8="
    )
    msg = Message(role="user", content="Explain this diagram", attachments=[img_att])

    payload = client._format_messages_payload([msg])
    assert len(payload) == 1
    content_parts = payload[0]["content"]
    assert isinstance(content_parts, list)
    assert content_parts[0] == {"type": "text", "text": "Explain this diagram"}
    assert content_parts[1]["type"] == "image_url"
    assert content_parts[1]["image_url"]["url"] == "data:image/jpeg;base64,aGVsbG8="

def test_working_memory_turn_with_attachments():
    wm = WorkingMemory(max_turns=5)
    att_dict = {"type": "image", "filename": "chart.png", "mime_type": "image/png"}
    wm.add_turn("user", "Here is the chart", attachments=[att_dict])

    turns = wm.get_context()
    assert len(turns) == 1
    assert turns[0]["role"] == "user"
    assert turns[0]["attachments"] == [att_dict]

def test_scheduler_example1_recurring():
    sched = TaskScheduler()
    executed = []
    task = AutonomousSchedulerPatterns.schedule_recurring_news_digest(
        scheduler=sched,
        task_id="test_news",
        interval_hours=6.0,
        custom_action=lambda payload: executed.append(payload)
    )
    assert task.trigger_type == "interval"
    assert task.interval_seconds == 21600.0
    sched.run_task_now("test_news")
    assert len(executed) == 1

def test_scheduler_example2_onetime():
    sched = TaskScheduler()
    sent_emails = []
    task = AutonomousSchedulerPatterns.schedule_one_time_email(
        scheduler=sched,
        task_id="test_mail",
        target_time="13:00",
        recipient="user_x@example.com",
        custom_action=lambda payload: sent_emails.append(payload)
    )
    assert task.trigger_type == "once"
    sched.run_task_now("test_mail")
    assert len(sent_emails) == 1
    assert sent_emails[0]["recipient"] == "user_x@example.com"

def test_scheduler_example3_event_telegram():
    sched = TaskScheduler()
    alerts = []
    AutonomousSchedulerPatterns.schedule_email_to_telegram_alert(
        scheduler=sched,
        task_id="test_alert",
        telegram_chat_id="@my_chat",
        custom_action=lambda payload: alerts.append(payload)
    )
    results = sched.trigger_event("mail_arrived", {
        "sender": "sender@test.com",
        "subject": "System Warning",
        "preview": "High memory consumption detected."
    })
    assert len(alerts) == 1
    assert alerts[0]["chat_id"] == "@my_chat"

import unittest
import time
import os
import tempfile
from octopussy.channels.gateway import ChannelGateway, BaseChannelAdapter
from octopussy.scheduler.engine import TaskScheduler
from octopussy.multimodal.attachments import AttachmentProcessor
from octopussy.multimodal.speech import SpeechEngine
from octopussy.i18n.locales import I18nManager

class MockChannel(BaseChannelAdapter):
    def __init__(self):
        self.sent = []
        self.incoming = {"sender": "user42", "text": "Hello bot"}

    def send(self, recipient: str, text: str) -> bool:
        self.sent.append((recipient, text))
        return True

    def receive(self):
        msg = self.incoming
        self.incoming = None
        return msg

class TestChannelsSchedulerMultimodal(unittest.TestCase):
    def test_channel_gateway(self):
        gateway = ChannelGateway()
        mock_chan = MockChannel()
        gateway.register_adapter("telegram", mock_chan)

        reply = gateway.poll_and_process("telegram", lambda text: f"Echo: {text}")
        self.assertEqual(reply, "Echo: Hello bot")
        self.assertEqual(len(mock_chan.sent), 1)
        self.assertEqual(mock_chan.sent[0], ("user42", "Echo: Hello bot"))

    def test_scheduler_once_and_event(self):
        scheduler = TaskScheduler()
        executed = []

        scheduler.schedule_once("task1", lambda: executed.append("once"), delay_seconds=0.01)
        scheduler.schedule_on_event("task2", lambda val: executed.append(f"event:{val}"), event_name="deploy")

        time.sleep(0.05)
        scheduler.tick()
        self.assertIn("once", executed)

        scheduler.trigger_event("deploy", "v1.0")
        self.assertIn("event:v1.0", executed)

    def test_multimodal_attachment(self):
        with tempfile.NamedTemporaryFile(suffix=".txt", delete=False) as tf:
            tf.write(b"multimodal document text")
            tf_path = tf.name
        try:
            att = AttachmentProcessor.process_file(tf_path, embed_data=True)
            self.assertEqual(att.media_category, "document")
            self.assertIsNotNone(att.data_base64)
        finally:
            os.remove(tf_path)

    def test_speech_engine(self):
        import shutil
        from octopussy.multimodal.speech import SpeechUnavailableError
        engine = SpeechEngine()
        engine.stt_command = None
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tf:
            wav_path = tf.name
        try:
            if any(shutil.which(b) for b in ("espeak-ng", "espeak", "pico2wave")):
                self.assertTrue(engine.text_to_speech("Octopussy is online", wav_path))
            else:
                with self.assertRaises(SpeechUnavailableError):
                    engine.text_to_speech("Octopussy is online", wav_path)
            # STT: a real engine or a clear error; never a fixed transcript.
            try:
                import faster_whisper  # noqa: F401
                has_stt = True
            except ImportError:
                try:
                    import whisper  # noqa: F401
                    has_stt = True
                except ImportError:
                    has_stt = False
            if not has_stt:
                with self.assertRaises(SpeechUnavailableError):
                    engine.speech_to_text(wav_path)
        finally:
            if os.path.exists(wav_path):
                os.remove(wav_path)

    def test_i18n_manager(self):
        i18n = I18nManager("en")
        self.assertEqual(i18n.t("welcome"), "Welcome to Octopussy Agentic AI Platform")
        i18n.set_language("de")
        self.assertIn("Willkommen", i18n.t("welcome"))
        i18n.set_language("fr")
        self.assertIn("Bienvenue", i18n.t("welcome"))

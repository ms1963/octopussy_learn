"""Scheduler: task description, once-at / daily schedules, persisted run history."""

import json
import os
import tempfile
import time
import unittest
from datetime import datetime

from octopussy.scheduler.engine import (
    TaskScheduler, next_daily_run, parse_at, parse_time_of_day, parse_weekdays,
)


def ts(y, mo, d, h, mi):
    return datetime(y, mo, d, h, mi).timestamp()


class ScheduleMathTest(unittest.TestCase):
    def test_time_and_weekdays(self):
        self.assertEqual(parse_time_of_day("8:00"), "08:00")
        self.assertEqual(parse_time_of_day("16.30"), "16:30")
        with self.assertRaises(ValueError):
            parse_time_of_day("25:00")
        self.assertEqual(parse_weekdays("mon, wed"), [0, 2])
        self.assertEqual(parse_weekdays([4, "Sat"]), [4, 5])
        self.assertEqual(parse_weekdays(""), [])
        with self.assertRaises(ValueError):
            parse_weekdays("funday")

    def test_parse_at(self):
        now = ts(2027, 1, 1, 10, 0)
        self.assertEqual(parse_at("16:00", now=now), ts(2027, 1, 1, 16, 0))
        self.assertEqual(parse_at("09:00", now=now), ts(2027, 1, 2, 9, 0))   # passed -> tomorrow
        self.assertEqual(parse_at("2027-03-05 07:15", now=now), ts(2027, 3, 5, 7, 15))
        self.assertEqual(parse_at("2027-03-05T07:15", now=now), ts(2027, 3, 5, 7, 15))
        with self.assertRaises(ValueError):
            parse_at("tomorrow", now=now)

    def test_next_daily_run(self):
        fri_10 = ts(2027, 1, 1, 10, 0)  # 2027-01-01 is a Friday
        self.assertEqual(next_daily_run("08:00", after=fri_10), ts(2027, 1, 2, 8, 0))
        self.assertEqual(next_daily_run("12:00", after=fri_10), ts(2027, 1, 1, 12, 0))
        self.assertEqual(next_daily_run("08:00", [0, 1, 2, 3, 4], after=fri_10), ts(2027, 1, 4, 8, 0))


class SchedulerTasksTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.path = os.path.join(self.dir, "scheduler", "tasks.json")
        self.s = TaskScheduler(persistence_path=self.path)
        self.s.register_handler("echo", lambda p: "full result " + "x" * 1000)

    def test_agent_task_description_becomes_instruction(self):
        t = self.s.add_task("a", "A", "agent_task", trigger_type="daily", time_of_day="08:00",
                            description="Summarize the news")
        self.assertEqual(t.action_payload["task"], "Summarize the news")
        self.assertEqual(t.to_dict()["schedule"], "daily at 08:00 (every day)")
        with self.assertRaises(ValueError):
            self.s.add_task("b", "B", "agent_task", trigger_type="interval", interval_seconds=60)

    def test_once_and_daily_run_and_reschedule(self):
        once = self.s.add_task("o", "O", "echo", trigger_type="once", execute_at=time.time() - 1)
        daily = self.s.add_task("d", "D", "echo", trigger_type="daily", time_of_day="08:00")
        daily.execute_at = time.time() - 1
        self.assertEqual(self.s.tick(), 2)
        self.assertFalse(once.enabled)
        self.assertIsNone(once.to_dict()["next_run"])
        self.assertGreater(daily.execute_at, time.time())
        self.assertEqual(daily.run_count, 1)
        self.assertEqual(self.s.tick(), 0)

    def test_history_is_persisted_with_full_result(self):
        self.s.add_task("e", "E", "echo", trigger_type="interval", interval_seconds=3600)
        self.s.run_task_now("e")
        runs = self.s.history("e")
        self.assertEqual(len(runs), 1)
        self.assertEqual(len(runs[0]["result"]), len("full result ") + 1000)
        self.assertEqual(runs[0]["trigger"], "manual")
        with open(os.path.join(self.dir, "scheduler", "history.jsonl"), encoding="utf-8") as f:
            self.assertEqual(json.loads(f.readline())["task_id"], "e")
        again = TaskScheduler(persistence_path=self.path)
        self.assertEqual(again.history("e")[0]["result"], runs[0]["result"])
        self.assertEqual(again.tasks["e"].last_result[:11], "full result")

    def test_tasks_added_by_another_process_are_picked_up(self):
        other = TaskScheduler(persistence_path=self.path)
        time.sleep(0.02)
        other.add_task("w", "W", "wiki_index", trigger_type="interval", interval_seconds=3600)
        os.utime(self.path, (time.time() + 1, time.time() + 1))  # coarse mtime resolution on some FS
        self.assertTrue(self.s.reload_if_changed())
        self.assertIn("w", self.s.tasks)

    def test_old_tasks_file_still_loads(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump({"version": 1, "tasks": [{"id": "old", "name": "Old", "action_type": "system_diagnosis",
                                                "action_payload": {}, "trigger_type": "interval",
                                                "interval_seconds": 60.0, "execute_at": 0}]}, f)
        s = TaskScheduler(persistence_path=self.path)
        self.assertEqual(s.tasks["old"].description, "")
        self.assertEqual(s.list_tasks()[0]["schedule"], "every 60 s")


if __name__ == "__main__":
    unittest.main()

import unittest
from unittest.mock import MagicMock, patch

from src.notify import format_run_message, send_notifications, validate_http_url
from src.runner.checkin import CheckinResult
from src.scheduler import MAX_RETRY_ATTEMPTS, TaskScheduler


class TestNotify(unittest.TestCase):
    def test_validate_http_url(self) -> None:
        self.assertEqual(validate_http_url("https://api.day.app/"), "https://api.day.app")
        with self.assertRaises(ValueError):
            validate_http_url("ftp://example.com")
        with self.assertRaises(ValueError):
            validate_http_url("http://169.254.169.254/latest")

    def test_format_run_message_variants(self) -> None:
        title, body = format_run_message(
            {"崩坏3": "signed", "绝区零": "unbound"},
            {"崩坏3": "簽到成功", "绝区零": "未綁定"},
            lang="zh-TW",
        )
        self.assertIn("完成", title)
        self.assertIn("✅ 崩坏3: 簽到成功", body)
        self.assertIn("⏭️ 绝区零: 未綁定", body)

        c_title, _ = format_run_message({"原神": "captcha"}, captcha_required=True, lang="zh-TW")
        self.assertIn("人機驗證", c_title)

        f_title, f_body = format_run_message({"原神": "failed"}, error="boom", lang="en")
        self.assertIn("Failed", f_title)
        self.assertIn("Error: boom", f_body)

    @patch("src.notify.urllib.request.urlopen")
    def test_send_notifications_telegram_and_bark(self, mock_urlopen: MagicMock) -> None:
        resp = MagicMock()
        resp.status = 200
        resp.__enter__.return_value = resp
        mock_urlopen.return_value = resp

        cfg = {
            "notify": {
                "telegram": {"enabled": True, "bot_token": "bot123:abc", "chat_id": "999"},
                "bark": {"enabled": True, "server": "https://api.day.app", "device_key": "k1"},
            }
        }
        res = send_notifications(cfg, "Title", "Body")
        self.assertEqual(res, {"telegram": "ok", "bark": "ok"})
        self.assertEqual(mock_urlopen.call_count, 2)


class TestScheduler(unittest.TestCase):
    def test_scheduler_registers_00_05_cron(self) -> None:
        logs: list[str] = []
        sched = TaskScheduler(log_fn=logs.append, on_trigger=lambda: None)
        sched.start()
        try:
            sched.apply(
                {
                    "schedule": {
                        "enabled": True,
                        "cron": "05 00 * * *",
                        "timezone": "Asia/Hong_Kong",
                    }
                }
            )
            nxt = sched.next_run_time()
            self.assertIsNotNone(nxt)
            assert nxt is not None
            self.assertIn("T00:05:00+08:00", nxt)
        finally:
            sched.shutdown()

    def test_retry_scheduler_only_retries_failed_games_up_to_3_times(self) -> None:
        logs: list[str] = []
        sched = TaskScheduler(log_fn=logs.append, on_trigger=lambda: None)
        sched.start()
        try:
            cfg = {"schedule": {"timezone": "Asia/Hong_Kong"}}
            results = [
                CheckinResult("崩坏3", "signed", "ok"),
                CheckinResult("原神", "failed", "timeout"),
            ]
            for expected_attempt in range(1, MAX_RETRY_ATTEMPTS + 1):
                queued = sched.schedule_retry_if_needed(results, cfg)
                self.assertEqual(queued, ["原神"])
                self.assertEqual(sched.retry_count, expected_attempt)
                self.assertEqual(sched.pending_retry_games, ["原神"])
                self.assertIsNotNone(sched.next_retry_time())

            # 4th attempt should be rejected
            self.assertEqual(sched.schedule_retry_if_needed(results, cfg), [])
            self.assertEqual(sched.retry_count, MAX_RETRY_ATTEMPTS)

            # Cancel resets state
            sched.cancel_retry()
            self.assertEqual(sched.retry_count, 0)
            self.assertIsNone(sched.next_retry_time())

            # Captcha never auto-retries
            captcha_res = [CheckinResult("原神", "captcha", "slider")]
            self.assertEqual(sched.schedule_retry_if_needed(captcha_res, cfg), [])
        finally:
            sched.shutdown()


if __name__ == "__main__":
    unittest.main()

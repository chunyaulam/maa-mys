import copy
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from src.config import DEFAULT_CONFIG, MASK_PLACEHOLDER
from src.web.server import create_app


class TestWebAPI(unittest.TestCase):
    def _make_cfg(self, auth_token: str = "") -> dict:
        cfg = copy.deepcopy(DEFAULT_CONFIG)
        cfg["notify"]["telegram"]["bot_token"] = "secret-tg-token"
        cfg["notify"]["bark"]["device_key"] = "secret-bark-key"
        cfg["web"]["auth_token"] = auth_token
        return cfg

    def test_index_and_masked_status(self) -> None:
        cfg = self._make_cfg()
        with (
            patch("src.web.server.load_config", return_value=cfg),
            patch("src.web.routes_core.load_config", return_value=cfg),
        ):
            app = create_app()
            with TestClient(app) as client:
                r_html = client.get("/")
                self.assertEqual(r_html.status_code, 200)
                self.assertIn("maa-mys", r_html.text)

                r_status = client.get("/api/status")
                self.assertEqual(r_status.status_code, 200)
                data = r_status.json()
                self.assertEqual(
                    data["config"]["notify"]["telegram"]["bot_token"],
                    MASK_PLACEHOLDER,
                )
                self.assertEqual(
                    data["config"]["notify"]["bark"]["device_key"],
                    MASK_PLACEHOLDER,
                )
                self.assertIn("next_run", data)

    def test_auth_token_middleware(self) -> None:
        cfg = self._make_cfg(auth_token="my-secret-token")
        with (
            patch("src.web.server.load_config", return_value=cfg),
            patch("src.web.routes_core.load_config", return_value=cfg),
        ):
            app = create_app()
            with TestClient(app) as client:
                self.assertEqual(client.get("/api/status").status_code, 401)
                self.assertEqual(
                    client.get(
                        "/api/status",
                        headers={"Authorization": "Bearer wrong"},
                    ).status_code,
                    401,
                )
                self.assertEqual(
                    client.get(
                        "/api/status",
                        headers={"Authorization": "Bearer my-secret-token"},
                    ).status_code,
                    200,
                )

    def test_config_update_preserves_masked_secrets_and_validates_cron(self) -> None:
        cfg = self._make_cfg(auth_token="tok-1")
        saved: list[dict] = []

        with (
            patch("src.web.server.load_config", return_value=cfg),
            patch("src.web.routes_core.load_config", return_value=cfg),
            patch("src.web.routes_core.save_config", side_effect=lambda d: saved.append(d)),
        ):
            app = create_app()
            with TestClient(app) as client:
                headers = {"Authorization": "Bearer tok-1"}

                # Invalid cron -> 422
                bad_payload = copy.deepcopy(cfg)
                bad_payload["schedule"]["cron"] = "not a cron"
                r_bad = client.post("/api/config", json=bad_payload, headers=headers)
                self.assertEqual(r_bad.status_code, 422)

                # Masked secrets sent back -> original secrets preserved on save
                masked_payload = copy.deepcopy(cfg)
                masked_payload["notify"]["telegram"]["bot_token"] = MASK_PLACEHOLDER
                masked_payload["notify"]["bark"]["device_key"] = MASK_PLACEHOLDER
                masked_payload["web"]["auth_token"] = MASK_PLACEHOLDER
                r_ok = client.post("/api/config", json=masked_payload, headers=headers)
                self.assertEqual(r_ok.status_code, 200)
                self.assertEqual(len(saved), 1)
                self.assertEqual(saved[0]["notify"]["telegram"]["bot_token"], "secret-tg-token")
                self.assertEqual(saved[0]["notify"]["bark"]["device_key"], "secret-bark-key")
                self.assertEqual(saved[0]["web"]["auth_token"], "tok-1")

    def test_run_and_stop_endpoints(self) -> None:
        cfg = self._make_cfg()
        with (
            patch("src.web.server.load_config", return_value=cfg),
            patch("src.web.routes_core.load_config", return_value=cfg),
            patch("src.web.runtime.load_config", return_value=cfg),
            patch("src.web.runtime.run_checkin", return_value=[]),
        ):
            app = create_app()
            with TestClient(app) as client:
                r_run = client.post("/api/run", json={"games": ["崩坏3"]})
                self.assertEqual(r_run.status_code, 200)
                self.assertTrue(r_run.json()["started"])

                r_stop = client.post("/api/stop")
                self.assertEqual(r_stop.status_code, 200)

    def test_notify_test_endpoint_unmasks_payload(self) -> None:
        cfg = self._make_cfg()
        captured: list[dict] = []
        with (
            patch("src.web.server.load_config", return_value=cfg),
            patch("src.web.routes_core.load_config", return_value=cfg),
            patch(
                "src.web.routes_core.send_test_notification",
                side_effect=lambda c, on_log=None: captured.append(c) or {"telegram": "ok"},
            ),
        ):
            app = create_app()
            with TestClient(app) as client:
                payload = copy.deepcopy(cfg)
                payload["notify"]["telegram"]["enabled"] = True
                payload["notify"]["telegram"]["bot_token"] = MASK_PLACEHOLDER
                r = client.post("/api/notify/test", json=payload)
                self.assertEqual(r.status_code, 200)
                self.assertEqual(r.json()["results"], {"telegram": "ok"})
                self.assertEqual(
                    captured[0]["notify"]["telegram"]["bot_token"],
                    "secret-tg-token",
                )

    def test_stream_toggle_and_remote_input(self) -> None:
        cfg = self._make_cfg()
        with (
            patch("src.web.server.load_config", return_value=cfg),
            patch("src.web.runtime.load_config", return_value=cfg),
            patch("src.web.runtime.save_config"),
            patch("src.web.routes_core.load_config", return_value=cfg),
            patch("src.web.routes_media.load_config", return_value=cfg),
        ):
            app = create_app()
            with TestClient(app) as client:
                rt = app.state.runtime
                # Default mode is auto: paused when idle, open when running
                r_status = client.get("/api/status")
                self.assertEqual(r_status.json()["stream_mode"], "auto")
                self.assertTrue(r_status.json()["stream_paused"])

                # Switch to 'on': open whenever website is connected (including refresh)
                r_on = client.post("/api/stream/mode", json={"mode": "on"})
                self.assertEqual(r_on.status_code, 200)
                self.assertEqual(r_on.json()["stream_mode"], "on")
                self.assertFalse(r_on.json()["stream_paused"])
                self.assertEqual(client.get("/").status_code, 200)
                self.assertFalse(rt.stream_paused)

                # Switch to 'off': closed at all times (even while running)
                r_off = client.post("/api/stream/mode", json={"mode": "off"})
                self.assertEqual(r_off.status_code, 200)
                self.assertTrue(r_off.json()["stream_paused"])
                rt.state.running = True
                rt.sync_stream_on_connect()
                self.assertTrue(rt.stream_paused)
                rt.state.running = False

                # Switch back to 'auto': closed when idle, open when running
                r_auto = client.post("/api/stream/mode", json={"mode": "auto"})
                self.assertEqual(r_auto.status_code, 200)
                self.assertTrue(r_auto.json()["stream_paused"])
                rt.state.running = True
                rt.sync_stream_on_connect()
                self.assertFalse(rt.stream_paused)
                rt.state.running = False
                rt.sync_stream_on_connect()
                self.assertTrue(rt.stream_paused)

                # Remote tap/key blocked while running
                rt.state.running = True
                self.assertEqual(client.post("/api/tap", json={"x": 10, "y": 20}).status_code, 409)
                rt.state.running = False

                with (
                    patch.object(rt.device, "tap", return_value=True) as mock_tap,
                    patch.object(rt.device, "press_key", return_value=True) as mock_key,
                ):
                    r_tap = client.post("/api/tap", json={"x": 120, "y": 340})
                    self.assertEqual(r_tap.status_code, 200)
                    self.assertTrue(r_tap.json()["ok"])
                    mock_tap.assert_called_once()

                    r_key = client.post("/api/key", json={"key": 4})
                    self.assertEqual(r_key.status_code, 200)
                    mock_key.assert_called_once()


if __name__ == "__main__":
    unittest.main()

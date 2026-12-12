import unittest
from unittest.mock import MagicMock, patch

from src.runner.checkin import (
    CaptchaRequiredError,
    _dismiss_popup_if_any,
    contains_captcha,
    parse_signed_days,
    perform_checkin_on_page,
    select_game_tab,
)


class TestCheckinLogic(unittest.TestCase):
    def _mock_dev(self, ocr_side_effect: list[list[dict]]) -> MagicMock:
        dev = MagicMock()
        dev.get_resolution.return_value = (720, 1280)
        dev.capture_screen.return_value = object()
        dev.ocr.side_effect = ocr_side_effect
        return dev

    def test_dismiss_update_invite_popup(self) -> None:
        dev = self._mock_dev(
            [
                [
                    {"box": [210, 560, 260, 35], "text": "米游社内测邀请 V2.121.0"},
                    {"box": [290, 795, 140, 40], "text": "立即更新"},
                    {"box": [310, 860, 100, 30], "text": "下次再说"},
                ]
            ]
        )
        logs: list[str] = []
        with patch("src.runner.checkin.time.sleep"):
            closed = _dismiss_popup_if_any(dev, logs.append)
        self.assertTrue(closed)
        dev.tap.assert_called_once_with(360, 875)

    def test_select_game_tab_dismisses_popup_and_ignores_partial_match(self) -> None:
        dev = self._mock_dev(
            [
                [
                    {"box": [180, 70, 80, 30], "text": "原神"},
                    {"box": [310, 860, 100, 30], "text": "下次再说"},
                ],
                [
                    {"box": [450, 70, 140, 30], "text": "原神·千星奇域"},
                    {"box": [180, 70, 80, 30], "text": "原神"},
                ],
            ]
        )
        logs: list[str] = []
        with patch("src.runner.checkin.time.sleep"):
            ok = select_game_tab(dev, "原神", logs.append)
        self.assertTrue(ok)
        self.assertEqual(dev.tap.call_count, 2)
        self.assertEqual(dev.tap.call_args_list[0].args, (360, 875))
        self.assertEqual(dev.tap.call_args_list[1].args, (220, 85))

    def test_captcha_aborts_safely(self) -> None:
        items = [
            {"box": [200, 300, 200, 30], "text": "请完成安全验证"},
            {"box": [220, 400, 180, 30], "text": "向右滑动滑块"},
        ]
        self.assertIsNotNone(contains_captcha(items))
        dev = self._mock_dev([items])
        with self.assertRaises(CaptchaRequiredError):
            perform_checkin_on_page(dev, "崩坏3", lambda _m: None)
        dev.tap.assert_not_called()

    def test_parse_signed_days_and_unbound(self) -> None:
        self.assertEqual(parse_signed_days([{"text": "12月已累计签到10天"}]), 10)
        dev = self._mock_dev([[{"box": [50, 160, 200, 30], "text": "请在此绑定你的游戏账号"}]])
        # Simulate monotonic clock advancing past the 30s hydration deadline
        with patch("src.runner.checkin.time.monotonic", side_effect=[0.0, 31.0]):
            res = perform_checkin_on_page(dev, "绝区零", lambda _m: None)
        self.assertEqual(res.status, "unbound")

    def test_unbound_hydrates_within_30s_and_signs_in(self) -> None:
        dev = self._mock_dev(
            [
                [{"box": [50, 160, 200, 30], "text": "请在此绑定你的角色"}],
                [
                    {"box": [50, 400, 250, 30], "text": "12月已累计签到12天"},
                    {"box": [200, 780, 80, 30], "text": "第13天"},
                ],
                [
                    {"box": [50, 400, 250, 30], "text": "12月已累计签到13天"},
                    {"box": [260, 600, 120, 30], "text": "签到成功"},
                ],
            ]
        )
        logs: list[str] = []
        with (
            patch("src.runner.checkin.time.sleep"),
            patch("src.runner.checkin.time.monotonic", side_effect=[0.0, 3.0, 6.0]),
        ):
            res = perform_checkin_on_page(dev, "原神", logs.append)
        self.assertEqual(res.status, "signed")
        self.assertIn("13", res.detail)
        dev.tap.assert_called_once()


if __name__ == "__main__":
    unittest.main()

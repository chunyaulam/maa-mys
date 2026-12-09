import argparse
import sys

from src.config import load_config
from src.runner.orchestrator import run_checkin


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="maa-mys 米遊社自動簽到執行器")
    parser.add_argument("--game", help="只執行指定遊戲分區", default=None)
    parser.add_argument("--notify", action="store_true", help="完成後發送 Telegram / Bark 通知")
    args = parser.parse_args(argv)

    cfg = load_config()
    if args.game:
        cfg["checkin"]["games"] = [{"name": args.game, "enabled": True}]

    results = run_checkin(cfg=cfg, send_notify=args.notify)
    has_error = any(r.status in ("failed", "captcha", "not_logged_in") for r in results)
    return 1 if has_error else 0


if __name__ == "__main__":
    sys.exit(main())

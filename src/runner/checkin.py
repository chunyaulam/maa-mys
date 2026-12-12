import re
import time
from dataclasses import dataclass
from typing import Any, Callable

from src.runner.device import DeviceSession

# Keywords indicating human verification / captcha (must abort safely without bypassing)
CAPTCHA_KEYWORDS = (
    "安全验证",
    "滑块",
    "向右滑动",
    "拖动滑块",
    "人机验证",
    "请完成验证",
    "点击验证",
    "行为验证",
    "geetest",
    "请按顺序点击",
)

UNBOUND_KEYWORDS = (
    "请在此绑定你的角色",
    "请在此绑定你的游戏账号",
    "未绑定角色",
    "绑定角色",
)

LOGIN_KEYWORDS = (
    "请先登录",
    "立即登录",
    "登录米游社",
    "手机号登录",
)

POPUP_CLOSE_KEYWORDS = (
    "下次再说",
    "稍后再说",
    "暂不升级",
    "暂不更新",
    "以后再说",
    "忽略此版本",
    "跳过",
    "我知道了",
    "不再提示",
    "取消",
    "关闭",
)

WEBVIEW_POPUP_KEYWORDS = (
    "跳过",
    "我知道了",
    "不再提示",
    "关闭",
)

GAME_ALIASES: dict[str, tuple[str, ...]] = {
    "崩坏3": ("崩坏3", "崩壞3"),
    "原神": ("原神",),
    "崩坏：星穹铁道": ("崩坏：星穹铁道", "星穹铁道", "崩壞：星穹鐵道"),
    "绝区零": ("绝区零", "絕區零"),
}


class CaptchaRequiredError(RuntimeError):
    """Raised when human verification / captcha is detected so automation aborts safely."""


@dataclass
class CheckinResult:
    game: str
    status: str  # "signed", "already_signed", "unbound", "not_logged_in", "captcha", "failed"
    detail: str = ""


def _ocr_text_joined(items: list[dict[str, Any]]) -> str:
    return " ".join(str(it.get("text", "")).strip() for it in items if it.get("text"))


def contains_captcha(items: list[dict[str, Any]]) -> str | None:
    """Return matched captcha keyword if any OCR item indicates human verification."""
    full_text = _ocr_text_joined(items).lower()
    for kw in CAPTCHA_KEYWORDS:
        if kw.lower() in full_text:
            return kw
    return None


def parse_signed_days(items: list[dict[str, Any]]) -> int | None:
    """Extract cumulative signed days N from text like '12月已累计签到3天'."""
    full_text = _ocr_text_joined(items)
    m = re.search(r"已累计签到\s*(\d+)\s*天", full_text)
    if m:
        return int(m.group(1))
    return None


def _find_text_item(
    items: list[dict[str, Any]],
    keywords: tuple[str, ...],
    min_x: int = 0,
    max_x: int = 9999,
    exact: bool = False,
) -> dict[str, Any] | None:
    for it in items:
        txt = str(it.get("text", "")).strip()
        box = it.get("box") or [0, 0, 0, 0]
        if not txt or len(box) < 4:
            continue
        x, _, w, _ = box
        if x < min_x or (x + w) > max_x:
            continue
        for kw in keywords:
            if (txt == kw) if exact else (kw in txt):
                return it
    return None


def _box_center(box: list[int]) -> tuple[int, int]:
    x, y, w, h = box
    return x + w // 2, y + h // 2


def _is_home_screen(items: list[dict[str, Any]]) -> bool:
    txt = _ocr_text_joined(items)
    return ("首页" in txt and "我的" in txt) or ("大别野" in txt and "发现" in txt)


def ensure_home_screen(
    dev: DeviceSession,
    package: str,
    log_fn: Callable[[str], None],
    max_wait: float = 20.0,
) -> bool:
    """Launch Hyperion and dismiss startup splash/popups until the home screen is visible."""
    activity = f"{package}/.splash.SplashActivity" if "/" not in package else package
    log_fn(f"啟動米遊社: {activity}")
    dev.stop_app(package.split("/")[0])
    time.sleep(1.0)
    if not dev.start_app(activity):
        log_fn("啟動米遊社失敗")
        return False

    w, h = dev.get_resolution()
    deadline = time.monotonic() + max_wait
    while time.monotonic() < deadline:
        time.sleep(2.5)
        img = dev.capture_screen()
        if img is None:
            continue
        items = dev.ocr(img)
        if _is_home_screen(items):
            # Dismiss any overlay popup if close/skip keywords or X icon are present
            popup_btn = _find_text_item(items, POPUP_CLOSE_KEYWORDS) or _find_close_icon(
                items, w, h
            )
            if popup_btn:
                cx, cy = _box_center(popup_btn["box"])
                log_fn(f"關閉彈窗按鈕: {popup_btn.get('text')}")
                dev.tap(cx, cy)
                time.sleep(1.0)
            # Re-check once after a brief pause in case async update/announcement popups appear
            time.sleep(1.2)
            _dismiss_popup_if_any(dev, log_fn)
            return True

        joined = _ocr_text_joined(items)
        if "首页频道设置" in joined:
            log_fn("誤入「首页频道设置」，按返回鍵回到首頁")
            dev.press_back()
            time.sleep(1.0)
            continue

        skip_btn = _find_text_item(items, POPUP_CLOSE_KEYWORDS) or _find_close_icon(
            items, w, h
        )
        if skip_btn:
            cx, cy = _box_center(skip_btn["box"])
            log_fn(f"跳過啟動頁/彈窗: {skip_btn.get('text')}")
            dev.tap(cx, cy)
            time.sleep(1.0)

    log_fn("等待米遊社首頁超時")
    return False


def _scale_roi(dev: DeviceSession, rx: float, ry: float, rw: float, rh: float) -> list[int]:
    w, h = dev.get_resolution()
    return [int(rx * w), int(ry * h), int(rw * w), int(rh * h)]


def select_game_tab(
    dev: DeviceSession,
    game_name: str,
    log_fn: Callable[[str], None],
) -> bool:
    """Find and tap the target game tab on the top navigation bar."""
    aliases = GAME_ALIASES.get(game_name, (game_name,))
    w, h = dev.get_resolution()
    top_y_min = int(0.03 * h)
    top_y_max = int(0.095 * h)
    bar_y = int(0.064 * h)

    def _find_tab() -> dict[str, Any] | None:
        for _ in range(2):
            img = dev.capture_screen()
            if img is None:
                return None
            all_items = dev.ocr(img)
            popup_btn = _find_text_item(all_items, POPUP_CLOSE_KEYWORDS) or _find_close_icon(
                all_items, w, h
            )
            if popup_btn:
                cx, cy = _box_center(popup_btn["box"])
                log_fn(f"關閉前景彈窗按鈕: {popup_btn.get('text')} ({cx}, {cy})")
                dev.tap(cx, cy)
                time.sleep(1.2)
                continue
            top_items = [
                it
                for it in all_items
                if len(it.get("box") or []) >= 4 and top_y_min <= it["box"][1] <= top_y_max
            ]
            return _find_text_item(
                top_items,
                aliases,
                min_x=int(0.015 * w),
                max_x=int(0.84 * w),
                exact=True,
            )
        return None

    tab = _find_tab()
    if tab is None:
        # Reset top bar to left-most position, then swipe left in small steps
        for _ in range(2):
            dev.swipe(int(0.20 * w), bar_y, int(0.80 * w), bar_y, 350)
            time.sleep(0.8)
        tab = _find_tab()
        for _ in range(4):
            if tab is not None:
                break
            dev.swipe(int(0.68 * w), bar_y, int(0.28 * w), bar_y, 400)
            time.sleep(1.0)
            tab = _find_tab()

    if tab is None:
        log_fn(f"頂部導航欄搵唔到分區: {game_name}")
        return False

    cx, cy = _box_center(tab["box"])
    log_fn(f"切換分區 [{game_name}] -> ({cx}, {cy})")
    dev.tap(cx, cy)
    time.sleep(2.5)
    return True


def _find_close_icon(
    items: list[dict[str, Any]], w: int, h: int
) -> dict[str, Any] | None:
    """Find a standalone 'X' / '×' close icon inside a centered modal overlay."""
    for it in items:
        txt = str(it.get("text", "")).strip()
        box = it.get("box") or [0, 0, 0, 0]
        if len(box) < 4 or txt not in ("×", "✕", "✖", "╳", "X", "x"):
            continue
        x, y, bw, bh = box
        cx = x + bw // 2
        cy = y + bh // 2
        if int(0.15 * w) <= cx <= int(0.88 * w) and int(0.15 * h) <= cy <= int(0.90 * h):
            return it
    return None


def _dismiss_popup_if_any(dev: DeviceSession, log_fn: Callable[[str], None]) -> bool:
    """Check full screen for known popup/announcement close buttons or X icons and dismiss them."""
    img = dev.capture_screen()
    if img is None:
        return False
    w, h = dev.get_resolution()
    items = dev.ocr(img)
    btn = _find_text_item(items, POPUP_CLOSE_KEYWORDS) or _find_close_icon(items, w, h)
    if btn:
        cx, cy = _box_center(btn["box"])
        log_fn(f"關閉公告/彈窗按鈕: {btn.get('text')} ({cx}, {cy})")
        dev.tap(cx, cy)
        time.sleep(1.2)
        return True
    return False


def open_checkin_page(dev: DeviceSession, log_fn: Callable[[str], None]) -> bool:
    """Locate and tap '签到福利' on the current game tab, then wait up to 30s (3 retries)."""
    w, h = dev.get_resolution()
    tools_roi = _scale_roi(dev, 0.0, 0.10, 1.0, 0.14)
    entry = None
    for poll_idx in range(6):
        img = dev.capture_screen()
        if img is not None:
            # Always dismiss any foreground popup (e.g. update invite '下次再说') before tapping
            full_items = dev.ocr(img)
            popup_btn = _find_text_item(full_items, POPUP_CLOSE_KEYWORDS) or _find_close_icon(
                full_items, w, h
            )
            if popup_btn:
                cx, cy = _box_center(popup_btn["box"])
                log_fn(f"關閉前景彈窗按鈕: {popup_btn.get('text')} ({cx}, {cy})")
                dev.tap(cx, cy)
                time.sleep(1.2)
                continue

            items = dev.ocr(img, roi=tools_roi)
            entry = _find_text_item(items, ("签到福利", "签到"))
            if entry is not None:
                break

            joined_full = _ocr_text_joined(full_items)
            if "加载中" in joined_full or "精彩即将呈现" in joined_full:
                log_fn("分區頁面載入中，等待「签到福利」顯示...")
            elif poll_idx >= 2 and not _is_home_screen(full_items):
                log_fn("「签到福利」被遮擋，嘗試按返回鍵關閉公告彈窗")
                dev.press_back()
                time.sleep(1.2)
        time.sleep(2.0)

    if entry is None:
        log_fn("當前分區搵唔到「签到福利」入口")
        return False

    bx, by, bw, _ = entry["box"]
    icon_x = bx + bw // 2
    icon_y = max(10, by - int(0.028 * h))

    for attempt in range(3):
        log_fn(
            f"點擊「签到福利」({icon_x}, {icon_y})"
            + (f" [第 {attempt + 1}/3 次]" if attempt else "")
        )
        dev.tap(icon_x, icon_y)

        # Poll up to 30 seconds wall-clock until WebView finishes rendering
        deadline = time.monotonic() + 30.0
        still_home_polls = 0
        while time.monotonic() < deadline:
            time.sleep(2.5)
            web_img = dev.capture_screen()
            if web_img is None:
                continue
            web_items = dev.ocr(web_img)
            if contains_captcha(web_items):
                return True
            # Dismiss any in-page announcement popup inside the check-in WebView
            popup_btn = _find_text_item(web_items, WEBVIEW_POPUP_KEYWORDS) or _find_close_icon(
                web_items, w, h
            )
            if popup_btn:
                cx, cy = _box_center(popup_btn["box"])
                log_fn(f"關閉簽到頁彈窗: {popup_btn.get('text')}")
                dev.tap(cx, cy)
                time.sleep(1.0)
                continue
            # If we are still on the Home screen, a popup/dialog blocked the tap
            if _is_home_screen(web_items):
                if _dismiss_popup_if_any(dev, log_fn):
                    break
                still_home_polls += 1
                if still_home_polls >= 2:
                    log_fn("點擊「签到福利」後仍停留於首頁，嘗試關閉遮擋並重試")
                    dev.press_back()
                    time.sleep(1.0)
                    break
                continue
            joined = _ocr_text_joined(web_items)
            if any(
                k in joined
                for k in ("每日签到", "已累计签到", "第1天", "绑定", "请先登录", "已领取")
            ):
                # Allow WebView JS API calls to finish hydrating role & signed-day counts
                time.sleep(2.0)
                return True
        else:
            # Back out of stuck/white WebView before retry or returning to home
            log_fn(f"「签到福利」30 秒內未載入完成，返回重試 ({attempt + 1}/3)")
            dev.press_back()
            time.sleep(1.5)
            continue
        # Broke out early because a Home popup blocked the tap; retry without pressing back again
        continue

    log_fn("「签到福利」頁面載入超時（已試 3 次），跳過並標記為 failed")
    return False


def perform_checkin_on_page(
    dev: DeviceSession,
    game_name: str,
    log_fn: Callable[[str], None],
) -> CheckinResult:
    """Inspect the loaded check-in WebView, detect captcha/unbound states, and tap today's reward."""
    start_ts = time.monotonic()
    hydrate_deadline = start_ts + 30.0
    zero_days_deadline = start_ts + 12.0
    waited_log_printed = False
    items: list[dict[str, Any]] = []
    days: int | None = None
    joined = ""

    while True:
        img = dev.capture_screen()
        if img is None:
            return CheckinResult(game_name, "failed", "無法擷取簽到頁面畫面")

        items = dev.ocr(img)
        captcha_kw = contains_captcha(items)
        if captcha_kw:
            raise CaptchaRequiredError(f"偵測到人機驗證 ({captcha_kw})，已安全中止")

        joined = _ocr_text_joined(items)
        login_kw = next((kw for kw in LOGIN_KEYWORDS if kw in joined), None)
        unbound_kw = next((kw for kw in UNBOUND_KEYWORDS if kw in joined), None)
        days = parse_signed_days(items)
        now = time.monotonic()

        # Wait up to 30s if page still shows unbound/not-logged-in/unrecognized days,
        # and up to 12s if days==0 with no '已领取' (API status may still be hydrating).
        needs_full_wait = (
            login_kw is not None or unbound_kw is not None or days is None
        ) and now < hydrate_deadline
        needs_zero_wait = (
            days == 0 and "已领取" not in joined and now < zero_days_deadline
        )
        if needs_full_wait or needs_zero_wait:
            if not waited_log_printed:
                log_fn(f"[{game_name}] 簽到狀態／帳號綁定仍在載入，等待頁面更新...")
                waited_log_printed = True
            time.sleep(3.0)
            continue

        if login_kw is not None:
            return CheckinResult(game_name, "not_logged_in", f"未登入 ({login_kw})")
        if unbound_kw is not None:
            return CheckinResult(game_name, "unbound", f"未綁定遊戲角色 ({unbound_kw})")
        if days is None:
            return CheckinResult(game_name, "failed", "無法識別累計簽到天數")
        break

    next_day_label = f"第{days + 1}天"
    day_item = _find_text_item(items, (next_day_label,))
    if day_item is None:
        # Scroll down slightly in case later days of the month are below fold
        w, h = dev.get_resolution()
        dev.swipe(w // 2, int(0.65 * h), w // 2, int(0.35 * h), 400)
        time.sleep(1.2)
        img = dev.capture_screen()
        if img is not None:
            items = dev.ocr(img)
            captcha_kw = contains_captcha(items)
            if captcha_kw:
                raise CaptchaRequiredError(f"偵測到人機驗證 ({captcha_kw})，已安全中止")
            day_item = _find_text_item(items, (next_day_label,))

    if day_item is None:
        return CheckinResult(game_name, "failed", f"搵不到 {next_day_label} 格子")

    bx, by, bw, _ = day_item["box"]
    _, h = dev.get_resolution()
    tap_x = bx + bw // 2
    tap_y = max(10, by - int(0.035 * h))
    log_fn(f"[{game_name}] 累計已簽 {days} 天，點擊 {next_day_label} ({tap_x}, {tap_y})")
    dev.tap(tap_x, tap_y)
    time.sleep(2.5)

    after_img = dev.capture_screen()
    if after_img is None:
        return CheckinResult(game_name, "failed", "簽到後無法擷取畫面")

    after_items = dev.ocr(after_img)
    captcha_kw = contains_captcha(after_items)
    if captcha_kw:
        raise CaptchaRequiredError(f"點擊簽到後觸發人機驗證 ({captcha_kw})，已安全中止")

    after_text = _ocr_text_joined(after_items)
    new_days = parse_signed_days(after_items)

    if "签到成功" in after_text or "获得" in after_text or (new_days is not None and new_days > days):
        # Close reward dialog if present
        ok_btn = _find_text_item(after_items, ("确定", "我知道了", "开心收下"))
        if ok_btn:
            cx, cy = _box_center(ok_btn["box"])
            dev.tap(cx, cy)
            time.sleep(0.8)
        final_days = new_days if new_days is not None else days + 1
        return CheckinResult(game_name, "signed", f"簽到成功 (本月累計 {final_days} 天)")

    if "已经签到" in after_text or "已签到" in after_text or "明日再来" in after_text:
        return CheckinResult(game_name, "already_signed", f"今日已簽到 (累計 {days} 天)")

    # If day count didn't change and no error popup, likely already signed today
    if new_days == days:
        return CheckinResult(game_name, "already_signed", f"今日已簽到或無需重複簽到 (累計 {days} 天)")

    return CheckinResult(game_name, "failed", "簽到結果未明")


def checkin_single_game(
    dev: DeviceSession,
    game_name: str,
    log_fn: Callable[[str], None],
) -> CheckinResult:
    """Execute full check-in flow for one game partition and return to home screen."""
    if not select_game_tab(dev, game_name, log_fn):
        return CheckinResult(game_name, "failed", "無法切換到遊戲分區")

    if not open_checkin_page(dev, log_fn):
        return CheckinResult(game_name, "failed", "無法打開签到福利頁面")

    try:
        result = perform_checkin_on_page(dev, game_name, log_fn)
    finally:
        # Return to home screen unless captcha stopped us and user might want to inspect/solve
        pass

    dev.press_back()
    time.sleep(1.8)
    return result

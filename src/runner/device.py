import io
import threading
from pathlib import Path
from typing import Any, Callable

from PIL import Image
from maa.controller import AdbController
from maa.define import MaaAdbInputMethodEnum, MaaAdbScreencapMethodEnum
from maa.pipeline import JOCR
from maa.resource import Resource
from maa.tasker import Tasker

from src.config import RESOURCE_PATH
from src.runner.state import LATEST_SCREENSHOT_PATH


class DeviceSession:
    """Thread-safe wrapper around MaaFramework AdbController, Resource, and Tasker."""

    def __init__(self, log_fn: Callable[[str], None] = print) -> None:
        self._log = log_fn
        self._ctrl_lock = threading.RLock()
        self._latest_jpeg: bytes | None = None
        self._resolution: tuple[int, int] = (720, 1280)
        self._controller: AdbController | None = None
        self._resource: Resource | None = None
        self._tasker: Tasker | None = None

    @property
    def tasker(self) -> Tasker | None:
        return self._tasker

    def reset(self) -> None:
        """Drop cached MaaFramework handles so the next operation reconnects with fresh config."""
        with self._ctrl_lock:
            self._controller = None
            self._resource = None
            self._tasker = None

    def connect(self, cfg: dict[str, Any]) -> None:
        """Initialize ADB controller, resource bundle, and Tasker if not already connected."""
        with self._ctrl_lock:
            if self._tasker is not None:
                return
            dev = cfg["device"]
            Tasker.set_stdout_level(0)
            self._log(f"正在連接設備 {dev['address']}...")
            ctrl = AdbController(
                adb_path=dev["adb_path"],
                address=dev["address"],
                screencap_methods=MaaAdbScreencapMethodEnum.EncodeToFileAndPull,
                input_methods=MaaAdbInputMethodEnum.AdbShell,
            )
            job = ctrl.post_connection()
            job.wait()
            if not job.succeeded:
                raise RuntimeError(f"無法連接 ADB 設備 {dev['address']}")

            res = Resource()
            res_job = res.post_bundle(RESOURCE_PATH)
            res_job.wait()
            if not res_job.succeeded:
                raise RuntimeError(f"無法載入 MaaFramework 資源包: {RESOURCE_PATH}")

            tasker = Tasker()
            tasker.bind(res, ctrl)
            if not tasker.inited:
                raise RuntimeError("無法初始化 MaaFramework Tasker")

            self._controller = ctrl
            self._resource = res
            self._tasker = tasker
            self._log("MaaFramework Tasker 初始化完成")

    def _update_cached_jpeg(self, img_array: Any, save_path: Path | None = None) -> bytes:
        img = Image.fromarray(img_array[:, :, ::-1])
        self._resolution = img.size
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=75)
        jpeg = buf.getvalue()
        self._latest_jpeg = jpeg
        if save_path is not None:
            save_path.parent.mkdir(parents=True, exist_ok=True)
            img.save(save_path)
        return jpeg

    def get_latest_jpeg(self) -> bytes | None:
        """Return the last cached screenshot JPEG bytes, falling back to disk."""
        if self._latest_jpeg is not None:
            return self._latest_jpeg
        if LATEST_SCREENSHOT_PATH.exists():
            return LATEST_SCREENSHOT_PATH.read_bytes()
        return None

    def get_resolution(self) -> tuple[int, int]:
        return self._resolution

    def grab_jpeg(self, cfg: dict[str, Any]) -> bytes | None:
        """Capture a fresh JPEG frame via ADB (thread-safe)."""
        with self._ctrl_lock:
            self.connect(cfg)
            assert self._controller is not None
            cap = self._controller.post_screencap()
            cap.wait()
            if not cap.succeeded:
                return self.get_latest_jpeg()
            return self._update_cached_jpeg(self._controller.cached_image)

    def capture_screen(self, save_path: Path | None = LATEST_SCREENSHOT_PATH) -> Any | None:
        """Capture a frame via the active controller, update JPEG cache, and return raw BGR image."""
        with self._ctrl_lock:
            if self._controller is None:
                return None
            cap = self._controller.post_screencap()
            cap.wait()
            if not cap.succeeded:
                return None
            img_array = self._controller.cached_image
            self._update_cached_jpeg(img_array, save_path=save_path)
            return img_array

    def ocr(self, img_array: Any, roi: list[int] | None = None) -> list[dict[str, Any]]:
        """Run MaaFramework OCR on the image (or ROI [x, y, w, h]) and return recognition items."""
        if self._tasker is None or img_array is None:
            return []
        try:
            jocr = JOCR(roi=roi) if roi is not None else JOCR()
            job = self._tasker.post_recognition("OCR", jocr, img_array)
            job.wait()
            detail = job.get()
            if detail and detail.nodes:
                reco = detail.nodes[0].recognition
                if reco and reco.raw_detail:
                    return reco.raw_detail.get("all", []) or []
        except Exception as exc:
            self._log(f"OCR 執行異常: {exc}")
        return []

    def tap(self, x: int, y: int, cfg: dict[str, Any] | None = None) -> bool:
        """Tap at (x, y) on the device."""
        with self._ctrl_lock:
            if self._controller is None and cfg is not None:
                self.connect(cfg)
            if self._controller is None:
                return False
            job = self._controller.post_click(int(x), int(y))
            job.wait()
            return job.succeeded

    def swipe(
        self, x1: int, y1: int, x2: int, y2: int, duration: int = 400, cfg: dict[str, Any] | None = None
    ) -> bool:
        """Swipe from (x1, y1) to (x2, y2)."""
        with self._ctrl_lock:
            if self._controller is None and cfg is not None:
                self.connect(cfg)
            if self._controller is None:
                return False
            job = self._controller.post_swipe(int(x1), int(y1), int(x2), int(y2), int(duration))
            job.wait()
            return job.succeeded

    def press_key(self, key: int, cfg: dict[str, Any] | None = None) -> bool:
        """Press an Android keycode (e.g. 4=Back, 3=Home, 187=Recents)."""
        with self._ctrl_lock:
            if self._controller is None and cfg is not None:
                self.connect(cfg)
            if self._controller is None:
                return False
            job = self._controller.post_click_key(int(key))
            job.wait()
            return job.succeeded

    def press_back(self) -> bool:
        """Press Android BACK key (keycode 4)."""
        return self.press_key(4)

    def start_app(self, package: str) -> bool:
        """Start an Android app by package name."""
        with self._ctrl_lock:
            if self._controller is None:
                return False
            job = self._controller.post_start_app(package)
            job.wait()
            return job.succeeded

    def stop_app(self, package: str) -> bool:
        """Force-stop an Android app by package name."""
        with self._ctrl_lock:
            if self._controller is None:
                return False
            job = self._controller.post_stop_app(package)
            job.wait()
            return job.succeeded

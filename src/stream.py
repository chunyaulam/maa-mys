import io
import secrets
import socket
import struct
import subprocess
import threading

import av

from src.config import PROJECT_ROOT

SCRCPY_SERVER_PATH = PROJECT_ROOT / "assets" / "scrcpy-server"
SCRCPY_REMOTE_PATH = "/data/local/tmp/scrcpy-server.jar"
SCRCPY_VERSION = "4.0"


def _recv_exact(sock: socket.socket, n: int) -> bytes:
    buf = bytearray()
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise ConnectionError("scrcpy socket closed")
        buf.extend(chunk)
    return bytes(buf)


class ScrcpyStreamer:
    """Streams Android screen via scrcpy-server (H.264) -> PyAV -> JPEG."""

    def __init__(self, adb_path: str, address: str, max_size: int = 1280, max_fps: int = 20) -> None:
        self.adb_path = adb_path
        self.address = address
        self.max_size = max_size
        self.max_fps = max_fps

        self._lock = threading.Lock()
        self._cond = threading.Condition()
        self._running = False
        self._scid: str | None = None
        self._server_proc: subprocess.Popen[bytes] | None = None
        self._sock: socket.socket | None = None
        self._latest_jpeg: bytes | None = None
        self._frame_seq = 0
        self._video_size: tuple[int, int] | None = None

    @property
    def is_running(self) -> bool:
        return self._running

    @property
    def video_size(self) -> tuple[int, int] | None:
        return self._video_size

    @staticmethod
    def is_available() -> bool:
        return SCRCPY_SERVER_PATH.exists()

    def update_target(self, adb_path: str, address: str) -> None:
        if adb_path != self.adb_path or address != self.address:
            self.stop()
            self.adb_path = adb_path
            self.address = address

    def _ensure_server_pushed(self) -> None:
        local_size = str(SCRCPY_SERVER_PATH.stat().st_size)
        res = subprocess.run(
            [
                self.adb_path,
                "-s",
                self.address,
                "shell",
                f"stat -c %s {SCRCPY_REMOTE_PATH} 2>/dev/null || echo 0",
            ],
            capture_output=True,
            text=True,
            timeout=5,
        )
        if res.stdout.strip() == local_size:
            return
        subprocess.run(
            [self.adb_path, "-s", self.address, "push", str(SCRCPY_SERVER_PATH), SCRCPY_REMOTE_PATH],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=15,
        )

    def start(self) -> None:
        with self._lock:
            if self._running:
                return
            if not self.is_available():
                raise RuntimeError("assets/scrcpy-server not found")

            self._running = True
            listen_sock: socket.socket | None = None
            try:
                subprocess.run(
                    [self.adb_path, "connect", self.address],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=5,
                )
                subprocess.run(
                    [self.adb_path, "-s", self.address, "shell", "pkill -f scrcpy.Server || true"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=5,
                )
                self._ensure_server_pushed()

                self._scid = f"{secrets.randbelow(0x7FFFFFFF):08x}"
                listen_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                listen_sock.bind(("127.0.0.1", 0))
                listen_sock.listen(1)
                listen_sock.settimeout(8.0)
                port = listen_sock.getsockname()[1]

                subprocess.run(
                    [
                        self.adb_path,
                        "-s",
                        self.address,
                        "reverse",
                        f"localabstract:scrcpy_{self._scid}",
                        f"tcp:{port}",
                    ],
                    check=True,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=5,
                )

                cmd = (
                    f"CLASSPATH={SCRCPY_REMOTE_PATH} "
                    f"app_process / com.genymobile.scrcpy.Server {SCRCPY_VERSION} "
                    f"scid={self._scid} cleanup=false audio=false control=false "
                    f"max_size={self.max_size} max_fps={self.max_fps} video_bit_rate=2000000 "
                    "send_dummy_byte=false send_device_meta=false send_frame_meta=false"
                )
                self._server_proc = subprocess.Popen(
                    [self.adb_path, "-s", self.address, "shell", cmd],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )

                sock, _ = listen_sock.accept()
                sock.settimeout(5.0)
                self._sock = sock
                listen_sock.close()
                listen_sock = None

                # Read 12-byte codec metadata (4B codec + 4B width + 4B height)
                meta = _recv_exact(sock, 12)
                _codec, w, h = struct.unpack(">4sII", meta)
                if w > 0 and h > 0:
                    self._video_size = (w, h)

                threading.Thread(target=self._decode_loop, daemon=True).start()
            except Exception:
                if listen_sock is not None:
                    try:
                        listen_sock.close()
                    except Exception:
                        pass
                self._running = False
                self._cleanup_locked()
                raise

    def _decode_loop(self) -> None:
        sock = self._sock
        if not sock:
            return
        codec = av.CodecContext.create("h264", "r")
        try:
            while self._running:
                try:
                    data = sock.recv(65536)
                except socket.timeout:
                    continue
                if not data:
                    break
                for packet in codec.parse(data):
                    for frame in codec.decode(packet):
                        buf = io.BytesIO()
                        frame.to_image().save(buf, format="JPEG", quality=70)
                        jpeg = buf.getvalue()
                        with self._cond:
                            self._latest_jpeg = jpeg
                            self._frame_seq += 1
                            self._cond.notify_all()
        except Exception:
            pass
        finally:
            self.stop()

    def get_frame(self, last_seq: int, timeout: float = 1.0) -> tuple[bytes | None, int]:
        with self._cond:
            if self._frame_seq == last_seq and self._running:
                self._cond.wait(timeout=timeout)
            return self._latest_jpeg, self._frame_seq

    def stop(self) -> None:
        with self._lock:
            self._running = False
            self._cleanup_locked()
            with self._cond:
                self._cond.notify_all()

    def _cleanup_locked(self) -> None:
        if self._sock:
            try:
                self._sock.close()
            except Exception:
                pass
            self._sock = None
        if self._server_proc:
            try:
                self._server_proc.terminate()
                self._server_proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                try:
                    self._server_proc.kill()
                    self._server_proc.wait(timeout=1)
                except Exception:
                    pass
            except Exception:
                pass
            self._server_proc = None
        if self._scid is not None:
            try:
                subprocess.run(
                    [
                        self.adb_path,
                        "-s",
                        self.address,
                        "reverse",
                        "--remove",
                        f"localabstract:scrcpy_{self._scid}",
                    ],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=3,
                )
            except Exception:
                pass
            self._scid = None

export function toDeviceCoords(videoEl, evt, resolution) {
  const rect = videoEl.getBoundingClientRect();
  if (rect.width <= 0 || rect.height <= 0) return null;
  const devW = resolution?.width || videoEl.naturalWidth || 720;
  const devH = resolution?.height || videoEl.naturalHeight || 1280;
  const scale = Math.min(rect.width / devW, rect.height / devH);
  if (scale <= 0) return null;
  const offsetX = (rect.width - devW * scale) / 2;
  const offsetY = (rect.height - devH * scale) / 2;
  const x = Math.round((evt.clientX - rect.left - offsetX) / scale);
  const y = Math.round((evt.clientY - rect.top - offsetY) / scale);
  return {
    x: Math.max(0, Math.min(devW - 1, x)),
    y: Math.max(0, Math.min(devH - 1, y)),
  };
}

export function bindVideoRemoteControl(videoEl, canControl, getResolution, postJson) {
  let dragStart = null;
  videoEl.addEventListener("dragstart", (e) => e.preventDefault());
  videoEl.addEventListener("pointerdown", (e) => {
    if (!canControl()) return;
    e.preventDefault();
    if (videoEl.setPointerCapture) {
      try {
        videoEl.setPointerCapture(e.pointerId);
      } catch {}
    }
    dragStart = toDeviceCoords(videoEl, e, getResolution());
  });
  videoEl.addEventListener("pointercancel", () => {
    dragStart = null;
  });
  videoEl.addEventListener("pointerup", async (e) => {
    if (!dragStart || !canControl()) return;
    const end = toDeviceCoords(videoEl, e, getResolution());
    const start = dragStart;
    dragStart = null;
    if (!end) return;
    const dist = Math.hypot(end.x - start.x, end.y - start.y);
    if (dist < 12) {
      await postJson("/api/tap", end);
    } else {
      await postJson("/api/swipe", {
        x1: start.x,
        y1: start.y,
        x2: end.x,
        y2: end.y,
        duration: 300,
      });
    }
  });
}

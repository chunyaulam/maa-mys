const TOKEN_KEY = "maa_mys_token";

export function getAuthToken() {
  return localStorage.getItem(TOKEN_KEY) || "";
}

export function setAuthToken(token) {
  const cleaned = String(token || "").trim();
  if (cleaned) {
    localStorage.setItem(TOKEN_KEY, cleaned);
  } else {
    localStorage.removeItem(TOKEN_KEY);
  }
}

export function authQuery(prefix = "&") {
  const tok = getAuthToken();
  return tok ? `${prefix}token=${encodeURIComponent(tok)}` : "";
}

export async function apiFetch(url, options = {}, onError = null) {
  const headers = new Headers(options.headers || {});
  const tok = getAuthToken();
  if (tok) headers.set("Authorization", `Bearer ${tok}`);
  let res = await fetch(url, { ...options, headers });
  if (res.status === 401) {
    const entered = window.prompt("API Token required:");
    if (entered !== null && entered.trim()) {
      setAuthToken(entered.trim());
      headers.set("Authorization", `Bearer ${entered.trim()}`);
      res = await fetch(url, { ...options, headers });
    }
  }
  if (!res.ok && onError) {
    let detail = `HTTP ${res.status}`;
    try {
      const err = await res.json();
      if (err && err.detail) detail = `${detail}: ${err.detail}`;
    } catch {}
    onError(`[Web Error] ${url} -> ${detail}`);
  }
  return res;
}

export function parseTimestampSec(val) {
  if (!val) return 0;
  if (typeof val === "number" || /^\d+$/.test(String(val).trim())) {
    return Number(val);
  }
  const ms = Date.parse(String(val).trim().replace(" ", "T"));
  return Number.isFinite(ms) ? Math.floor(ms / 1000) : 0;
}

export function formatRelTime(tsSec, tr) {
  if (!tsSec) return tr.statEmpty;
  const diff = Math.max(0, Math.floor(Date.now() / 1000) - Number(tsSec));
  if (diff < 60) return tr.timeJustNow;
  if (diff < 3600) return `${Math.floor(diff / 60)}${tr.timeMinAgo}`;
  if (diff < 86400) return `${Math.floor(diff / 3600)}${tr.timeHourAgo}`;
  return `${Math.floor(diff / 86400)}${tr.timeDayAgo}`;
}

export function cronToTime(cron) {
  const parts = String(cron || "").trim().split(/\s+/);
  if (parts.length >= 2 && /^\d+$/.test(parts[0]) && /^\d+$/.test(parts[1])) {
    const m = String(Math.min(59, Math.max(0, Number(parts[0])))).padStart(2, "0");
    const h = String(Math.min(23, Math.max(0, Number(parts[1])))).padStart(2, "0");
    return `${h}:${m}`;
  }
  return "00:05";
}

export function timeToCron(timeStr) {
  const [hRaw, mRaw] = String(timeStr || "00:05").split(":");
  const h = Number(hRaw);
  const m = Number(mRaw);
  if (Number.isInteger(h) && Number.isInteger(m)) {
    return `${m} ${h} * * *`;
  }
  return "05 00 * * *";
}

import {
  apiFetch,
  authQuery,
  formatRelTime,
  parseTimestampSec,
} from "./api.js";
import { I18N } from "./i18n.js";
import {
  createSettingsMethods,
  defaultSettingsForm,
  formFromConfig,
} from "./settings.js";

function dashboardApp() {
  return {
    currentLang: "zh-TW",
    appConfig: null,
    running: false,
    currentGame: null,
    captchaRequired: false,
    lastError: null,
    nextRun: null,
    statuses: {},
    lastCompleted: {},
    gameStats: {},
    selectedGames: {},
    logs: [],
    screenUrl: "",
    screenMissing: false,
    form: defaultSettingsForm(),
    notifyTestStatus: "",

    get tr() {
      return I18N[this.currentLang] || I18N["zh-TW"];
    },

    get gameList() {
      const configured = this.appConfig?.checkin?.games || [];
      return configured.map((g) => {
        const name = g.name;
        const st = this.statuses[name] || this.gameStats?.games?.[name]?.status || "idle";
        const detail = this.gameStats?.games?.[name]?.detail || "";
        const tsRaw =
          this.lastCompleted[name] || this.gameStats?.games?.[name]?.updated_at || "";
        const tsSec = parseTimestampSec(tsRaw);
        return {
          name,
          status: st,
          statusLabel: (this.tr.statusMap && this.tr.statusMap[st]) || st,
          detail,
          tsRaw,
          tsAgo: tsSec ? formatRelTime(tsSec, this.tr) : "",
        };
      });
    },

    get okCount() {
      return this.gameList.filter(
        (g) => g.status === "signed" || g.status === "already_signed"
      ).length;
    },

    get warnCount() {
      return this.gameList.filter((g) =>
        ["failed", "captcha", "not_logged_in"].includes(g.status)
      ).length;
    },

    get lastUpdatedAgo() {
      const tsSec = parseTimestampSec(this.gameStats?.last_updated);
      return tsSec ? formatRelTime(tsSec, this.tr) : this.tr.statEmpty;
    },

    get nextRunText() {
      if (!this.appConfig?.schedule?.enabled) return this.tr.schedOff;
      if (!this.nextRun) return "--";
      try {
        return new Date(this.nextRun).toLocaleString();
      } catch {
        return this.nextRun;
      }
    },

    appendLog(line) {
      this.logs.push(line);
      if (this.logs.length > 300) this.logs.splice(0, this.logs.length - 300);
      this.$nextTick(() => {
        const box = this.$refs.logBox;
        if (box) box.scrollTop = box.scrollHeight;
      });
    },

    clearLogs() {
      this.logs = [];
    },

    async postJson(url, body = undefined) {
      const opts = { method: "POST" };
      if (body !== undefined) {
        opts.headers = { "Content-Type": "application/json" };
        opts.body = JSON.stringify(body);
      }
      return apiFetch(url, opts, (msg) => this.appendLog(msg));
    },

    applyStatus(data) {
      const wasRunning = this.running;
      this.running = Boolean(data.running);
      this.currentGame = data.current_game || null;
      this.captchaRequired = Boolean(data.captcha_required);
      this.lastError = data.last_error || null;
      this.nextRun = data.next_run || null;
      this.statuses = data.statuses || {};
      if (data.last_completed) this.lastCompleted = data.last_completed;
      if (data.stats) this.gameStats = data.stats;
      if (wasRunning && !this.running) {
        this.refreshScreen();
      }
      document.title = this.tr.title;
    },

    refreshScreen() {
      this.screenMissing = false;
      this.screenUrl = `/api/screen/latest?t=${Date.now()}${authQuery("&")}`;
    },

    async changeLanguage(lang) {
      this.currentLang = lang;
      document.title = this.tr.title;
      if (this.appConfig) {
        this.appConfig.web = this.appConfig.web || {};
        this.appConfig.web.language = lang;
      }
      const res = await this.postJson("/api/language", { language: lang });
      if (res.ok) this.appendLog(this.tr.langSaved);
    },

    async startRun(games = null) {
      const targetGames =
        games ||
        (this.appConfig?.checkin?.games || [])
          .filter((g) => this.selectedGames[g.name])
          .map((g) => g.name);
      await this.postJson("/api/run", { games: targetGames });
    },

    async stopRun() {
      await this.postJson("/api/stop");
    },

    ...createSettingsMethods(),

    async init() {
      const res = await apiFetch("/api/status", {}, (msg) => this.appendLog(msg));
      if (!res.ok) return;
      const data = await res.json();
      this.appConfig = data.config;
      const lang = this.appConfig?.web?.language;
      if (lang && I18N[lang]) this.currentLang = lang;

      (this.appConfig?.checkin?.games || []).forEach((g) => {
        this.selectedGames[g.name] = Boolean(g.enabled);
      });

      this.form = formFromConfig(this.appConfig);
      (data.logs || []).forEach((line) => this.appendLog(line));
      this.applyStatus(data);
      this.refreshScreen();

      const sse = new EventSource(`/api/stream${authQuery("?")}`);
      sse.addEventListener("status", (e) => this.applyStatus(JSON.parse(e.data)));
      sse.addEventListener("log", (e) => this.appendLog(JSON.parse(e.data).line));
    },
  };
}

window.dashboardApp = dashboardApp;

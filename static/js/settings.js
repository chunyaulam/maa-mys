import { cronToTime, setAuthToken, timeToCron } from "./api.js?v=4";

export function defaultSettingsForm() {
  return {
    address: "",
    packageName: "com.mihoyo.hyperion",
    schedEnabled: true,
    schedTime: "00:05",
    timezone: "Asia/Hong_Kong",
    authToken: "",
    tgEnabled: false,
    tgToken: "",
    tgChatId: "",
    barkEnabled: false,
    barkUrl: "https://api.day.app",
    barkKey: "",
  };
}

export function formFromConfig(cfg) {
  const tg = cfg?.notify?.telegram || {};
  const bark = cfg?.notify?.bark || {};
  return {
    address: cfg?.device?.address || "",
    packageName: cfg?.device?.package || "com.mihoyo.hyperion",
    schedEnabled: Boolean(cfg?.schedule?.enabled),
    schedTime: cronToTime(cfg?.schedule?.cron),
    timezone: cfg?.schedule?.timezone || "Asia/Hong_Kong",
    authToken: cfg?.web?.auth_token || "",
    tgEnabled: Boolean(tg.enabled),
    tgToken: tg.bot_token || "",
    tgChatId: tg.chat_id || "",
    barkEnabled: Boolean(bark.enabled),
    barkUrl: bark.server || "https://api.day.app",
    barkKey: bark.device_key || "",
  };
}

export function applyFormToConfig(cfg, form, lang) {
  if (!cfg) return;
  cfg.device = cfg.device || {};
  cfg.device.address = form.address.trim();
  cfg.device.package = form.packageName.trim() || "com.mihoyo.hyperion";

  cfg.schedule = cfg.schedule || {};
  cfg.schedule.enabled = Boolean(form.schedEnabled);
  cfg.schedule.cron = timeToCron(form.schedTime);
  cfg.schedule.timezone = form.timezone.trim() || "Asia/Hong_Kong";

  cfg.web = cfg.web || {};
  cfg.web.language = lang;
  cfg.web.auth_token = form.authToken.trim();
  cfg.web.stream_mode = cfg.web.stream_mode || "auto";

  cfg.notify = {
    telegram: {
      enabled: Boolean(form.tgEnabled),
      bot_token: form.tgToken.trim(),
      chat_id: form.tgChatId.trim(),
    },
    bark: {
      enabled: Boolean(form.barkEnabled),
      server: form.barkUrl.trim() || "https://api.day.app",
      device_key: form.barkKey.trim(),
    },
  };
}

export function createSettingsMethods() {
  return {
    openSettings() {
      this.notifyTestStatus = "";
      this.form = formFromConfig(this.appConfig);
      this.$refs.settingsModal?.showModal();
    },

    closeSettings() {
      this.$refs.settingsModal?.close();
    },

    collectConfig() {
      applyFormToConfig(this.appConfig, this.form, this.currentLang);
    },

    async saveConfig() {
      if (!this.appConfig) return;
      this.collectConfig();
      const res = await this.postJson("/api/config", this.appConfig);
      if (res.ok) {
        const saved = await res.json();
        if (saved?.config) this.appConfig = saved.config;
        const tok = this.form.authToken.trim();
        if (tok && tok !== "********") {
          setAuthToken(tok);
        } else if (!tok) {
          setAuthToken("");
        }
        this.appendLog(this.tr.cfgSaved);
        this.closeSettings();
      }
    },

    async testNotify() {
      if (!this.appConfig) return;
      this.collectConfig();
      this.notifyTestStatus = "...";
      const res = await this.postJson("/api/notify/test", this.appConfig);
      if (res.ok) {
        const data = await res.json();
        const summary = Object.entries(data.results || {})
          .map(([k, v]) => `${k}: ${v}`)
          .join(", ");
        this.notifyTestStatus = summary || "ok";
        this.appendLog(this.tr.notifySent + JSON.stringify(data.results));
      } else {
        this.notifyTestStatus = `HTTP ${res.status}`;
      }
    },
  };
}

from typing import Literal

from apscheduler.triggers.cron import CronTrigger
from pydantic import BaseModel, ConfigDict, Field, field_validator

from src.notify import validate_http_url


class RunRequest(BaseModel):
    games: list[str] | None = None


class TapRequest(BaseModel):
    x: int = Field(ge=0)
    y: int = Field(ge=0)


class SwipeRequest(BaseModel):
    x1: int = Field(ge=0)
    y1: int = Field(ge=0)
    x2: int = Field(ge=0)
    y2: int = Field(ge=0)
    duration: int = Field(default=300, ge=50, le=5000)


class StreamControlRequest(BaseModel):
    paused: bool | None = None


class StreamModeRequest(BaseModel):
    mode: Literal["auto", "on", "off"]


class KeyRequest(BaseModel):
    key: int = Field(ge=0)


class LanguageRequest(BaseModel):
    language: Literal["zh-TW", "zh-CN", "en"]


class DeviceConfig(BaseModel):
    model_config = ConfigDict(extra="ignore")
    adb_path: str = Field(default="adb", min_length=1)
    address: str = Field(default="192.168.5.20:5550", min_length=1)
    package: str = Field(default="com.mihoyo.hyperion", min_length=1)


class GameEntryConfig(BaseModel):
    model_config = ConfigDict(extra="ignore")
    name: str = Field(min_length=1)
    enabled: bool = True


class CheckinConfig(BaseModel):
    model_config = ConfigDict(extra="ignore")
    games: list[GameEntryConfig] = Field(default_factory=list)
    timeout_seconds: int = Field(default=180, ge=30, le=900)


class ScheduleConfig(BaseModel):
    model_config = ConfigDict(extra="ignore")
    enabled: bool = True
    cron: str = "05 00 * * *"
    timezone: str = "Asia/Hong_Kong"

    @field_validator("cron")
    @classmethod
    def check_cron(cls, v: str) -> str:
        CronTrigger.from_crontab(v.strip())
        return v.strip()


class TelegramConfig(BaseModel):
    model_config = ConfigDict(extra="ignore")
    enabled: bool = False
    bot_token: str = ""
    chat_id: str = ""


class BarkConfig(BaseModel):
    model_config = ConfigDict(extra="ignore")
    enabled: bool = False
    server: str = "https://api.day.app"
    device_key: str = ""

    @field_validator("server")
    @classmethod
    def check_server(cls, v: str) -> str:
        if not v.strip():
            return "https://api.day.app"
        return validate_http_url(v)


class NotifyConfig(BaseModel):
    model_config = ConfigDict(extra="ignore")
    telegram: TelegramConfig = Field(default_factory=TelegramConfig)
    bark: BarkConfig = Field(default_factory=BarkConfig)


class WebConfig(BaseModel):
    model_config = ConfigDict(extra="ignore")
    host: str = Field(default="0.0.0.0", min_length=1)
    port: int = Field(default=18331, ge=1, le=65535)
    auth_token: str = ""
    language: Literal["zh-TW", "zh-CN", "en"] = "zh-TW"
    stream_mode: Literal["auto", "on", "off"] = "auto"


class AppConfigUpdate(BaseModel):
    model_config = ConfigDict(extra="ignore")
    device: DeviceConfig
    checkin: CheckinConfig
    schedule: ScheduleConfig
    notify: NotifyConfig
    web: WebConfig

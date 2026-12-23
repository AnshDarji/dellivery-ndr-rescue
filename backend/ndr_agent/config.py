"""Settings from the environment, or from a .env file in the project folder."""

import os
import tomllib
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def load_env(path: Path = ROOT / ".env") -> dict[str, str]:
    values = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            key, found, value = line.strip().partition("=")
            if found and not key.startswith("#"):
                values[key.strip()] = value.strip()
    return {**values, **os.environ}


@dataclass(frozen=True)
class Settings:
    tms_base_url: str = "fake"  # "fake" runs everything against the in-memory TMS
    tms_api_key: str = "local"
    database_url: str = "sqlite:///ndr.db"
    secret_key: str = "local-only"
    console_user: str = "ops"
    console_password: str = "ops"
    eval_hooks: bool = False
    optout_scope: str = "shipment"
    remind_after: int = 30
    handoff_after: int = 60
    public_url: str = ""
    auto_contact_hours: int = 0  # message customers whose delivery failed this recently; 0 = nobody
    groq_api_key: str = ""
    gemini_api_key: str = ""
    groq_api_key_spare: str = ""  # takes over when the main key stops working, never to get past a limit
    gemini_api_key_spare: str = ""
    groq_model: str = ""
    gemini_model: str = ""
    llm_daily_limit: int = 2000

    @classmethod
    def load(cls) -> "Settings":
        env = load_env()

        def get(name: str, default):
            return env.get(name) or default

        settings = cls(
            tms_base_url=get("TMS_BASE_URL", cls.tms_base_url), tms_api_key=get("TMS_API_KEY", cls.tms_api_key),
            database_url=get("DATABASE_URL", cls.database_url), secret_key=get("SECRET_KEY", cls.secret_key),
            console_user=get("CONSOLE_USER", cls.console_user), console_password=get("CONSOLE_PASSWORD", cls.console_password),
            eval_hooks=get("EVAL_HOOKS_ENABLED", "false").lower() == "true",
            optout_scope=get("OPTOUT_SCOPE", cls.optout_scope),
            remind_after=int(get("REMINDER_AFTER_MINUTES", cls.remind_after)),
            handoff_after=int(get("HANDOFF_AFTER_REMINDER_MINUTES", cls.handoff_after)),
            public_url=get("PUBLIC_URL", ""), auto_contact_hours=int(get("AUTO_CONTACT_HOURS", 0)),
            groq_api_key=get("GROQ_API_KEY", ""), gemini_api_key=get("GEMINI_API_KEY", ""),
            groq_api_key_spare=get("GROQ_API_KEY_SPARE", ""), gemini_api_key_spare=get("GEMINI_API_KEY_SPARE", ""),
            groq_model=get("GROQ_MODEL", ""), gemini_model=get("GEMINI_MODEL", ""),
            llm_daily_limit=int(get("LLM_DAILY_LIMIT", cls.llm_daily_limit)))
        if settings.tms_base_url != "fake" and settings.secret_key in ("local-only", "change-me"):
            raise SystemExit("Set SECRET_KEY to a long random value before using a real TMS.")
        return settings


def brand_rules(brand: str) -> dict:
    """What this brand allows. Missing values come from [default] in brands.toml."""
    return {**_BRANDS["default"], **_BRANDS.get(brand, {})}


_BRANDS = tomllib.loads((Path(__file__).parent / "brands.toml").read_text(encoding="utf-8"))

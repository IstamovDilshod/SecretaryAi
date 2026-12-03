from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    bot_token: str
    gemini_api_key: str
    gemini_model: str = "gemini-2.5-flash"
    database_url: str = "sqlite+aiosqlite:///./secretary.db"
    default_tz: str = "Asia/Tashkent"
    telegram_proxy: str = ""
    public_url: str = ""
    webapp_url: str = ""
    google_client_id: str = ""
    google_client_secret: str = ""
    token_key: str = ""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @property
    def app_url(self) -> str:
        if self.webapp_url:
            return self.webapp_url
        return self.public_url.rstrip("/") + "/app/" if self.public_url else ""


settings = Settings()
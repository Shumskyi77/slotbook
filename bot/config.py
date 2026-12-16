from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    bot_token: SecretStr
    admin_chat_ids: str = ""
    business_name: str = "Barber Mokotowska 12"
    business_address: str = "ul. Mokotowska 12, Warszawa"
    db_path: str = "slotbook.db"
    timezone: str = "Europe/Warsaw"
    reminder_lead_minutes: int = Field(default=120, ge=1)
    reminder_poll_seconds: int = Field(default=60, ge=5)
    seed_demo: bool = True
    log_level: str = "INFO"

    @property
    def token(self) -> str:
        return self.bot_token.get_secret_value()

    @property
    def admin_ids(self) -> list[int]:
        ids: list[int] = []
        for chunk in self.admin_chat_ids.split(","):
            value = chunk.strip()
            if value and value.lstrip("-").isdigit():
                ids.append(int(value))
        return ids

    def is_admin(self, chat_id: int) -> bool:
        return chat_id in self.admin_ids

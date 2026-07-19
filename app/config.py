from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Configuración global. Lee de .env y de variables de entorno."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
    )

    # OpenF1
    openf1_base_url: str = "https://api.openf1.org/v1"

    # Cache (segundos). Los datos son de carreras ya corridas (inmutables),
    # así que el TTL puede ser largo sin riesgo de mostrar info vieja.
    cache_ttl: int = 21600

    # Server
    host: str = "0.0.0.0"
    port: int = 8000
    log_level: str = "info"


settings = Settings()

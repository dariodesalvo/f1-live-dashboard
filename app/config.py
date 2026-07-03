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

    # Dev mode
    use_dev_session: bool = True
    dev_session_key: int = 9839

    # Cache TTLs (segundos)
    cache_ttl_fast: int = 4
    cache_ttl_medium: int = 15
    cache_ttl_slow: int = 3600

    # Server
    host: str = "0.0.0.0"
    port: int = 8000
    log_level: str = "info"

    @property
    def session_key_param(self) -> str:
        """
        Devuelve el valor a pasar como `session_key` en queries a OpenF1.
        En dev mode usa la sesión histórica configurada;
        en producción, "latest" para apuntar a lo que esté pasando ahora.
        """
        return str(self.dev_session_key) if self.use_dev_session else "latest"


settings = Settings()

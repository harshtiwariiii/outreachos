from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings. Every field can be overridden with an env var
    (upper-case name, e.g. OLLAMA_MODEL) or a backend/.env file."""

    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    app_name: str = "OutreachOS"
    version: str = "1.2.0"

    # Storage
    database_url: str = "sqlite:///./outreachos.db"

    # Comma-separated list of allowed frontend origins
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"

    # Local LLM (Ollama)
    llm_enabled: bool = True
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.2:3b"
    embedding_model: str = "nomic-embed-text"
    llm_timeout_seconds: float = 180.0
    llm_temperature: float = 0.3

    # Who is doing the selling – used to ground outreach emails
    seller_company: str = "OutreachOS"
    seller_value_prop: str = (
        "an AI platform that watches live buyer signals, researches accounts "
        "automatically and drafts personalised outreach so SDR teams spend "
        "their time on conversations instead of manual research"
    )

    # Ideal Customer Profile used by the rule-based scorer
    icp_industries: str = "b2b saas,software,fintech,martech,sales tech,cybersecurity"
    icp_sizes: str = "50-200,200-500,500-1000"

    # Assumptions behind the "time saved" estimate on the dashboard.
    # Defaults reflect typical manual SDR effort; tune them to your own team.
    minutes_saved_per_research: int = 20
    minutes_saved_per_email: int = 10
    hot_score_threshold: int = 70

    # Access control. When APP_PASSWORD is empty (local development) the API is
    # open; when set, every /api route needs a token from POST /api/auth/login.
    app_password: str = ""
    secret_key: str = ""  # signs login tokens; falls back to a hash of the password
    token_ttl_hours: int = 24 * 7

    @property
    def auth_enabled(self) -> bool:
        return bool(self.app_password)

    @property
    def sqlalchemy_url(self) -> str:
        """Hosted Postgres providers hand out postgres:// or postgresql:// URLs;
        point them at the psycopg 3 driver that requirements.txt installs."""
        url = self.database_url.strip()
        for prefix in ("postgres://", "postgresql://"):
            if url.startswith(prefix):
                return "postgresql+psycopg://" + url[len(prefix):]
        return url

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def icp_industry_list(self) -> list[str]:
        return [i.strip().lower() for i in self.icp_industries.split(",") if i.strip()]

    @property
    def icp_size_list(self) -> list[str]:
        return [s.strip() for s in self.icp_sizes.split(",") if s.strip()]


settings = Settings()

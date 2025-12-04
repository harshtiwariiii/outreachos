from pydantic_settings import BaseSettings
from pydantic import Field


class Settings(BaseSettings):
    ollama_model: str = Field(
        default="phi3",
        description="Local Ollama model name (e.g., phi3, phi3:mini, llama3)"
    )
    embedding_model: str = Field(
        default="phi3",
        description="Model to use for embeddings via Ollama"
    )

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


settings = Settings()

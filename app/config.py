from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    db_name: str = "localllm"
    db_user: str = "localllm"
    db_password: str = "change me"
    db_host: str = "localhost"
    db_port: int = 5432

    ollama_host: str = "http://localhost:11434"
    chat_model: str = "llama3.2:3b"      # first-run default only; active model lives in the DB
    embed_model: str = "nomic-embed-text"
    embed_dim: int = 768

    retrieval_max_distance: float = 0.58

    @property
    def db_dsn(self) -> str:
        return (
            f"postgresql://{self.db_user}:{self.db_password}"
            f"@{self.db_host}:{self.db_port}/{self.db_name}"
        )


settings = Settings()
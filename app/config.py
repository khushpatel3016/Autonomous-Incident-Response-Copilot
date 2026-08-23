from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    PROJECT_NAME: str = "Aegis - Autonomous Incident-Response Copilot"
    AUTHOR: str = "Khush Patel"
    DATABASE_URL: str = "sqlite:///./sentinel.db"
    GEMINI_API_KEY: str = ""
    GITHUB_TOKEN: str = ""
    WEBHOOK_SECRET: str = ""
    ENVIRONMENT: str = "development"

    class Config:
        env_file = ".env"
        extra = "ignore"

settings = Settings()
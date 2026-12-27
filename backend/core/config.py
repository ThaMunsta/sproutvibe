from pydantic_settings import BaseSettings

# How the app introduces itself to other sites. Wikipedia refuses programs that
# don't say what they are and where to find out more.
USER_AGENT = "SproutVibe/1.0 (https://github.com/jorisdejosselin/sproutvibe)"


class Settings(BaseSettings):
    JWT_SECRET: str = "dev-secret-key-change-in-production"
    DATABASE_URL: str = "sqlite:///./planta.db"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 525960  # 1 year

    class Config:
        env_file = ".env"


settings = Settings()

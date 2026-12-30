from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    database_url: str = "sqlite:///./codelens.db"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.0-flash"
    github_token: str = ""
    frontend_origin: str = "http://localhost:3000"
    jwt_secret: str = "dev-only-change-me"
    access_token_expire_minutes: int = 10080
    github_client_id: str = ""
    github_client_secret: str = ""
    google_client_id: str = ""
    google_client_secret: str = ""
    oauth_origin: str = "https://codelens-rosy.vercel.app"
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

settings = Settings()

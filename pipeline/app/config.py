"""Settings, read from the .env file in the top folder of the repo."""

from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]
PIPELINE = ROOT / "pipeline"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")

    app_env: Literal["development", "production"] = "development"
    app_secret: str = Field(min_length=32)
    """Shared by the website and the pipeline. Created by the setup command."""
    gemini_api_1: str = ""
    gemini_api_2: str = ""
    """Used when the first key does not work."""
    gemini_model: str = "gemini-3.5-flash-lite"
    data_dir: Path = PIPELINE / "data"
    models_dir: Path = PIPELINE / "models"
    default_video: Path = ROOT / "test-footage" / "pakistan-road-01.mp4"
    clear_video: Path = ROOT / "test-footage" / "road-cars-01.mp4"
    """Optional. Shows what the system reads when the footage is clear."""

    @property
    def videos_allowed(self) -> bool:
        return self.app_env != "production"

    @property
    def images_dir(self) -> Path:
        return self.data_dir / "images"

    @property
    def videos_dir(self) -> Path:
        return self.data_dir / "videos"

    @property
    def clips_dir(self) -> Path:
        return self.data_dir / "clips"

    @property
    def database(self) -> Path:
        return self.data_dir / "vehicle-watch.db"

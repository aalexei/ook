# Settings for Ook
#
# Values can be overridden with environment variables prefixed OOK_
# (e.g. OOK_LIBRARY=~/papers.ook) or in a .env file in the working directory.
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="OOK_", env_file=".env", extra="ignore")

    TITLE: str = "Ook"
    VERSION: str = "0.3"
    MAX_SESSION_MINUTES: int = 60*24
    LOGLEVEL: str = "DEBUG"
    LOGDIR: Path = Path("logs")
    # Path to the .ook library directory
    LIBRARY: Path = Path("../alexandria_test.ook")
    # Base directory for annotation folders synced by the CLI
    ANNOTATE_BASE: Path = Path("~/Nextcloud/annotate/")
    SESSION_SECRET: str = "some-secret-key"
    HOST: str = "0.0.0.0"
    PORT: int = 8888

settings = Settings()

from pathlib import Path

from garmin_personal_api import DEFAULT_API_KEY_FILE

KEY_ENV_VAR = "GARMIN_PERSONAL_API_KEY"


def key_file() -> Path:
    return DEFAULT_API_KEY_FILE.expanduser()

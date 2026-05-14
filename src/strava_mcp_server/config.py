"""
Configuration path resolution for strava-mcp-server.

Config is stored in the appropriate user config directory per platform:
  - macOS/Linux: ~/.config/strava-mcp-server/config.env  (XDG convention)
  - Windows:     %APPDATA%\\strava-mcp-server\\config.env

A local .env file (if present) always takes precedence for developer overrides.
"""

import os
import sys
from pathlib import Path

APP_NAME = "strava-mcp-server"


def get_config_dir() -> Path:
    """Returns the appropriate config directory for the current platform."""
    if sys.platform == "win32":
        # Windows: use %APPDATA% (C:\Users\<user>\AppData\Roaming\)
        appdata = os.environ.get("APPDATA")
        if appdata:
            return Path(appdata) / APP_NAME
    # macOS / Linux: XDG convention (~/.config)
    return Path.home() / ".config" / APP_NAME


def get_config_file() -> Path:
    """Returns the path to the config file."""
    return get_config_dir() / "config.env"


def ensure_config_dir() -> Path:
    """Creates the config directory if it doesn't exist and returns its path."""
    config_dir = get_config_dir()
    config_dir.mkdir(parents=True, exist_ok=True)
    return config_dir

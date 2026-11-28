# Copyright (c) 2026 WildDragonKing
# SPDX-License-Identifier: MIT

"""Optional TOML config file for default CLI values.

Resolution order (later wins):
  1. Built-in defaults (from argparse)
  2. User config: $XDG_CONFIG_HOME, Windows %APPDATA%, or ~/.config
  3. ./coverart.toml                     (working directory, no output paths)
  4. --config PATH (explicit)
  5. Environment variables  (e.g. LASTFM_API_KEY)
  6. Command-line flags

A ``coverart.toml`` in the working directory can arrive with an untrusted
download, so its ``missing_csv`` and ``report_html`` paths are ignored with a
warning; its other keys still apply. Output paths come only from the user
config, ``--config`` or the command line.

Example file (all keys optional):

    # ~/.config/coverart-cli/config.toml
    lastfm_key  = "your-key"
    no_lastfm   = false
    no_itunes   = false
    no_deezer   = false
    no_musicbrainz = false
    no_embed    = false
    no_sidecar  = false
    min_bytes   = 30000
    replace_smaller = true
    user_agent  = "coverart-cli (mailto:you@example.com)"
"""

from __future__ import annotations

import logging
import os
import sys
import tomllib
from pathlib import Path

log = logging.getLogger(__name__)

# Keys we accept in the config file — must match argparse `dest` names.
ALLOWED_KEYS: frozenset[str] = frozenset(
    {
        "lastfm_key",
        "no_lastfm",
        "no_itunes",
        "no_deezer",
        "no_musicbrainz",
        "user_agent",
        "no_embed",
        "no_sidecar",
        "no_fallback_dirnames",
        "min_bytes",
        "replace_smaller",
        "workers",
        "dry_run",
        "missing_csv",
        "report_html",
        "no_thumbs",
        "report_only",
    }
)
BOOL_KEYS = ALLOWED_KEYS - {
    "lastfm_key",
    "user_agent",
    "min_bytes",
    "workers",
    "missing_csv",
    "report_html",
}
INT_KEYS = frozenset({"min_bytes", "workers"})
PATH_KEYS = frozenset({"missing_csv", "report_html"})
STRING_KEYS = frozenset({"lastfm_key", "user_agent"})
WORKING_DIRECTORY_CONFIG = "coverart.toml"


def default_config_paths() -> list[Path]:
    """Return the list of config paths to check, lowest-precedence first."""
    paths: list[Path] = []
    xdg = os.environ.get("XDG_CONFIG_HOME")
    # The XDG specification requires absolute paths; relative values must be
    # ignored instead of selecting an unexpected config beneath the cwd.
    if xdg and Path(xdg).is_absolute():
        config_root = Path(xdg)
    elif sys.platform == "win32":
        appdata = os.environ.get("APPDATA")
        config_root = (
            Path(appdata)
            if appdata and Path(appdata).is_absolute()
            else Path.home() / "AppData" / "Roaming"
        )
    else:
        config_root = Path.home() / ".config"
    paths.append(config_root / "coverart-cli" / "config.toml")
    paths.append(working_directory_config_path())
    return paths


def working_directory_config_path() -> Path:
    """Return the implicit config path in the current working directory."""
    return Path.cwd() / WORKING_DIRECTORY_CONFIG


def load_config(explicit_path: Path | None = None) -> dict:
    """Merge config from default locations (and the explicit path, if given).

    Higher-precedence sources overwrite earlier ones. Unknown keys are dropped
    with a warning so a typo doesn't silently change behaviour.
    """
    paths = default_config_paths()
    implicit_count = len(paths)
    if explicit_path is not None:
        paths.append(explicit_path)
    working_directory_config = working_directory_config_path()

    merged: dict = {}
    for index, p in enumerate(paths):
        # Only the implicit lookup is restricted; naming the same file with
        # --config is an explicit operator choice and keeps every key.
        untrusted = index < implicit_count and p == working_directory_config
        if not p.is_file():
            continue
        try:
            with p.open("rb") as f:
                data = tomllib.load(f)
        except (OSError, tomllib.TOMLDecodeError) as e:
            log.warning("ignoring config %s: %s", p, e)
            continue
        for key, value in data.items():
            if key not in ALLOWED_KEYS:
                log.warning("ignoring unknown config key %r in %s", key, p)
                continue
            if key in BOOL_KEYS and not isinstance(value, bool):
                log.warning("ignoring non-boolean config key %r in %s", key, p)
                continue
            if key in INT_KEYS:
                minimum = 1 if key == "workers" else 0
                if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
                    log.warning("ignoring invalid integer config key %r in %s", key, p)
                    continue
            if key in PATH_KEYS:
                if untrusted:
                    log.warning(
                        "ignoring output path config key %r in working-directory %s; "
                        "use --config or the user config for output paths",
                        key,
                        p,
                    )
                    continue
                if not isinstance(value, str):
                    log.warning("ignoring non-string path config key %r in %s", key, p)
                    continue
                value = Path(value).expanduser()
            if key in STRING_KEYS and not isinstance(value, str):
                log.warning("ignoring non-string config key %r in %s", key, p)
                continue
            merged[key] = value
    return merged

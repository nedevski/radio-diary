"""Settings from environment variables. .env.example describes each one."""

import os
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from zoneinfo import ZoneInfo

MOUNT_PATTERN = re.compile(r"[A-Za-z0-9_-]{1,100}")
DOMAIN_PATTERN = re.compile(r"(?=.{1,253}$)[a-z0-9-]{1,63}(\.[a-z0-9-]{1,63})+")


class ConfigError(Exception):
    """A setting is missing or invalid."""


@dataclass(frozen=True)
class Settings:
    username: str
    password: str = field(repr=False)
    session_secret: str = field(default="", repr=False)
    public_access: bool = False
    domain: str = ""  # empty: any address
    spotify_client_id: str = ""
    spotify_client_secret: str = field(default="", repr=False)
    sync_interval_minutes: int = 30
    stations: tuple[tuple[str, str], ...] = ()  # (name, mount)
    timezone: ZoneInfo = field(default_factory=lambda: ZoneInfo("Europe/Sofia"))
    data_dir: Path = Path("/data")


def parse_stations(value: str) -> tuple[tuple[str, str], ...]:
    """Parse "Radio 1:RADIO_1AAC_L,Radio City:RADIO_CITYAAC_L"."""
    stations = []
    for item in filter(None, (part.strip() for part in value.split(","))):
        name, _, mount = (part.strip() for part in item.rpartition(":"))
        if not name or not MOUNT_PATTERN.fullmatch(mount):
            raise ConfigError(f'STATIONS: "{item}" should look like "Radio 1:RADIO_1AAC_L"')
        if mount in (known for _, known in stations):
            raise ConfigError(f"STATIONS: {mount} is listed twice")
        stations.append((name, mount))
    return tuple(stations)


def load_settings(env: Mapping[str, str] = os.environ) -> Settings:
    def get(name: str, default: str = "") -> str:
        return env.get(name, "").strip() or default

    missing = [name for name in ("APP_USERNAME", "APP_PASSWORD") if not get(name)]
    if missing:
        raise ConfigError(f"set {' and '.join(missing)} in .env")

    interval = get("SYNC_INTERVAL_MINUTES", "30")
    if not interval.isdecimal() or not 1 <= int(interval) <= 1440:
        raise ConfigError("SYNC_INTERVAL_MINUTES should be a number from 1 to 1440")

    try:
        timezone = ZoneInfo(get("TZ", "Europe/Sofia"))
    except (KeyError, OSError, ValueError) as error:
        raise ConfigError(f'TZ: "{get("TZ")}" is not a known timezone') from error

    public_access = get("PUBLIC_ACCESS", "false").lower()
    if public_access not in ("true", "false"):
        raise ConfigError("PUBLIC_ACCESS should be true or false")
    domain = get("APP_DOMAIN").lower()
    if domain and not DOMAIN_PATTERN.fullmatch(domain):
        raise ConfigError(
            f'APP_DOMAIN: "{domain}" should look like radio.example.com, without https:// or a port'
        )
    if public_access == "true" and not domain:
        raise ConfigError("PUBLIC_ACCESS needs APP_DOMAIN, the domain name of the app")

    return Settings(
        username=get("APP_USERNAME"),
        password=get("APP_PASSWORD"),
        session_secret=get("SESSION_SECRET"),
        public_access=public_access == "true",
        domain=domain,
        spotify_client_id=get("SPOTIFY_CLIENT_ID"),
        spotify_client_secret=get("SPOTIFY_CLIENT_SECRET"),
        sync_interval_minutes=int(interval),
        stations=parse_stations(get("STATIONS")),
        timezone=timezone,
    )

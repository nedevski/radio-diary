import re
from pathlib import Path

import pytest

from app.config import ConfigError, load_settings

LOGIN = {"APP_USERNAME": "me", "APP_PASSWORD": "secret"}


def test_login_is_required():
    with pytest.raises(ConfigError, match="APP_USERNAME and APP_PASSWORD"):
        load_settings({})
    with pytest.raises(ConfigError, match="set APP_PASSWORD in"):
        load_settings({"APP_USERNAME": "me", "APP_PASSWORD": " "})


def test_empty_values_use_the_defaults():
    settings = load_settings(LOGIN | {"SYNC_INTERVAL_MINUTES": "", "TZ": "", "STATIONS": ""})
    assert settings.sync_interval_minutes == 30
    assert settings.timezone.key == "Europe/Sofia"
    assert settings.stations == ()


def test_stations():
    text = " Радио 1 : RADIO_1AAC_L, A:B:CITY , BG:BG_L : no-spotify"
    settings = load_settings(LOGIN | {"STATIONS": text})
    assert settings.stations == (
        ("Радио 1", "RADIO_1AAC_L", True),
        ("A:B", "CITY", True),
        ("BG", "BG_L", False),
    )


@pytest.mark.parametrize(
    "bad",
    [
        {"STATIONS": "RADIO_1AAC_L"},
        {"STATIONS": "Radio 1:bad mount"},
        {"STATIONS": "A:X,B:X"},
        {"STATIONS": "BG_L:no-spotify"},
        {"SYNC_INTERVAL_MINUTES": "0"},
        {"SYNC_INTERVAL_MINUTES": "soon"},
        {"TZ": "Europe/Nowhere"},
        {"PUBLIC_ACCESS": "yes", "APP_DOMAIN": "radio.example.com"},
        {"APP_DOMAIN": "https://radio.example.com"},
        {"APP_DOMAIN": "radio.example.com:8080"},
        {"APP_DOMAIN": "*"},
        {"TZ": "../etc/passwd"},
    ],
)
def test_bad_values_are_explained(bad):
    with pytest.raises(ConfigError, match=next(iter(bad))):
        load_settings(LOGIN | bad)


def test_public_access():
    assert not load_settings(LOGIN).public_access
    settings = load_settings(LOGIN | {"PUBLIC_ACCESS": "true", "APP_DOMAIN": "Radio.Example.com"})
    assert settings.public_access
    assert settings.domain == "radio.example.com"
    # The domain name is optional.
    assert load_settings(LOGIN | {"PUBLIC_ACCESS": "true"}).public_access


def test_secrets_are_not_printed():
    env = {"SPOTIFY_CLIENT_SECRET": "hidden", "SESSION_SECRET": "hidden"}
    settings = load_settings(LOGIN | env)
    assert "hidden" not in repr(settings)
    assert "secret=" not in repr(settings)


def test_env_example_matches_the_app():
    """.env.example is copied to the server, so it must list exactly what is used."""
    root = Path(__file__).parent.parent
    text = (root / ".env.example").read_text(encoding="utf-8")
    listed = dict(re.findall(r"^([A-Z_]+)=(.*)$", text, re.M))
    compose = set(re.findall(r"\$\{([A-Z_]+)", (root / "docker-compose.yml").read_text()))
    used = set(re.findall(r'"([A-Z]+(?:_[A-Z]+)*)"', (root / "app/config.py").read_text()))
    assert set(listed) == compose | used
    settings = load_settings(listed | LOGIN)
    assert len(settings.stations) == 5
    assert [name for name, _, lookups in settings.stations if not lookups] == ["BG Radio"]
    assert settings.domain == ""  # so that a copy works at any address

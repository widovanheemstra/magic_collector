import re
from pathlib import Path

import pytest
from pydantic import ValidationError

from magic_collector import Settings, create_app
from magic_collector.cli import main

ROOT = Path(__file__).resolve().parent.parent


def make(**kwargs):
    return Settings(_env_file=None, **kwargs)


def test_defaults():
    s = make()
    assert s.database_url == "sqlite:///magic_collector.db"
    assert s.database_path == "magic_collector.db"
    assert (s.debug, s.host, s.port) == (False, "127.0.0.1", 5001)


def test_legacy_database_variable_is_still_honoured(monkeypatch):
    monkeypatch.setenv("DATABASE", "old/style.db")
    assert make().database_url == "sqlite:///old/style.db"


def test_environment_overrides_defaults(monkeypatch):
    monkeypatch.setenv("PORT", "8123")
    monkeypatch.setenv("LOG_LEVEL", "debug")
    s = make()
    assert s.port == 8123 and s.log_level == "DEBUG"


@pytest.mark.parametrize(
    "kwargs, field",
    [
        ({"port": 70000}, "port"),
        ({"log_level": "loud"}, "log_level"),
        ({"database_url": "postgresql://x/y"}, "database_url"),
    ],
)
def test_invalid_values_fail_with_the_setting_named(kwargs, field):
    with pytest.raises(ValidationError) as exc:
        make(**kwargs)
    assert field in str(exc.value)


def test_debug_is_refused_on_a_public_host():
    with pytest.raises(ValidationError, match="loopback"):
        make(debug=True, host="0.0.0.0")
    assert make(debug=True, host="127.0.0.1").debug is True
    assert make(debug=True, host="localhost").debug is True


def test_create_app_uses_the_given_settings(tmp_path, monkeypatch):
    from magic_collector import db, legacy

    # create_app configures module globals; monkeypatch restores them afterwards.
    monkeypatch.setattr(db, "_engine", db._engine)
    monkeypatch.setattr(legacy, "DATABASE", legacy.DATABASE)
    monkeypatch.setattr(legacy, "SETTINGS", legacy.SETTINGS)
    settings = make(database_url=f"sqlite:///{tmp_path}/x.db", secret_key="abc")
    app = create_app(settings)
    assert app.config["SETTINGS"] is settings
    assert app.secret_key == "abc"
    assert f"{tmp_path}/x.db" == legacy.DATABASE


def test_cli_without_a_command_prints_help(capsys):
    assert main([]) == 0
    assert "magic-collector" in capsys.readouterr().out


def test_every_setting_is_documented_and_in_env_example():
    docs = (ROOT / "docs/user/configuration.md").read_text()
    env_example = (ROOT / ".env.example").read_text()
    env_names = set(re.findall(r"^([A-Z_]+)=", env_example, flags=re.M))
    for name in Settings.model_fields:
        upper = name.upper()
        assert f"`{upper}`" in docs, f"{upper} missing from docs/user/configuration.md"
        assert upper in env_names, f"{upper} missing from .env.example"

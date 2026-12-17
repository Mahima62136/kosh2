import pytest
from sqlalchemy import select

from app.cli import create_admin, main
from app.config import Settings
from app.models import User
from kosh_common.settings import unescape_pem


def test_escaped_pem_is_restored_to_multiline():
    escaped = "-----BEGIN PUBLIC KEY-----\\nAAAA\\n-----END PUBLIC KEY-----\\n"
    assert unescape_pem(escaped) == "-----BEGIN PUBLIC KEY-----\nAAAA\n-----END PUBLIC KEY-----\n"


def test_non_pem_values_are_left_alone():
    assert unescape_pem("plain\\nvalue") == "plain\\nvalue"
    assert unescape_pem(None) is None


def test_settings_unescape_the_key_from_the_environment(monkeypatch):
    monkeypatch.setenv("JWT_PUBLIC_KEY", "-----BEGIN PUBLIC KEY-----\\nAAAA\\n-----END PUBLIC KEY-----")
    settings = Settings(service_name="auth-service", database_url="sqlite://")
    assert "\n" in settings.jwt_public_key and "\\n" not in settings.jwt_public_key


def test_create_admin_stores_an_admin_once(app):
    factory = app.state.session_factory
    assert create_admin("boss@example.com", "correct horse battery", factory) == "created"
    assert create_admin("boss@example.com", "correct horse battery", factory) == "exists"
    with factory() as session:
        assert session.scalar(select(User.role).where(User.email == "boss@example.com")) == "admin"


def test_cli_rejects_short_passwords_and_bad_emails(monkeypatch, tmp_path):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'cli.db'}")
    monkeypatch.setenv("ADMIN_PASSWORD", "short")
    assert main(["create-admin", "boss@example.com"]) == 2
    monkeypatch.setenv("ADMIN_PASSWORD", "correct horse battery")
    assert main(["create-admin", "not-an-email"]) == 2
    assert main(["wrong-command"]) == 2

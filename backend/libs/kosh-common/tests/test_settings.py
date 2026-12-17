import pytest
from pydantic import ValidationError

from kosh_common.settings import KoshSettings


def test_dev_allows_missing_public_key():
    settings = KoshSettings(service_name="calc-service", app_env="dev")
    assert settings.jwt_public_key is None


def test_production_requires_public_key():
    with pytest.raises(ValidationError, match="JWT_PUBLIC_KEY"):
        KoshSettings(service_name="calc-service", app_env="production")


def test_service_name_is_required():
    with pytest.raises(ValidationError):
        KoshSettings(service_name="")

import pytest


@pytest.fixture(autouse=True)
def fast_password_hasher(settings):
    """Прискорює хешування паролів під час запуску автотестів без зміни бойових налаштувань."""
    settings.PASSWORD_HASHERS = [
        'django.contrib.auth.hashers.MD5PasswordHasher',
    ]

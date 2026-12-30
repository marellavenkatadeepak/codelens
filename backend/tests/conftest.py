"""Set up isolated storage before any test imports cached settings."""
import os
import tempfile

_storage = tempfile.TemporaryDirectory()
os.environ.update(
    DATABASE_URL="sqlite:///" + os.path.join(_storage.name, "tests.db"),
    JWT_SECRET="local-testing-only-" * 3,
    CODELENS_DISABLE_WORKER="1",
    CODELENS_SKIP_MIGRATIONS="1",
    RATE_LIMIT_AUTH="1000",
    GITHUB_CLIENT_ID="",
    GITHUB_CLIENT_SECRET="",
    GOOGLE_CLIENT_ID="",
    GOOGLE_CLIENT_SECRET="",
)


def pytest_sessionfinish(session, exitstatus):
    from app.database import engine
    engine.dispose()
    _storage.cleanup()

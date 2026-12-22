import os

from dotenv import load_dotenv
from sqlalchemy.engine import URL


load_dotenv()

_INVALID_SECRET_KEYS = {
    "fallback_rahasia_lokal",
    "replace-with-a-long-random-secret",
    "your-secret-key",
    "change-me",
    "changeme",
}


def get_secret_key() -> str:
    value = os.getenv("SECRET_KEY")
    if not value or not value.strip() or value.strip().lower() in _INVALID_SECRET_KEYS:
        raise RuntimeError("SECRET_KEY must be set to a non-placeholder value")
    return value


def get_database_url() -> URL:
    if os.getenv("DATABASE_URL"):
        raise RuntimeError("DATABASE_URL is no longer supported; use DB_HOST, DB_PORT, DB_USER, DB_PASS, and DB_NAME")

    names = ("DB_HOST", "DB_PORT", "DB_USER", "DB_PASS", "DB_NAME")
    missing = [name for name in names if not os.getenv(name)]
    if missing:
        raise RuntimeError(f"Missing database configuration: {', '.join(missing)}")

    try:
        port = int(os.environ["DB_PORT"])
    except ValueError as error:
        raise RuntimeError("DB_PORT must be an integer") from error
    if not 1 <= port <= 65535:
        raise RuntimeError("DB_PORT must be between 1 and 65535")

    return URL.create(
        "postgresql+psycopg2",
        username=os.environ["DB_USER"],
        password=os.environ["DB_PASS"],
        host=os.environ["DB_HOST"],
        port=port,
        database=os.environ["DB_NAME"],
    )


def get_redis_url() -> str:
    value = os.getenv("REDIS_URL")
    if not value or not value.strip():
        raise RuntimeError("REDIS_URL must be set")
    return value

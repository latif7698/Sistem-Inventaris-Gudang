import hmac
import os
import unicodedata

import redis
from fastapi import HTTPException, Request
from redis.backoff import NoBackoff
from redis.retry import Retry

from app.core.config import get_redis_url, get_secret_key


def positive_setting(name, default):
    value = int(os.getenv(name, default))
    if value < 1:
        raise ValueError(f"{name} must be positive")
    return value


IP_LIMIT = positive_setting("AUTH_IP_LIMIT", 60)
ACCOUNT_LIMIT = positive_setting("AUTH_ACCOUNT_LIMIT", 10)
WINDOW = positive_setting("AUTH_WINDOW_SECONDS", 60)
client = redis.Redis.from_url(get_redis_url(), socket_connect_timeout=1, socket_timeout=1,
                              retry=Retry(NoBackoff(), 0))

# Check both quotas before charging either. Blocked requests do not extend the window.
COUNT_ATTEMPT = """
local wait = 0
for i, key in ipairs(KEYS) do
    if tonumber(redis.call('GET', key) or 0) >= tonumber(ARGV[i]) then
        wait = math.max(wait, 1, math.ceil(redis.call('PTTL', key) / 1000))
    end
end
if wait > 0 then return wait end
for _, key in ipairs(KEYS) do
    if redis.call('INCR', key) == 1 then redis.call('EXPIRE', key, ARGV[3]) end
end
return 0
"""


def check_attempt(request: Request, operation: str, username: str):
    ip = request.client.host if request.client else "unknown"
    account = unicodedata.normalize("NFKC", username).strip().casefold()
    secret = get_secret_key().encode()
    keys = [f"auth:{operation}:{kind}:" + hmac.digest(secret, value.encode(), "sha256").hex()
            for kind, value in (("ip", ip), ("account", account))]
    try:
        wait = client.eval(COUNT_ATTEMPT, 2, *keys, IP_LIMIT, ACCOUNT_LIMIT, WINDOW)
    except redis.RedisError:
        raise HTTPException(503, "Layanan autentikasi sementara tidak tersedia") from None
    if wait:
        raise HTTPException(429, "Terlalu banyak percobaan autentikasi", headers={"Retry-After": str(wait)})

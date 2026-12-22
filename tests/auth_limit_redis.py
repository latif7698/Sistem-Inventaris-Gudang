"""Run with venv/bin/python -m tests.auth_limit_redis (requires redis-server)."""
import os
import secrets
import subprocess
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

from fastapi import HTTPException, Request
from redis import Redis


def main():
    with tempfile.TemporaryDirectory() as directory:
        socket = Path(directory) / "redis.sock"
        server = subprocess.Popen(["redis-server", "--port", "0", "--unixsocket", str(socket),
                                   "--save", "", "--appendonly", "no"], stdout=subprocess.DEVNULL)
        try:
            for _ in range(100):
                if socket.exists():
                    break
                if server.poll() is not None:
                    raise RuntimeError("Redis sementara gagal dimulai")
                time.sleep(.02)
            os.environ.update(REDIS_URL=f"unix://{socket}", SECRET_KEY=secrets.token_hex(32),
                              AUTH_IP_LIMIT="3", AUTH_ACCOUNT_LIMIT="2", AUTH_WINDOW_SECONDS="2")
            from app.services.auth_limit import check_attempt

            def attempt(ip, username, forwarded="192.0.2.100", route="login"):
                request = Request({"type": "http", "client": (ip, 80),
                                   "headers": [(b"x-forwarded-for", forwarded.encode())]})
                try:
                    check_attempt(request, route, username)
                except HTTPException as error:
                    assert error.status_code == 429
                    assert 1 <= int(error.headers["Retry-After"]) <= 2
                    return False
                return True

            barrier = Barrier(8)
            def race(i):
                barrier.wait(timeout=5)
                return attempt(f"192.0.2.{i+1}", " Ｔester " if i % 2 else "TESTER")

            with ThreadPoolExecutor(8) as pool:
                assert sum(pool.map(race, range(8))) == 2
            for i in range(3):
                assert attempt("192.0.2.90", f"account{i}", f"198.51.100.{i}")
            assert not attempt("192.0.2.90", "fresh", "198.51.100.10")
            assert attempt("192.0.2.90", "tester", route="register")
            with Redis(unix_socket_path=str(socket)) as reader:
                keys = list(reader.scan_iter("auth:*"))
                assert keys and all(0 < reader.pttl(k) <= 2000 for k in keys)
                deadline = time.monotonic() + 4
                while reader.dbsize():
                    assert time.monotonic() < deadline
                    time.sleep(.03)
            assert attempt("192.0.2.90", "tester")
            server.terminate()
            server.wait(timeout=5)
            try:
                attempt_after_outage = Request({"type": "http", "client": ("192.0.2.1", 80)})
                check_attempt(attempt_after_outage, "register", "tester")
            except HTTPException as error:
                assert error.status_code == 503
            else:
                raise AssertionError("Registration allowed without Redis")
        finally:
            server.terminate()
            server.wait(timeout=5)


if __name__ == "__main__":
    main()

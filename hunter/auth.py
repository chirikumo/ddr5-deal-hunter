from collections import defaultdict, deque
from getpass import getpass
import hashlib
import hmac
import re
import secrets

from fastapi import HTTPException, Request

from .db import LoginSession, now

COOKIE = "ddr5_session"
TTL = 43200


def password_hash(password, salt=None):
    if not (16 <= len(password) <= 256):
        raise ValueError("Le mot de passe doit comporter 16 à 256 caractères")
    salt = salt if salt is not None else secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=2**16, r=8, p=1, maxmem=96 * 1024 * 1024)
    return f"scrypt:{salt.hex()}:{digest.hex()}"


def valid_hash(value):
    return bool(re.fullmatch(r"scrypt:[0-9a-f]{32}:[0-9a-f]{128}", value))


def verify(password, encoded):
    if not (16 <= len(password) <= 256 and valid_hash(encoded)):
        return False
    marker, salt, digest = encoded.split(":")
    actual = password_hash(password, bytes.fromhex(salt))
    return hmac.compare_digest(actual, f"{marker}:{salt}:{digest}")


def session_key(token):
    return hashlib.sha256(token.encode()).hexdigest()


def local_request(request: Request) -> bool:
    hosts = request.headers.getlist("host")
    return (
        request.client is not None
        and request.client.host in {"127.0.0.1", "::1"}
        and len(hosts) == 1
        and re.fullmatch(r"(?:localhost|127\.0\.0\.1|\[::1\])(?::[0-9]+)?", hosts[0], re.IGNORECASE) is not None
        and not any(header in request.headers for header in (
            "forwarded", "x-forwarded-for", "x-forwarded-host", "x-forwarded-proto",
        ))
    )


def require_auth(request: Request):
    if request.app.state.cfg.local_access:
        return
    token = request.cookies.get(COOKIE, "")
    if token and len(token) < 70:
        with request.app.state.session() as db:
            row = db.get(LoginSession, session_key(token))
            if row and row.expires > now():
                return
    raise HTTPException(401, "Session requise")


def csrf(request: Request):
    if request.headers.get("X-DDR5-Request") != "1":
        raise HTTPException(403, "Requête applicative requise")


class LoginLimits:
    def __init__(self):
        self.attempts = defaultdict(deque)

    def check(self, client):
        stamp = now()
        for name, entries in list(self.attempts.items()):
            while entries and entries[0] <= stamp - 300:
                entries.popleft()
            if not entries:
                del self.attempts[name]
        bucket = self.attempts[client]
        global_bucket = self.attempts["all"]
        if len(bucket) >= 6 or len(global_bucket) >= 30:
            raise HTTPException(429, "Trop de tentatives. Réessayez dans quelques minutes.")
        bucket.append(stamp)
        global_bucket.append(stamp)


if __name__ == "__main__":
    first = getpass("Mot de passe administrateur (16 caractères ou plus) : ")
    if first != getpass("Confirmation : "):
        raise SystemExit("Les mots de passe diffèrent.")
    print(password_hash(first))

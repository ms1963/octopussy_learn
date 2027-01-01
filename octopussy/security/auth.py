"""
Authentication and authorization (RBAC) for Octopussy.

Security rules (2.0):
- No hardcoded admin key. The bootstrap admin key comes from the constructor,
  from the environment variable ``OCTOPUSSY_ADMIN_KEY`` or is generated randomly.
- API keys are stored as SHA-256 digests only and compared in constant time.
- ``authenticate`` refuses deactivated users.
- With a ``store_path`` users (digests only) survive restarts. A generated admin key is
  written once to ``admin_key.txt`` (mode 0600) next to the store, never logged.
- Login cookies of the web UI are HMAC-signed tokens bound to the user's current key:
  rotating the key or deactivating the user invalidates them.
"""

import hashlib
import hmac
import json
import logging
import os
import secrets
import threading
import time
import uuid
from dataclasses import dataclass, field
from typing import Dict, List, Optional

logger = logging.getLogger("octopussy.auth")

ADMIN_KEY_ENV = "OCTOPUSSY_ADMIN_KEY"
MIN_KEY_LENGTH = 16


def _digest(api_key: str) -> str:
    return hashlib.sha256(api_key.encode("utf-8")).hexdigest()


@dataclass
class User:
    user_id: str
    username: str
    role: str  # "user" or "admin"
    api_key: str = field(repr=False)  # plain key, only kept on the object returned at creation
    active: bool = True


class AuthManager:
    """
    Authentication and Authorization (RBAC).
    Assigns a unique user ID upon registration, manages API keys and roles.
    """

    def __init__(self, admin_key: Optional[str] = None, store_path: Optional[str] = None):
        self._lock = threading.RLock()
        self.users_by_id: Dict[str, User] = {}
        self.users_by_name: Dict[str, User] = {}
        self._users_by_digest: Dict[str, User] = {}
        self._digest_of: Dict[str, str] = {}
        self.store_path = store_path
        self.generated_admin_key_file: Optional[str] = None
        key = admin_key or os.getenv(ADMIN_KEY_ENV) or None
        if key is not None and len(key) < MIN_KEY_LENGTH:
            raise ValueError(f"Admin key must have at least {MIN_KEY_LENGTH} characters.")
        self._load()
        existing = self.users_by_name.get("admin")
        if existing is not None:
            if key is not None:            # the configured key is authoritative
                self._set_key(existing, key)
                existing.active = True
                self._save()
            self.admin: User = existing
        else:
            # Bootstrap admin; a random key is generated when none is configured.
            self.admin = self.register("admin", role="admin", predefined_key=key)
            if key is None and store_path:
                self.generated_admin_key_file = os.path.join(os.path.dirname(store_path), "admin_key.txt")
                _write_private(self.generated_admin_key_file, self.admin.api_key + "\n")
                logger.warning("Generated admin API key written to %s (readable only by you).",
                               self.generated_admin_key_file)

    # -- persistence -------------------------------------------------------------
    def _load(self) -> None:
        if not self.store_path or not os.path.exists(self.store_path):
            return
        with open(self.store_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        for u in data.get("users", []):
            user = User(user_id=u["user_id"], username=u["username"], role=u.get("role", "user"), api_key="",
                        active=bool(u.get("active", True)))
            self.users_by_id[user.user_id] = user
            self.users_by_name[user.username] = user
            self._users_by_digest[u["key_digest"]] = user
            self._digest_of[user.user_id] = u["key_digest"]

    def _save(self) -> None:
        if not self.store_path:
            return
        with self._lock:
            users = [{"user_id": u.user_id, "username": u.username, "role": u.role, "active": u.active,
                      "key_digest": self._digest_of[u.user_id]} for u in self.users_by_id.values()]
        _write_private(self.store_path, json.dumps({"users": users}, indent=2))

    def _set_key(self, user: User, api_key: str) -> None:
        with self._lock:
            old = self._digest_of.get(user.user_id)
            if old:
                self._users_by_digest.pop(old, None)
            digest = _digest(api_key)
            self._users_by_digest[digest] = user
            self._digest_of[user.user_id] = digest
            user.api_key = api_key

    # -- users -------------------------------------------------------------------
    def register(self, username: str, role: str = "user", predefined_key: Optional[str] = None) -> User:
        if role not in ("user", "admin"):
            raise ValueError(f"Unknown role '{role}'.")
        username = str(username).strip()
        if not username:
            raise ValueError("Username must not be empty.")
        with self._lock:
            if username in self.users_by_name:
                raise ValueError(f"Username '{username}' already exists.")
            api_key = predefined_key or f"octo_{secrets.token_urlsafe(24)}"
            digest = _digest(api_key)
            if digest in self._users_by_digest:
                raise ValueError("API key already in use.")
            user = User(user_id=f"user_{uuid.uuid4().hex[:8]}", username=username, role=role, api_key=api_key)
            self.users_by_id[user.user_id] = user
            self.users_by_name[username] = user
            self._users_by_digest[digest] = user
            self._digest_of[user.user_id] = digest
        self._save()
        return user

    def authenticate(self, api_key: Optional[str]) -> Optional[User]:
        """Return the active user for ``api_key`` or None (constant-time compare)."""
        if not api_key or not isinstance(api_key, str):
            return None
        digest = _digest(api_key)
        found: Optional[User] = None
        with self._lock:
            for known, user in self._users_by_digest.items():
                if hmac.compare_digest(known, digest):
                    found = user
        if found is None or not found.active:
            return None
        return found

    def get_user(self, username: str) -> Optional[User]:
        return self.users_by_name.get(username)

    def list_users(self) -> List[Dict[str, object]]:
        with self._lock:
            return [{"user_id": u.user_id, "username": u.username, "role": u.role, "active": u.active}
                    for u in self.users_by_id.values()]

    def deactivate(self, username: str) -> bool:
        with self._lock:
            user = self.users_by_name.get(username)
            if not user:
                return False
            if user is self.admin:
                raise ValueError("The bootstrap admin cannot be deactivated; rotate its key instead.")
            user.active = False
        self._save()
        return True

    def activate(self, username: str) -> bool:
        with self._lock:
            user = self.users_by_name.get(username)
            if not user:
                return False
            user.active = True
        self._save()
        return True

    def rotate_key(self, username: str) -> str:
        """Issue a new key for ``username``; the old key stops working."""
        user = self.users_by_name[username]
        new_key = f"octo_{secrets.token_urlsafe(24)}"
        self._set_key(user, new_key)
        self._save()
        return new_key

    def check_permission(self, user: Optional[User], required_role: str = "user") -> bool:
        if not user or not user.active:
            return False
        if required_role == "admin":
            return user.role == "admin"
        return True

    # -- signed login tokens (web UI cookie) -----------------------------------------
    def issue_token(self, user: User, secret: str, ttl_seconds: float) -> str:
        expiry = int(time.time() + ttl_seconds)
        gen = self._digest_of[user.user_id][:16]
        payload = f"{user.user_id}.{expiry}.{gen}"
        sig = hmac.new(secret.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256).hexdigest()
        return f"{payload}.{sig}"

    def verify_token(self, token: Optional[str], secret: str) -> Optional[User]:
        if not token or token.count(".") != 3:
            return None
        user_id, expiry, gen, sig = token.split(".")
        payload = f"{user_id}.{expiry}.{gen}"
        good = hmac.new(secret.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(good, sig):
            return None
        try:
            if int(expiry) < time.time():
                return None
        except ValueError:
            return None
        user = self.users_by_id.get(user_id)
        if user is None or not user.active or not hmac.compare_digest(self._digest_of[user_id][:16], gen):
            return None
        return user


def _write_private(path: str, text: str) -> None:
    """Write a file readable only by the owner (atomic replace)."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = f"{path}.tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, path)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass

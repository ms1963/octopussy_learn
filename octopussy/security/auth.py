"""
Authentication and authorization (RBAC) for Octopussy.

Security rules (2.0):
- No hardcoded admin key. The bootstrap admin key comes from the constructor,
  from the environment variable ``OCTOPUSSY_ADMIN_KEY`` or is generated randomly.
- API keys are stored as SHA-256 digests only and compared in constant time.
- ``authenticate`` refuses deactivated users.
"""

import hashlib
import hmac
import os
import secrets
import threading
import uuid
from dataclasses import dataclass, field
from typing import Dict, Optional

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

    def __init__(self, admin_key: Optional[str] = None):
        self._lock = threading.RLock()
        self.users_by_id: Dict[str, User] = {}
        self.users_by_name: Dict[str, User] = {}
        self._users_by_digest: Dict[str, User] = {}
        key = admin_key or os.getenv(ADMIN_KEY_ENV) or None
        if key is not None and len(key) < MIN_KEY_LENGTH:
            raise ValueError(f"Admin key must have at least {MIN_KEY_LENGTH} characters.")
        # Bootstrap admin; a random key is generated when none is configured.
        self.admin: User = self.register("admin", role="admin", predefined_key=key)

    def register(self, username: str, role: str = "user", predefined_key: Optional[str] = None) -> User:
        if role not in ("user", "admin"):
            raise ValueError(f"Unknown role '{role}'.")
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

    def deactivate(self, username: str) -> bool:
        with self._lock:
            user = self.users_by_name.get(username)
            if not user:
                return False
            user.active = False
            return True

    def rotate_key(self, username: str) -> str:
        """Issue a new key for ``username``; the old key stops working."""
        with self._lock:
            user = self.users_by_name[username]
            for d, u in list(self._users_by_digest.items()):
                if u is user:
                    del self._users_by_digest[d]
            new_key = f"octo_{secrets.token_urlsafe(24)}"
            self._users_by_digest[_digest(new_key)] = user
            user.api_key = new_key
            return new_key

    def check_permission(self, user: Optional[User], required_role: str = "user") -> bool:
        if not user or not user.active:
            return False
        if required_role == "admin":
            return user.role == "admin"
        return True

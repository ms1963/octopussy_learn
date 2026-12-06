import uuid
import hashlib
import secrets
from dataclasses import dataclass
from typing import Dict, Optional

@dataclass
class User:
    user_id: str
    username: str
    role: str  # "user" or "admin"
    api_key: str
    active: bool = True

class AuthManager:
    """
    Authentication and Authorization (RBAC).
    Assigns unique user ID upon registration, manages API keys and roles.
    """
    def __init__(self):
        self.users_by_id: Dict[str, User] = {}
        self.users_by_key: Dict[str, User] = {}
        self.users_by_name: Dict[str, User] = {}
        # Pre-seed default admin
        self.register("admin", role="admin", predefined_key="octo-admin-secret-key-1234")

    def register(self, username: str, role: str = "user", predefined_key: Optional[str] = None) -> User:
        if username in self.users_by_name:
            raise ValueError(f"Username '{username}' already exists.")
        user_id = f"user_{uuid.uuid4().hex[:8]}"
        api_key = predefined_key or f"octo_{secrets.token_urlsafe(24)}"
        user = User(user_id=user_id, username=username, role=role, api_key=api_key)
        self.users_by_id[user_id] = user
        self.users_by_key[api_key] = user
        self.users_by_name[username] = user
        return user

    def authenticate(self, api_key: str) -> Optional[User]:
        return self.users_by_key.get(api_key)

    def check_permission(self, user: User, required_role: str = "user") -> bool:
        if not user or not user.active:
            return False
        if required_role == "admin":
            return user.role == "admin"
        return True

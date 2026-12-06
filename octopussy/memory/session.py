import os
import json
import time
import threading
from typing import Dict, Any, List, Optional
from octopussy.config import get_config, OctopussyConfig, LLMConfig
from octopussy.memory.working import WorkingMemory
from octopussy.llm.base import BaseLLMProvider
from octopussy.llm.factory import create_llm_provider

class Session:
    def __init__(self, session_id: str, user_id: str = "default_user", title: Optional[str] = None, llm_config: Optional[Dict[str, Any]] = None):
        self.session_id = session_id
        self.user_id = user_id
        self.title = title or f"Session {session_id[:8]}"
        self.created_at = time.time()
        self.last_active = time.time()
        self.working_memory = WorkingMemory(max_turns=30)
        # llm_config: {"provider": ..., "model": ..., "base_url": ..., "api_key": ..., "fallback_provider": ..., "fallback_model": ..., "fallback_base_url": ...}
        self.llm_config = llm_config or {}
        self.messages: List[Dict[str, Any]] = []

    def get_llm_provider(self) -> BaseLLMProvider:
        cfg = get_config()
        if self.llm_config:
            provider = self.llm_config.get("provider", cfg.llm.provider)
            model = self.llm_config.get("model", cfg.llm.model)
            api_key = self.llm_config.get("api_key", cfg.llm.api_key)
            base_url = self.llm_config.get("base_url", cfg.llm.base_url)
            fallback_provider = self.llm_config.get("fallback_provider", cfg.llm.fallback_provider)
            fallback_model = self.llm_config.get("fallback_model", cfg.llm.fallback_model)
            fallback_base_url = self.llm_config.get("fallback_base_url", cfg.llm.fallback_base_url)

            custom_cfg = OctopussyConfig(
                llm=LLMConfig(
                    provider=provider,
                    model=model,
                    api_key=api_key,
                    base_url=base_url,
                    fallback_provider=fallback_provider,
                    fallback_model=fallback_model,
                    fallback_base_url=fallback_base_url,
                    temperature=self.llm_config.get("temperature", cfg.llm.temperature),
                    max_tokens=self.llm_config.get("max_tokens", cfg.llm.max_tokens)
                ),
                jev=cfg.jev,
                mcp=cfg.mcp,
                plugins_dir=cfg.plugins_dir,
                wiki_dir=cfg.wiki_dir,
                log_level=cfg.log_level
            )
            return create_llm_provider(custom_cfg)
        return create_llm_provider(cfg)

    def to_dict(self) -> Dict[str, Any]:
        cfg = get_config()
        effective_provider = self.llm_config.get("provider", cfg.llm.provider)
        effective_model = self.llm_config.get("model", cfg.llm.model)
        effective_fallback_provider = self.llm_config.get("fallback_provider", cfg.llm.fallback_provider)
        effective_fallback_model = self.llm_config.get("fallback_model", cfg.llm.fallback_model)
        return {
            "session_id": self.session_id,
            "user_id": self.user_id,
            "title": self.title,
            "created_at": self.created_at,
            "last_active": self.last_active,
            "turns_count": len(self.messages),
            "llm_provider": effective_provider,
            "llm_model": effective_model,
            "fallback_provider": effective_fallback_provider,
            "fallback_model": effective_fallback_model,
            "is_custom_llm": bool(self.llm_config)
        }

class SessionManager:
    _instance = None
    _init_lock = threading.Lock()

    def __init__(self):
        self._lock = threading.RLock()
        self._sessions: Dict[str, Session] = {}
        # Ensure default session exists
        default_sess = Session(session_id="default", user_id="default_user", title="Main Session")
        self._sessions["default"] = default_sess

    @classmethod
    def get_instance(cls) -> 'SessionManager':
        if cls._instance is None:
            with cls._init_lock:
                if cls._instance is None:
                    cls._instance = SessionManager()
        return cls._instance

    def create_session(self, session_id: Optional[str] = None, user_id: str = "default_user", title: Optional[str] = None, llm_config: Optional[Dict[str, Any]] = None) -> Session:
        import uuid
        s_id = session_id or str(uuid.uuid4())[:8]
        sess = Session(session_id=s_id, user_id=user_id, title=title, llm_config=llm_config)
        with self._lock:
            self._sessions[s_id] = sess
        return sess

    def get_session(self, session_id: str) -> Optional[Session]:
        with self._lock:
            return self._sessions.get(session_id)

    def get_or_create(self, session_id: str, user_id: str = "default_user") -> Session:
        with self._lock:
            if session_id not in self._sessions:
                return self.create_session(session_id=session_id, user_id=user_id)
            return self._sessions[session_id]

    def list_sessions(self, user_id: Optional[str] = None) -> List[Dict[str, Any]]:
        with self._lock:
            sessions = list(self._sessions.values())
        if user_id:
            sessions = [s for s in sessions if s.user_id == user_id]
        sessions.sort(key=lambda s: s.last_active, reverse=True)
        return [s.to_dict() for s in sessions]

    def list_users(self) -> List[str]:
        with self._lock:
            users = set(s.user_id for s in self._sessions.values())
        if not users:
            users.add("default_user")
        return sorted(list(users))

    def delete_session(self, session_id: str) -> bool:
        with self._lock:
            if session_id in self._sessions and session_id != "default":
                del self._sessions[session_id]
                return True
            return False

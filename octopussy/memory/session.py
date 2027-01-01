"""
Chat sessions of the web console. Sessions are persisted as JSON files in
OCTO_SESSIONS_DIR, memory.sessions_dir or <data_dir>/sessions and reloaded on start. API keys of
per-session LLM settings are kept in memory only and never written to disk.
"""
import os
import json
import time
import logging
import threading
import dataclasses
from typing import Dict, Any, List, Optional
from octopussy.config import get_config, LLMConfig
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
        self.working_memory = WorkingMemory(max_turns=get_config().memory.working_memory_max_turns)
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

            custom_cfg = dataclasses.replace(
                cfg,
                llm=LLMConfig(
                    provider=provider,
                    model=model,
                    api_key=api_key,
                    base_url=base_url,
                    fallback_provider=fallback_provider,
                    fallback_model=fallback_model,
                    fallback_base_url=fallback_base_url,
                    fallback_api_key=self.llm_config.get("fallback_api_key", cfg.llm.fallback_api_key),
                    temperature=self.llm_config.get("temperature", cfg.llm.temperature),
                    max_tokens=self.llm_config.get("max_tokens", cfg.llm.max_tokens),
                    fallback_models=list(cfg.llm.fallback_models),
                )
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

    def to_record(self) -> Dict[str, Any]:
        """Serializable state without secrets and without inline attachment data."""
        turns = []
        for t in self.working_memory.get_context():
            atts = [{k: v for k, v in a.items() if k not in ("data", "base64", "content")}
                    for a in t.get("attachments", []) if isinstance(a, dict)]
            turns.append({"role": t["role"], "content": t["content"], "attachments": atts})
        llm = {k: v for k, v in self.llm_config.items() if k not in ("api_key", "fallback_api_key")}
        return {"session_id": self.session_id, "user_id": self.user_id, "title": self.title,
                "created_at": self.created_at, "last_active": self.last_active,
                "llm_config": llm, "turns": turns}

    @classmethod
    def from_record(cls, rec: Dict[str, Any]) -> "Session":
        s = cls(rec["session_id"], rec.get("user_id", "default_user"), rec.get("title"), rec.get("llm_config") or {})
        s.created_at = rec.get("created_at", s.created_at)
        s.last_active = rec.get("last_active", s.last_active)
        for t in rec.get("turns", []):
            s.working_memory.add_turn(t.get("role", "user"), t.get("content", ""), t.get("attachments"))
        return s


logger = logging.getLogger("octopussy.memory.session")


class SessionManager:
    _instance = None
    _init_lock = threading.Lock()

    def __init__(self, storage_dir: Optional[str] = None):
        self._lock = threading.RLock()
        self._sessions: Dict[str, Session] = {}
        self.storage_dir = storage_dir or get_config().sessions_path()
        self._load_all()
        if "default" not in self._sessions:
            self._sessions["default"] = Session(session_id="default", user_id="default_user", title="Main Session")

    def _path(self, session_id: str) -> str:
        safe = "".join(c for c in session_id if c.isalnum() or c in "-_") or "session"
        return os.path.join(self.storage_dir, f"{safe}.json")

    def _load_all(self) -> None:
        if not os.path.isdir(self.storage_dir):
            return
        for name in os.listdir(self.storage_dir):
            if not name.endswith(".json"):
                continue
            try:
                with open(os.path.join(self.storage_dir, name), "r", encoding="utf-8") as f:
                    sess = Session.from_record(json.load(f))
                self._sessions[sess.session_id] = sess
            except Exception as e:
                logger.warning("Session file %s skipped: %s", name, e)

    def persist(self, session: Session) -> None:
        """Write one session to disk (atomic replace)."""
        os.makedirs(self.storage_dir, exist_ok=True)
        path = self._path(session.session_id)
        tmp = path + ".tmp"
        with self._lock:
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(session.to_record(), f, ensure_ascii=False, indent=1)
            os.replace(tmp, path)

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
        self.persist(sess)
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
                try:
                    os.remove(self._path(session_id))
                except FileNotFoundError:
                    pass
                return True
            return False

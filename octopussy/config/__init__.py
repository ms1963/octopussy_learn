"""Octopussy configuration package."""
from octopussy.config.settings import AppConfig, LLMConfig, SecurityConfig

# Also expose everything from the root config module for backwards compatibility
import sys
from pathlib import Path

# Load config.py content into this package namespace
_root_config_path = Path(__file__).parent.parent / "config.py"
if _root_config_path.exists():
    import importlib.util
    spec = importlib.util.spec_from_file_location("_octopussy_root_config", _root_config_path)
    _mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(_mod)
    for k, v in _mod.__dict__.items():
        if not k.startswith("_"):
            globals()[k] = v

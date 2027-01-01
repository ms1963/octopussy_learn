"""
Octopussy Extension and Plugin Architecture.

Enables developers to dynamically extend:
1. Built-in Tools (@tool)
2. Agent Skills (AgentSkills.io YAML / Python handlers)
3. Communication Channel Adapters (BaseChannelAdapter)
4. LLM Providers (BaseLLMProvider)

NO MODIFICATIONS to existing source code are needed:
Simply drop custom Python files into a plugins folder (e.g., `plugins/` or `custom_extensions/`)
or register them programmatically via `ExtensionManager`.

Design Patterns Applied:
- POSA Microkernel / Plug-in Architecture
- GoF Service Locator & Registry Pattern
- GoF Factory Method
"""

import os
import sys
import importlib.util
import logging
from typing import Dict, Any, List, Optional, Type

from octopussy.tools.base import BaseTool, tool
from octopussy.tools.registry import ToolRegistry
from octopussy.llm.base import BaseLLMProvider
from octopussy.channels.gateway import BaseChannelAdapter, ChannelGateway
from octopussy.skills.registry import SkillsRegistry

logger = logging.getLogger("octopussy.extensions")


class ExtensionManager:
    """
    Central orchestrator for discovering, loading, and managing zero-modification plugins.
    """

    def __init__(self, plugins_dir: Optional[str] = None):
        self.plugins_dir = plugins_dir or os.getenv("OCTOPUSSY_PLUGINS_DIR", "plugins")
        self.custom_tools: Dict[str, BaseTool] = {}
        self.custom_llm_providers: Dict[str, Type[BaseLLMProvider]] = {}
        self.custom_channel_adapters: Dict[str, BaseChannelAdapter] = {}
        self.custom_skill_paths: List[str] = []
        self.errors: List[str] = []
        self.loaded_files: List[str] = []

    def register_tool(self, tool_instance: BaseTool):
        """Programmatically register a custom tool."""
        self.custom_tools[tool_instance.name] = tool_instance
        logger.info(f"Registered custom tool: {tool_instance.name}")

    def register_llm_provider(self, name: str, provider_cls: Type[BaseLLMProvider]):
        """Programmatically register a custom LLM provider class."""
        self.custom_llm_providers[name.lower()] = provider_cls
        logger.info(f"Registered custom LLM provider: {name}")

    def register_channel_adapter(self, channel_name: str, adapter: BaseChannelAdapter):
        """Programmatically register a custom communication channel adapter."""
        self.custom_channel_adapters[channel_name.lower()] = adapter
        logger.info(f"Registered custom channel adapter: {channel_name}")

    def discover_and_load_plugins(self, target_dir: Optional[str] = None) -> Dict[str, int]:
        """
        Dynamically scan directory for .py plugin files and load exported components.
        A plugin file can export:
        - `octopussy_tools`: List[BaseTool]
        - `octopussy_providers`: Dict[str, Type[BaseLLMProvider]]
        - `octopussy_channels`: Dict[str, BaseChannelAdapter]
        """
        dir_to_scan = target_dir or self.plugins_dir
        summary = {"tools": 0, "providers": 0, "channels": 0}

        if not os.path.isdir(dir_to_scan):
            return summary  # no plugin folder: nothing to load (the folder is not created)

        for root, _, files in sorted(os.walk(dir_to_scan)):
            for file in sorted(files):
                if file.endswith(".py") and not file.startswith("__"):
                    filepath = os.path.join(root, file)
                    mod_name = f"octopussy_plugin_{os.path.splitext(file)[0]}"
                    try:
                        spec = importlib.util.spec_from_file_location(mod_name, filepath)
                        if spec and spec.loader:
                            module = importlib.util.module_from_spec(spec)
                            sys.modules[mod_name] = module
                            spec.loader.exec_module(module)
                            self.loaded_files.append(filepath)

                            # 1. Custom Tools export
                            if hasattr(module, "octopussy_tools"):
                                for t in getattr(module, "octopussy_tools"):
                                    if isinstance(t, BaseTool):
                                        self.register_tool(t)
                                        summary["tools"] += 1
                                    elif hasattr(t, "_tool_def"):
                                        t_def = getattr(t, "_tool_def")
                                        self.custom_tools[t_def.name] = t_def
                                        summary["tools"] += 1

                            # 2. Custom Providers export
                            if hasattr(module, "octopussy_providers"):
                                for name, cls_ in getattr(module, "octopussy_providers").items():
                                    if issubclass(cls_, BaseLLMProvider):
                                        self.register_llm_provider(name, cls_)
                                        summary["providers"] += 1

                            # 3. Custom Channels export
                            if hasattr(module, "octopussy_channels"):
                                for ch_name, adp in getattr(module, "octopussy_channels").items():
                                    if isinstance(adp, BaseChannelAdapter):
                                        self.register_channel_adapter(ch_name, adp)
                                        summary["channels"] += 1
                    except Exception as e:
                        self.errors.append(f"plugin {filepath}: {type(e).__name__}: {e}")
                        logger.error(f"Failed to load plugin {filepath}: {e}")

        return summary

    def apply_to_tool_registry(self, registry: ToolRegistry):
        """Inject all discovered tools into an active ToolRegistry."""
        for name, t in self.custom_tools.items():
            registry.register(t)

    def apply_to_channel_gateway(self, gateway: ChannelGateway):
        """Inject all discovered channel adapters into an active ChannelGateway."""
        for name, adapter in self.custom_channel_adapters.items():
            gateway.register_adapter(name, adapter)


# Global singleton instance for seamless zero-config access
global_extension_manager = ExtensionManager()

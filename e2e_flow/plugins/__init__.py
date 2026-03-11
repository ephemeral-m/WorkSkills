"""
Plugin system for e2e-flow framework.
Provides integration with external tools and services.
"""

from typing import Any, Dict, Optional, Type
from .base import BasePlugin, PluginResult
from .jenkins import JenkinsPlugin
from .kubernetes import KubernetesPlugin
from .git import GitPlugin
from .ssh import SSHPlugin

# Plugin registry
_PLUGINS: Dict[str, Type[BasePlugin]] = {
    "jenkins": JenkinsPlugin,
    "kubernetes": KubernetesPlugin,
    "git": GitPlugin,
    "ssh": SSHPlugin,
}


def register_plugin(name: str, plugin_class: Type[BasePlugin]) -> None:
    """Register a plugin class."""
    _PLUGINS[name] = plugin_class


def get_plugin(name: str, config, logger) -> Optional[BasePlugin]:
    """Get an instance of a plugin by name."""
    plugin_class = _PLUGINS.get(name)
    if plugin_class:
        return plugin_class(config, logger)
    return None


def list_plugins() -> list:
    """List available plugins."""
    return list(_PLUGINS.keys())


__all__ = [
    "BasePlugin",
    "PluginResult",
    "JenkinsPlugin",
    "KubernetesPlugin",
    "GitPlugin",
    "register_plugin",
    "get_plugin",
    "list_plugins",
]
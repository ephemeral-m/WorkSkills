"""
Base plugin class for e2e-flow framework.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Dict, Optional


@dataclass
class PluginResult:
    """Result from a plugin execution."""
    success: bool
    output: str = ""
    error: str = ""
    data: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "success": self.success,
            "output": self.output,
            "error": self.error,
            **self.data
        }


class BasePlugin(ABC):
    """Base class for all plugins."""

    name: str = "base"
    description: str = "Base plugin class"

    def __init__(self, config, logger):
        """
        Initialize plugin.

        Args:
            config: Configuration object
            logger: Logger instance
        """
        self.config = config
        self.logger = logger

    @abstractmethod
    def execute(self, **kwargs) -> Dict[str, Any]:
        """
        Execute the plugin action.

        Returns:
            Dictionary with success, output, error, and any additional data
        """
        pass

    def validate_params(self, required: list, params: Dict[str, Any]) -> Optional[str]:
        """
        Validate required parameters are present.

        Returns:
            Error message if validation fails, None otherwise
        """
        missing = [p for p in required if p not in params or params[p] is None]
        if missing:
            return f"Missing required parameters: {', '.join(missing)}"
        return None

    def log_execution(self, action: str, params: Dict[str, Any]) -> None:
        """Log plugin execution."""
        self.logger.info(f"[{self.name}] {action}")
        if self.logger.verbose >= 2:
            for key, value in params.items():
                # Mask sensitive values
                if any(s in key.lower() for s in ["password", "token", "secret", "key"]):
                    value = "***"
                self.logger.debug(f"  {key}: {value}")
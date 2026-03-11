"""
Configuration loader for e2e-flow framework.
Supports YAML and JSON configuration formats.
YAML support is optional - falls back to JSON if PyYAML is not installed.
"""

import os
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Union
from dataclasses import dataclass, field

# Try to import YAML, but make it optional
try:
    import yaml
    YAML_AVAILABLE = True
except ImportError:
    YAML_AVAILABLE = False


def _load_yaml_or_json(file_path: Path) -> Dict[str, Any]:
    """Load configuration from YAML or JSON file."""
    suffix = file_path.suffix.lower()

    with open(file_path, "r", encoding="utf-8") as f:
        if suffix in (".yaml", ".yml"):
            if not YAML_AVAILABLE:
                raise ImportError(
                    "PyYAML is not installed. Install it with: pip install pyyaml\n"
                    "Or use JSON format for configuration files."
                )
            return yaml.safe_load(f) or {}
        elif suffix == ".json":
            return json.load(f)
        else:
            # Try to detect format from content
            content = f.read()
            try:
                if YAML_AVAILABLE:
                    return yaml.safe_load(content) or {}
            except:
                pass
            return json.loads(content)


@dataclass
class ComponentConfig:
    """Component configuration."""
    name: str
    path: str
    build: str
    language: str
    artifacts: List[str] = field(default_factory=list)
    timeout: int = 600


@dataclass
class JenkinsConfig:
    """Jenkins configuration."""
    url: str
    credentials: str
    jobs: Dict[str, str] = field(default_factory=dict)


@dataclass
class KubernetesConfig:
    """Kubernetes configuration."""
    contexts: Dict[str, str] = field(default_factory=dict)
    namespaces: Dict[str, str] = field(default_factory=dict)


@dataclass
class EnvironmentConfig:
    """Environment configuration."""
    name: str
    k8s_context: str
    namespace: str
    variables: Dict[str, str] = field(default_factory=dict)


@dataclass
class StageStep:
    """Step configuration within a stage."""
    name: str
    description: str = ""
    commands: List[str] = field(default_factory=list)
    command: str = ""
    plugin: str = ""
    params: Dict[str, Any] = field(default_factory=dict)
    condition: str = ""
    timeout: int = 300
    retries: int = 0
    retry_interval: int = 30
    on_failure: str = "abort"
    artifacts: List[str] = field(default_factory=list)
    outputs: List[str] = field(default_factory=list)
    critical: bool = False


@dataclass
class StageConfig:
    """Stage configuration."""
    name: str
    description: str = ""
    steps: List[StageStep] = field(default_factory=list)
    parallel_groups: List[List[str]] = field(default_factory=list)
    rollback: Dict[str, Any] = field(default_factory=dict)


@dataclass
class PipelineConfig:
    """Pipeline configuration."""
    name: str
    description: str = ""
    stages: List[str] = field(default_factory=list)
    workflow: Dict[str, Any] = field(default_factory=dict)
    hooks: Dict[str, List[str]] = field(default_factory=dict)
    notifications: Dict[str, Any] = field(default_factory=dict)


@dataclass
class RemoteConfig:
    """Remote server configuration."""
    host: str = ""
    user: str = "root"
    password: str = ""
    remote_path: str = ""
    port: int = 22


@dataclass
class Config:
    """Main configuration class."""
    project: Dict[str, str] = field(default_factory=dict)
    components: Dict[str, ComponentConfig] = field(default_factory=dict)
    jenkins: Optional[JenkinsConfig] = None
    kubernetes: Optional[KubernetesConfig] = None
    environments: Dict[str, EnvironmentConfig] = field(default_factory=dict)
    stages: Dict[str, StageConfig] = field(default_factory=dict)
    pipelines: Dict[str, PipelineConfig] = field(default_factory=dict)
    variables: Dict[str, str] = field(default_factory=dict)
    remote: Optional[RemoteConfig] = None

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Config":
        """Create Config from dictionary."""
        config = cls()

        # Project info
        config.project = data.get("project", {})

        # Components
        for name, comp_data in data.get("components", {}).items():
            config.components[name] = ComponentConfig(
                name=name,
                path=comp_data.get("path", ""),
                build=comp_data.get("build", ""),
                language=comp_data.get("language", ""),
                artifacts=comp_data.get("artifacts", []),
                timeout=comp_data.get("timeout", 600)
            )

        # Jenkins
        jenkins_data = data.get("jenkins", {})
        if jenkins_data:
            config.jenkins = JenkinsConfig(
                url=jenkins_data.get("url", ""),
                credentials=jenkins_data.get("credentials", ""),
                jobs=jenkins_data.get("jobs", {})
            )

        # Kubernetes
        k8s_data = data.get("kubernetes", {})
        if k8s_data:
            config.kubernetes = KubernetesConfig(
                contexts=k8s_data.get("contexts", {}),
                namespaces=k8s_data.get("namespaces", {})
            )

        # Environments
        for name, env_data in data.get("environments", {}).items():
            config.environments[name] = EnvironmentConfig(
                name=name,
                k8s_context=env_data.get("k8s_context", ""),
                namespace=env_data.get("namespace", ""),
                variables=env_data.get("variables", {})
            )

        # Stages (loaded from separate files)
        config.stages = {}

        # Pipelines (loaded from separate files)
        config.pipelines = {}

        # Variables
        config.variables = data.get("variables", {})

        # Remote configuration
        remote_data = data.get("remote", {})
        if remote_data:
            config.remote = RemoteConfig(
                host=remote_data.get("host", ""),
                user=remote_data.get("user", "root"),
                password=remote_data.get("password", ""),
                remote_path=remote_data.get("remote_path", ""),
                port=remote_data.get("port", 22)
            )

        return config


class ConfigLoader:
    """Configuration loader supporting YAML and JSON formats."""

    DEFAULT_CONFIG_PATH = ".e2e-flow/config.yaml"
    DEFAULT_ENV_FILE = ".e2e-flow/.env"

    def __init__(self, config_path: Optional[str] = None, env_file: Optional[str] = None):
        self.config_path = Path(config_path or self.DEFAULT_CONFIG_PATH)
        self.env_file = Path(env_file or self.DEFAULT_ENV_FILE)
        self._env_vars: Dict[str, str] = {}

    def load(self) -> Config:
        """Load configuration from file."""
        # Load environment variables
        self._load_env_file()

        # Load main config
        if not self.config_path.exists():
            raise FileNotFoundError(f"Configuration file not found: {self.config_path}")

        config_data = self._load_config_file(self.config_path)

        # Expand environment variables in config
        config_data = self._expand_env_vars(config_data)

        # Create config object
        config = Config.from_dict(config_data)

        # Load stages
        config.stages = self._load_stages()

        # Load pipelines
        config.pipelines = self._load_pipelines()

        return config

    def _load_env_file(self) -> None:
        """Load environment variables from .env file."""
        if not self.env_file.exists():
            return

        with open(self.env_file, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                if "=" in line:
                    key, value = line.split("=", 1)
                    self._env_vars[key.strip()] = value.strip()

    def _load_config_file(self, path: Path) -> Dict[str, Any]:
        """Load configuration file (YAML or JSON)."""
        return _load_yaml_or_json(path)

    def _expand_env_vars(self, data: Any) -> Any:
        """Expand environment variables in configuration data."""
        if isinstance(data, str):
            # Replace ${VAR} or ${VAR:-default} patterns
            def replace_var(match):
                var_expr = match.group(1)
                if ":-" in var_expr:
                    var_name, default = var_expr.split(":-", 1)
                else:
                    var_name = var_expr
                    default = ""

                # Check env file first, then system env
                value = self._env_vars.get(var_name, os.environ.get(var_name, default))
                return value

            return re.sub(r"\$\{([^}]+)\}", replace_var, data)
        elif isinstance(data, dict):
            return {k: self._expand_env_vars(v) for k, v in data.items()}
        elif isinstance(data, list):
            return [self._expand_env_vars(item) for item in data]
        else:
            return data

    def _load_stages(self) -> Dict[str, StageConfig]:
        """Load stage configurations from stages/ directory."""
        stages: Dict[str, StageConfig] = {}
        stages_dir = self.config_path.parent / "stages"

        if not stages_dir.exists():
            return stages

        for stage_file in stages_dir.iterdir():
            if stage_file.suffix.lower() not in (".yaml", ".yml", ".json"):
                continue

            stage_name = stage_file.stem
            stage_data = self._load_config_file(stage_file)

            steps = []
            for step_data in stage_data.get("steps", []):
                steps.append(StageStep(
                    name=step_data.get("name", ""),
                    description=step_data.get("description", ""),
                    commands=step_data.get("commands", []),
                    command=step_data.get("command", ""),
                    plugin=step_data.get("plugin", ""),
                    params=step_data.get("params", {}),
                    condition=step_data.get("condition", ""),
                    timeout=step_data.get("timeout", 300),
                    retries=step_data.get("retries", 0),
                    retry_interval=step_data.get("retry_interval", 30),
                    on_failure=step_data.get("on_failure", "abort"),
                    artifacts=step_data.get("artifacts", []),
                    outputs=step_data.get("outputs", []),
                    critical=step_data.get("critical", False)
                ))

            stages[stage_name] = StageConfig(
                name=stage_name,
                description=stage_data.get("description", ""),
                steps=steps,
                parallel_groups=stage_data.get("parallel_groups", []),
                rollback=stage_data.get("rollback", {})
            )

        return stages

    def _load_pipelines(self) -> Dict[str, PipelineConfig]:
        """Load pipeline configurations from pipelines/ directory."""
        pipelines: Dict[str, PipelineConfig] = {}
        pipelines_dir = self.config_path.parent / "pipelines"

        if not pipelines_dir.exists():
            return pipelines

        for pipeline_file in pipelines_dir.iterdir():
            if pipeline_file.suffix.lower() not in (".yaml", ".yml", ".json"):
                continue

            pipeline_name = pipeline_file.stem
            pipeline_data = self._load_config_file(pipeline_file)

            pipelines[pipeline_name] = PipelineConfig(
                name=pipeline_data.get("name", pipeline_name),
                description=pipeline_data.get("description", ""),
                stages=pipeline_data.get("stages", []),
                workflow=pipeline_data.get("workflow", {}),
                hooks=pipeline_data.get("hooks", {}),
                notifications=pipeline_data.get("notifications", {})
            )

        return pipelines

    @staticmethod
    def load_config(config_path: str, env_file: Optional[str] = None) -> Config:
        """Static method to load configuration."""
        loader = ConfigLoader(config_path, env_file)
        return loader.load()


def is_yaml_available() -> bool:
    """Check if YAML support is available."""
    return YAML_AVAILABLE
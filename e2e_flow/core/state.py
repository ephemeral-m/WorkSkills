"""
State management for e2e-flow framework.
Tracks execution state, build history, and deployment information.
"""

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional
from dataclasses import dataclass, field, asdict
import threading


@dataclass
class BuildInfo:
    """Build information."""
    build_id: str
    timestamp: str
    branch: str
    commit: str
    success: bool
    duration: float
    artifacts: List[str] = field(default_factory=list)
    error: str = ""


@dataclass
class DeploymentInfo:
    """Deployment information."""
    environment: str
    build_id: str
    timestamp: str
    success: bool
    version: str
    revision: str
    error: str = ""


@dataclass
class TestResult:
    """Test result information."""
    test_type: str
    timestamp: str
    passed: int
    failed: int
    skipped: int
    duration: float
    coverage: float = 0.0


@dataclass
class State:
    """Execution state."""
    current_branch: str = ""
    last_sync: str = ""
    last_build: Optional[BuildInfo] = None
    deployments: Dict[str, DeploymentInfo] = field(default_factory=dict)
    test_results: List[TestResult] = field(default_factory=list)
    current_stage: str = ""
    current_step: str = ""
    pipeline_status: str = "idle"  # idle, running, success, failed
    error_message: str = ""
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return asdict(self)


class StateManager:
    """Manages execution state persistence."""

    STATE_FILE = "state.json"

    def __init__(self, config_dir: str = ".e2e-flow"):
        self.config_dir = Path(config_dir)
        self.state_file = self.config_dir / self.STATE_FILE
        self._lock = threading.Lock()
        self._state: Optional[State] = None

    def load(self) -> State:
        """Load state from file."""
        with self._lock:
            if self._state is not None:
                return self._state

            if self.state_file.exists():
                try:
                    with open(self.state_file, "r", encoding="utf-8") as f:
                        data = json.load(f)
                    self._state = self._dict_to_state(data)
                except (json.JSONDecodeError, KeyError):
                    self._state = State()
            else:
                self._state = State()

            return self._state

    def save(self, state: State) -> None:
        """Save state to file."""
        with self._lock:
            self._state = state
            self._ensure_dir()
            with open(self.state_file, "w", encoding="utf-8") as f:
                json.dump(asdict(state), f, indent=2, ensure_ascii=False)

    def update(self, **kwargs) -> State:
        """Update state fields."""
        state = self.load()

        for key, value in kwargs.items():
            if hasattr(state, key):
                setattr(state, key, value)

        self.save(state)
        return state

    def set_stage(self, stage: str, step: str = "") -> None:
        """Set current stage and step."""
        self.update(current_stage=stage, current_step=step, pipeline_status="running")

    def set_build_info(self, build_info: BuildInfo) -> None:
        """Update last build information."""
        state = self.load()
        state.last_build = build_info
        self.save(state)

    def set_deployment_info(self, env: str, deployment_info: DeploymentInfo) -> None:
        """Update deployment information for an environment."""
        state = self.load()
        state.deployments[env] = deployment_info
        self.save(state)

    def add_test_result(self, result: TestResult) -> None:
        """Add a test result."""
        state = self.load()
        state.test_results.append(result)
        # Keep only last 50 test results
        if len(state.test_results) > 50:
            state.test_results = state.test_results[-50:]
        self.save(state)

    def mark_success(self) -> None:
        """Mark pipeline as successful."""
        self.update(pipeline_status="success", error_message="", current_stage="", current_step="")

    def mark_failed(self, error: str, stage: str = "", step: str = "") -> None:
        """Mark pipeline as failed."""
        self.update(
            pipeline_status="failed",
            error_message=error,
            current_stage=stage,
            current_step=step
        )

    def reset(self) -> State:
        """Reset state to initial values."""
        self._state = State()
        self.save(self._state)
        return self._state

    def to_dict(self) -> Dict[str, Any]:
        """Get state as dictionary."""
        return asdict(self.load())

    def _ensure_dir(self) -> None:
        """Ensure state directory exists."""
        self.config_dir.mkdir(parents=True, exist_ok=True)

    def _dict_to_state(self, data: Dict[str, Any]) -> State:
        """Convert dictionary to State object."""
        state = State()

        state.current_branch = data.get("current_branch", "")
        state.last_sync = data.get("last_sync", "")
        state.pipeline_status = data.get("pipeline_status", "idle")
        state.current_stage = data.get("current_stage", "")
        state.current_step = data.get("current_step", "")
        state.error_message = data.get("error_message", "")
        state.metadata = data.get("metadata", {})

        # Build info
        if data.get("last_build"):
            state.last_build = BuildInfo(**data["last_build"])

        # Deployments
        for env, dep_data in data.get("deployments", {}).items():
            state.deployments[env] = DeploymentInfo(**dep_data)

        # Test results
        for result_data in data.get("test_results", []):
            state.test_results.append(TestResult(**result_data))

        return state
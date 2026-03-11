"""
Step and stage execution results.
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional
from datetime import datetime


@dataclass
class StepResult:
    """Result of a step execution."""
    name: str
    success: bool
    output: str = ""
    error: str = ""
    duration: float = 0.0
    artifacts: List[str] = field(default_factory=list)
    outputs: Dict[str, Any] = field(default_factory=dict)
    skipped: bool = False

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "name": self.name,
            "success": self.success,
            "output": self.output,
            "error": self.error,
            "duration": self.duration,
            "artifacts": self.artifacts,
            "outputs": self.outputs,
            "skipped": self.skipped,
        }


@dataclass
class StageResult:
    """Result of a stage execution."""
    name: str
    success: bool
    steps: List[StepResult] = field(default_factory=list)
    duration: float = 0.0
    error: str = ""
    failed_step: str = ""

    @property
    def artifacts(self) -> List[str]:
        """Get all artifacts from steps."""
        artifacts = []
        for step in self.steps:
            artifacts.extend(step.artifacts)
        return artifacts

    @property
    def summary(self) -> str:
        """Get summary of the stage result."""
        passed = sum(1 for s in self.steps if s.success and not s.skipped)
        failed = sum(1 for s in self.steps if not s.success and not s.skipped)
        skipped = sum(1 for s in self.steps if s.skipped)
        return f"Passed: {passed}, Failed: {failed}, Skipped: {skipped}"

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "name": self.name,
            "success": self.success,
            "steps": [s.to_dict() for s in self.steps],
            "duration": self.duration,
            "error": self.error,
            "failed_step": self.failed_step,
            "artifacts": self.artifacts,
            "summary": self.summary,
        }


@dataclass
class PipelineResult:
    """Result of a pipeline execution."""
    name: str
    success: bool
    stages: List[StageResult] = field(default_factory=list)
    duration: float = 0.0
    error: str = ""
    failed_stage: str = ""

    @property
    def summary(self) -> Dict[str, Any]:
        """Get summary of the pipeline result."""
        return {
            "name": self.name,
            "success": self.success,
            "duration": self.duration,
            "stages": len(self.stages),
            "passed_stages": sum(1 for s in self.stages if s.success),
            "failed_stage": self.failed_stage,
            "error": self.error,
        }

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            **self.summary,
            "stages": [s.to_dict() for s in self.stages],
        }
"""
Flow execution engine for e2e-flow framework.
Orchestrates pipeline and stage execution.
"""

import time
import concurrent.futures
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional

from .config import Config, StageConfig, StageStep, PipelineConfig
from .executor import StepResult, StageResult, PipelineResult
from .state import StateManager, BuildInfo, DeploymentInfo, TestResult
from ..utils.logger import Logger
from ..utils.shell import ShellExecutor
from ..plugins import get_plugin


class FlowEngine:
    """Main flow execution engine."""

    def __init__(self, config: Config, logger: Optional[Logger] = None):
        self.config = config
        self.logger = logger or Logger()
        self.state_manager = StateManager(str(config.project.get("config_dir", ".e2e-flow")))
        self.shell = ShellExecutor(logger=self.logger)
        self._hooks: Dict[str, List[Callable]] = {
            "before_stage": [],
            "after_stage": [],
            "before_step": [],
            "after_step": [],
            "on_failure": [],
            "on_success": [],
        }

    def register_hook(self, hook_type: str, callback: Callable) -> None:
        """Register a hook callback."""
        if hook_type in self._hooks:
            self._hooks[hook_type].append(callback)

    def run_stage(self, stage_name: str, **kwargs) -> StageResult:
        """Execute a single stage."""
        if stage_name not in self.config.stages:
            self.logger.error(f"Stage not found: {stage_name}")
            return StageResult(
                name=stage_name,
                success=False,
                error=f"Stage not found: {stage_name}"
            )

        stage_config = self.config.stages[stage_name]
        executor = StageExecutor(
            config=self.config,
            stage=stage_config,
            logger=self.logger,
            shell=self.shell,
            state_manager=self.state_manager
        )

        # Execute before_stage hooks
        self._execute_hooks("before_stage", stage_name=stage_name)

        # Update state
        self.state_manager.set_stage(stage_name)

        try:
            result = executor.run(**kwargs)

            # Execute after_stage hooks
            self._execute_hooks("after_stage", stage_name=stage_name, result=result)

            if result.success:
                self._execute_hooks("on_success", stage_name=stage_name, result=result)
            else:
                self._execute_hooks("on_failure", stage_name=stage_name, error=result.error)

            return result

        except Exception as e:
            self.logger.exception(f"Stage execution failed: {stage_name}")
            error_msg = str(e)
            self._execute_hooks("on_failure", stage_name=stage_name, error=error_msg)
            return StageResult(
                name=stage_name,
                success=False,
                error=error_msg
            )

    def run_pipeline(
        self,
        pipeline_name: str,
        dry_run: bool = False,
        from_stage: Optional[str] = None,
        to_stage: Optional[str] = None
    ) -> PipelineResult:
        """Execute a complete pipeline."""
        if pipeline_name not in self.config.pipelines:
            self.logger.error(f"Pipeline not found: {pipeline_name}")
            return PipelineResult(
                name=pipeline_name,
                success=False,
                error=f"Pipeline not found: {pipeline_name}"
            )

        pipeline_config = self.config.pipelines[pipeline_name]
        stages = pipeline_config.stages

        # Handle from_stage and to_stage
        if from_stage:
            try:
                start_idx = stages.index(from_stage)
                stages = stages[start_idx:]
            except ValueError:
                self.logger.warning(f"from_stage '{from_stage}' not found in pipeline")

        if to_stage:
            try:
                end_idx = stages.index(to_stage) + 1
                stages = stages[:end_idx]
            except ValueError:
                self.logger.warning(f"to_stage '{to_stage}' not found in pipeline")

        pipeline_result = PipelineResult(name=pipeline_name, success=True)
        start_time = time.time()

        self.logger.header(f"Starting pipeline: {pipeline_name}")

        for stage_name in stages:
            self.logger.info(f"Stage: {stage_name}")

            if dry_run:
                self.logger.info(f"[DRY-RUN] Would execute: {stage_name}")
                pipeline_result.stages.append(StageResult(
                    name=stage_name,
                    success=True,
                    error="[DRY-RUN] Skipped"
                ))
                continue

            result = self.run_stage(stage_name)
            pipeline_result.stages.append(result)

            if not result.success:
                pipeline_result.success = False
                pipeline_result.failed_stage = stage_name
                pipeline_result.error = result.error
                self.state_manager.mark_failed(result.error, stage_name)
                break

        pipeline_result.duration = time.time() - start_time

        if pipeline_result.success:
            self.state_manager.mark_success()
            self.logger.success(f"Pipeline completed: {pipeline_name}")
        else:
            self.logger.error(f"Pipeline failed at stage: {pipeline_result.failed_stage}")

        return pipeline_result

    def rollback(self, environment: str, revision: Optional[str] = None) -> StageResult:
        """Rollback deployment for an environment."""
        self.logger.info(f"Starting rollback for: {environment}")

        # Check if rollback is configured in deploy stage
        if "deploy" not in self.config.stages:
            return StageResult(
                name="rollback",
                success=False,
                error="Deploy stage not configured"
            )

        deploy_config = self.config.stages["deploy"]
        rollback_config = deploy_config.rollback

        if not rollback_config.get("enabled", False):
            return StageResult(
                name="rollback",
                success=False,
                error="Rollback not enabled for deploy stage"
            )

        # Get Kubernetes plugin
        k8s_plugin = get_plugin("kubernetes", self.config, self.logger)

        if not k8s_plugin:
            return StageResult(
                name="rollback",
                success=False,
                error="Kubernetes plugin not available"
            )

        # Execute rollback
        env_config = self.config.environments.get(environment)
        if not env_config:
            return StageResult(
                name="rollback",
                success=False,
                error=f"Environment not found: {environment}"
            )

        try:
            result = k8s_plugin.rollback(
                context=env_config.k8s_context,
                namespace=env_config.namespace,
                revision=revision
            )

            if result.get("success"):
                self.logger.success(f"Rollback completed for: {environment}")
                return StageResult(name="rollback", success=True, output=result.get("message", ""))
            else:
                return StageResult(
                    name="rollback",
                    success=False,
                    error=result.get("error", "Rollback failed")
                )

        except Exception as e:
            self.logger.exception("Rollback failed")
            return StageResult(name="rollback", success=False, error=str(e))

    def get_status(self) -> Dict[str, Any]:
        """Get current status."""
        return self.state_manager.to_dict()

    def _execute_hooks(self, hook_type: str, **kwargs) -> None:
        """Execute registered hooks."""
        for callback in self._hooks.get(hook_type, []):
            try:
                callback(**kwargs)
            except Exception as e:
                self.logger.warning(f"Hook execution failed: {e}")


class StageExecutor:
    """Executes a single stage with its steps."""

    def __init__(
        self,
        config: Config,
        stage: StageConfig,
        logger: Logger,
        shell: ShellExecutor,
        state_manager: StateManager
    ):
        self.config = config
        self.stage = stage
        self.logger = logger
        self.shell = shell
        self.state_manager = state_manager

    def run(self, step_name: Optional[str] = None, **kwargs) -> StageResult:
        """Execute the stage."""
        result = StageResult(name=self.stage.name, success=True)
        start_time = time.time()

        self.logger.header(f"Stage: {self.stage.name}")
        self.logger.info(self.stage.description)

        steps_to_run = self.stage.steps

        # Filter to specific step if requested
        if step_name:
            steps_to_run = [s for s in steps_to_run if s.name == step_name]
            if not steps_to_run:
                result.success = False
                result.error = f"Step not found: {step_name}"
                return result

        # Handle parallel groups
        if self.stage.parallel_groups:
            result = self._run_with_parallel(steps_to_run, result, **kwargs)
        else:
            result = self._run_sequential(steps_to_run, result, **kwargs)

        result.duration = time.time() - start_time
        return result

    def _run_sequential(
        self,
        steps: List[StageStep],
        result: StageResult,
        **kwargs
    ) -> StageResult:
        """Run steps sequentially."""
        for step in steps:
            self.state_manager.update(current_step=step.name)

            step_result = self._run_step(step, **kwargs)
            result.steps.append(step_result)

            if not step_result.success and not step_result.skipped:
                if step.on_failure == "abort" or step.critical:
                    result.success = False
                    result.error = step_result.error
                    result.failed_step = step.name
                    break

        return result

    def _run_with_parallel(
        self,
        steps: List[StageStep],
        result: StageResult,
        **kwargs
    ) -> StageResult:
        """Run steps with parallel groups."""
        # Build a map of step name to step config
        step_map = {s.name: s for s in steps}

        # Track which steps have been executed
        executed = set()
        all_success = True

        # First run any steps not in parallel groups sequentially
        parallel_step_names = set()
        for group in self.stage.parallel_groups:
            parallel_step_names.update(group)

        for step in steps:
            if step.name not in parallel_step_names:
                step_result = self._run_step(step, **kwargs)
                result.steps.append(step_result)
                executed.add(step.name)

                if not step_result.success and not step_result.skipped:
                    all_success = False
                    if step.critical:
                        result.success = False
                        result.error = step_result.error
                        result.failed_step = step.name
                        return result

        # Run parallel groups
        for group in self.stage.parallel_groups:
            group_steps = [step_map[name] for name in group if name in step_map]

            with concurrent.futures.ThreadPoolExecutor(max_workers=len(group_steps)) as executor:
                futures = {
                    executor.submit(self._run_step, step, **kwargs): step
                    for step in group_steps
                }

                for future in concurrent.futures.as_completed(futures):
                    step = futures[future]
                    try:
                        step_result = future.result()
                        result.steps.append(step_result)
                        executed.add(step.name)

                        if not step_result.success and not step_result.skipped:
                            all_success = False
                            if step.critical:
                                result.success = False
                                result.error = step_result.error
                                result.failed_step = step.name
                    except Exception as e:
                        self.logger.error(f"Parallel step {step.name} raised exception: {e}")
                        result.steps.append(StepResult(
                            name=step.name,
                            success=False,
                            error=str(e)
                        ))
                        all_success = False

        if all_success:
            result.success = True

        return result

    def _run_step(self, step: StageStep, **kwargs) -> StepResult:
        """Execute a single step."""
        self.logger.step(step.name, step.description)

        # Check condition
        if step.condition:
            condition_result = self._evaluate_condition(step.condition, **kwargs)
            if not condition_result:
                self.logger.info(f"Skipping step (condition not met): {step.name}")
                return StepResult(name=step.name, success=True, skipped=True)

        start_time = time.time()
        step_result = StepResult(name=step.name, success=True)

        try:
            # Execute based on step type
            if step.plugin:
                # Use a plugin
                plugin_result = self._run_plugin_step(step, **kwargs)
                step_result.success = plugin_result.get("success", False)
                step_result.output = plugin_result.get("output", "")
                step_result.error = plugin_result.get("error", "")
                step_result.outputs = plugin_result.get("outputs", {})

            elif step.commands or step.command:
                # Execute shell commands
                shell_result = self._run_command_step(step, **kwargs)
                step_result.success = shell_result["success"]
                step_result.output = shell_result["output"]
                step_result.error = shell_result["error"]

            else:
                self.logger.warning(f"No commands or plugin defined for step: {step.name}")
                step_result.success = True
                step_result.skipped = True

            step_result.duration = time.time() - start_time

            if step_result.success:
                self.logger.success(f"Step completed: {step.name} ({step_result.duration:.2f}s)")
            else:
                self.logger.error(f"Step failed: {step.name} - {step_result.error}")

        except Exception as e:
            self.logger.exception(f"Step execution failed: {step.name}")
            step_result.success = False
            step_result.error = str(e)
            step_result.duration = time.time() - start_time

        return step_result

    def _run_command_step(self, step: StageStep, **kwargs) -> Dict[str, Any]:
        """Run shell command step."""
        commands = step.commands if step.commands else [step.command]
        combined_output = []
        combined_error = []

        for cmd in commands:
            # Interpolate variables in command
            cmd = self._interpolate_command(cmd, **kwargs)

            result = self.shell.run(
                cmd,
                timeout=step.timeout,
                retries=step.retries,
                retry_interval=step.retry_interval
            )

            if result["output"]:
                combined_output.append(result["output"])
            if result["error"]:
                combined_error.append(result["error"])

            if not result["success"]:
                # Retry logic handled by shell executor
                return {
                    "success": False,
                    "output": "\n".join(combined_output),
                    "error": "\n".join(combined_error) or result.get("error", "Command failed")
                }

        return {
            "success": True,
            "output": "\n".join(combined_output),
            "error": ""
        }

    def _run_plugin_step(self, step: StageStep, **kwargs) -> Dict[str, Any]:
        """Run plugin-based step."""
        plugin = get_plugin(step.plugin, self.config, self.logger)

        if not plugin:
            return {
                "success": False,
                "error": f"Plugin not found: {step.plugin}"
            }

        # Merge step params with kwargs
        params = {**step.params, **kwargs}

        try:
            return plugin.execute(**params)
        except Exception as e:
            return {
                "success": False,
                "error": str(e)
            }

    def _evaluate_condition(self, condition: str, **kwargs) -> bool:
        """Evaluate a condition expression."""
        # Simple condition evaluation
        # Supports: ${VAR:-default} == value, ${VAR:-default} != value
        import re

        # Replace environment variable references
        def replace_var(match):
            var_expr = match.group(1)
            if ":-" in var_expr:
                var_name, default = var_expr.split(":-", 1)
            else:
                var_name = var_expr
                default = ""

            # Check kwargs first, then config variables, then environment
            import os
            value = kwargs.get(var_name)
            if value is None:
                value = self.config.variables.get(var_name)
            if value is None:
                value = os.environ.get(var_name, default)
            return str(value)

        condition = re.sub(r"\$\{([^}]+)\}", replace_var, condition)

        # Evaluate boolean
        condition = condition.strip().lower()
        if condition in ("true", "yes", "1"):
            return True
        if condition in ("false", "no", "0"):
            return False

        # Try to evaluate comparison
        try:
            return bool(eval(condition))
        except:
            return bool(condition)

    def _interpolate_command(self, command: str, **kwargs) -> str:
        """Interpolate variables in command string."""
        import re

        def replace_var(match):
            var_expr = match.group(1)
            if ":-" in var_expr:
                var_name, default = var_expr.split(":-", 1)
            else:
                var_name = var_expr
                default = ""

            # Check kwargs first
            import os
            value = kwargs.get(var_name)
            if value is None:
                value = self.config.variables.get(var_name)
            if value is None:
                value = os.environ.get(var_name, default)
            return str(value)

        return re.sub(r"\$\{([^}]+)\}", replace_var, command)
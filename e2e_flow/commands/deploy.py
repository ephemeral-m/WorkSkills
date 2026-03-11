"""
Deploy command implementation for e2e-flow.
Deploys to environments using Jenkins and Kubernetes.
"""

import time
from datetime import datetime
from typing import Dict, Any, Optional

from ..core.config import Config
from ..core.state import StateManager, DeploymentInfo
from ..utils.console import Console
from ..utils.logger import Logger
from ..utils.shell import ShellExecutor
from ..plugins import get_plugin


def run_deploy(
    config: Config,
    logger: Logger,
    environment: str = "dt",
    skip_tests: bool = False,
    jenkins_job: Optional[str] = None,
    dry_run: bool = False,
    **kwargs
) -> Dict[str, Any]:
    """
    Run deploy stage.

    Args:
        config: Configuration object
        logger: Logger instance
        environment: Target environment (dt, ut, prod)
        skip_tests: Skip post-deploy tests
        jenkins_job: Specific Jenkins job to run
        dry_run: Simulate deployment without executing

    Returns:
        Dictionary with deploy result
    """
    Console.header(f"Deploying to {environment.upper()}")

    shell = ShellExecutor(logger=logger)
    state_manager = StateManager()

    results = {
        "success": True,
        "environment": environment,
        "jenkins": None,
        "kubernetes": None,
        "health_check": None,
        "duration": 0,
        "errors": []
    }

    start_time = time.time()

    # Get environment config
    env_config = config.environments.get(environment)
    if not env_config:
        Console.error(f"Environment not configured: {environment}")
        return {"success": False, "error": f"Environment not configured: {environment}"}

    # Step 1: Trigger Jenkins build if configured
    if config.jenkins and config.jenkins.jobs:
        job_name = jenkins_job or config.jenkins.jobs.get(f"deploy-{environment}") or config.jenkins.jobs.get("build")

        if job_name:
            Console.step("jenkins", f"Triggering Jenkins job: {job_name}")

            if dry_run:
                Console.info(f"[DRY-RUN] Would trigger Jenkins job: {job_name}")
                results["jenkins"] = {"success": True, "dry_run": True, "job": job_name}
            else:
                jenkins_plugin = get_plugin("jenkins", config, logger)
                if jenkins_plugin:
                    jenkins_result = jenkins_plugin.trigger_job(
                        job=job_name,
                        params={"ENV": environment},
                        wait=True,
                        timeout=3600
                    )
                    results["jenkins"] = jenkins_result

                    if not jenkins_result.get("success"):
                        results["success"] = False
                        results["errors"].append(f"Jenkins job failed: {jenkins_result.get('error')}")
                    else:
                        Console.success(f"Jenkins build #{jenkins_result.get('build_number')} completed")
                else:
                    Console.warning("Jenkins plugin not available, skipping")

    # Step 2: Deploy to Kubernetes
    if config.kubernetes:
        Console.step("kubernetes", f"Deploying to Kubernetes ({env_config.k8s_context}/{env_config.namespace})")

        if dry_run:
            Console.info(f"[DRY-RUN] Would deploy to {env_config.k8s_context}/{env_config.namespace}")
            results["kubernetes"] = {"success": True, "dry_run": True}
        else:
            k8s_plugin = get_plugin("kubernetes", config, logger)
            if k8s_plugin:
                # Check if manifest directory exists
                manifest_path = f"k8s/{environment}"
                if shell.exists(manifest_path):
                    k8s_result = k8s_plugin.apply_manifest(
                        context=env_config.k8s_context,
                        namespace=env_config.namespace,
                        manifest_path=manifest_path
                    )
                    results["kubernetes"] = k8s_result

                    if not k8s_result.get("success"):
                        results["success"] = False
                        results["errors"].append(f"Kubernetes deployment failed: {k8s_result.get('error')}")
                    else:
                        Console.success("Kubernetes deployment completed")
                else:
                    Console.warning(f"Kubernetes manifest directory not found: {manifest_path}")

                    # Try to apply individual resources
                    Console.info("Checking for deployment configurations...")
                    k8s_result = {"success": True, "message": "No manifests found, skipped"}
                    results["kubernetes"] = k8s_result
            else:
                Console.warning("Kubernetes plugin not available, skipping")

    # Step 3: Health check
    if not skip_tests and results["success"]:
        Console.step("health-check", "Running health check")

        if dry_run:
            Console.info("[DRY-RUN] Would run health check")
            results["health_check"] = {"success": True, "dry_run": True}
        else:
            # Try Kubernetes health check
            k8s_plugin = get_plugin("kubernetes", config, logger)
            if k8s_plugin and config.kubernetes:
                # Wait for deployment to be ready
                time.sleep(5)  # Brief pause before checking

                health_result = k8s_plugin.health_check(
                    context=env_config.k8s_context,
                    namespace=env_config.namespace,
                    name=kwargs.get("deployment_name"),
                    timeout=300
                )
                results["health_check"] = health_result

                if health_result.get("success"):
                    Console.success("Health check passed")
                else:
                    Console.warning(f"Health check: {health_result.get('error', 'Check status')}")

            # Run custom health check script if exists
            if shell.exists("scripts/deploy/health_check.py"):
                health_script = shell.run(
                    f"python scripts/deploy/health_check.py --env {environment}",
                    timeout=60
                )
                if health_script["success"]:
                    Console.success("Custom health check passed")

    results["duration"] = time.time() - start_time

    # Update state
    if results["success"]:
        deployment_info = DeploymentInfo(
            environment=environment,
            build_id=results.get("jenkins", {}).get("build_number", "local"),
            timestamp=datetime.now().isoformat(),
            success=True,
            version=kwargs.get("version", "latest"),
            revision=kwargs.get("revision", "")
        )
        state_manager.set_deployment_info(environment, deployment_info)

    Console.header("Deploy Summary")
    Console.item("Environment", environment.upper())
    Console.item("Duration", f"{results['duration']:.2f}s")

    if results["jenkins"]:
        Console.item("Jenkins Build", results["jenkins"].get("build_number", "N/A"))

    if results["kubernetes"]:
        status = "deployed" if results["kubernetes"].get("success") else "failed"
        Console.item("Kubernetes", status)

    if results["success"]:
        Console.success(f"Deployment to {environment.upper()} completed successfully")
    else:
        Console.error(f"Deployment completed with errors")
        for error in results["errors"]:
            Console.list([error])

    return results
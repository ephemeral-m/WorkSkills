"""
Build command implementation for e2e-flow.
Builds project components on remote server via SSH.
"""

import os
import time
import concurrent.futures
from datetime import datetime
from typing import Dict, Any, List, Optional

from ..core.config import Config, ComponentConfig
from ..core.state import StateManager, BuildInfo
from ..utils.console import Console
from ..utils.logger import Logger
from ..plugins.ssh import SSHPlugin


def run_build(
    config: Config,
    logger: Logger,
    component: str = "all",
    parallel: bool = False,
    clean: bool = False,
    output: Optional[str] = None,
    **kwargs
) -> Dict[str, Any]:
    """
    Run build on remote server using SSH.

    Args:
        config: Configuration object
        logger: Logger instance
        component: Component to build (all, or specific component name)
        parallel: Build components in parallel
        clean: Clean before building
        output: Output directory for artifacts (remote path)

    Returns:
        Dictionary with build result
    """
    # Get remote server info from config or kwargs
    host = kwargs.get("remote_host")
    user = kwargs.get("remote_user", "root")
    password = kwargs.get("remote_password")
    rpath = kwargs.get("remote_path", "/home/test/skills")

    # Read from config.remote if available
    if config.remote:
        host = host or config.remote.host
        user = config.remote.user or user
        password = password or config.remote.password
        rpath = config.remote.remote_path or rpath

    if not host:
        Console.error("Remote server address not configured")
        Console.info("Set remote config in .e2e-flow/config.json or use --host option")
        return {"success": False, "error": "Remote server address not configured"}

    Console.header(f"Building {component} on {host}")

    ssh = SSHPlugin(config, logger)
    state_manager = StateManager()

    results = {
        "success": True,
        "host": host,
        "remote_path": rpath,
        "components": {},
        "artifacts": [],
        "duration": 0,
        "errors": []
    }

    start_time = time.time()

    # Determine which components to build
    if component == "all":
        components_to_build = list(config.components.keys())
    else:
        if component not in config.components:
            Console.error(f"Unknown component: {component}")
            return {"success": False, "error": f"Unknown component: {component}"}
        components_to_build = [component]

    Console.info(f"Components to build: {', '.join(components_to_build)}")

    # Build function for a single component
    def build_component(comp_name: str) -> Dict[str, Any]:
        comp_config = config.components[comp_name]
        Console.step(comp_name, f"Building {comp_name} ({comp_config.language})")

        comp_start = time.time()
        comp_result = {
            "name": comp_name,
            "success": True,
            "artifacts": [],
            "duration": 0,
            "error": None
        }

        # Remote component path
        remote_comp_path = f"{rpath}/{os.path.basename(comp_config.path)}"

        # Build command
        build_cmd = comp_config.build

        # Add clean if requested
        if clean:
            if comp_config.language in ["c", "c++", "c/lua"]:
                build_cmd = f"make clean && {build_cmd}"
            elif comp_config.language == "java":
                build_cmd = build_cmd.replace("package", "clean package")

        Console.info(f"Executing: cd {remote_comp_path} && {build_cmd}")

        # Execute build on remote
        build_result = ssh.remote_exec(
            host=host,
            user=user,
            password=password,
            command=f"cd {remote_comp_path} && {build_cmd}",
            timeout=comp_config.timeout
        )

        comp_result["duration"] = time.time() - comp_start

        if build_result["success"]:
            Console.success(f"{comp_name} completed in {comp_result['duration']:.2f}s")

            # Show build output
            if build_result.get("output"):
                for line in build_result["output"].strip().split("\n")[:5]:
                    Console.info(f"  {line}")
                if len(build_result["output"].split("\n")) > 5:
                    Console.info(f"  ... ({len(build_result['output'].split(chr(10))) - 5} more lines)")

            # Verify artifacts on remote
            artifacts_result = ssh.remote_exec(
                host=host,
                user=user,
                password=password,
                command=f"ls -la {remote_comp_path}/"
            )
            if artifacts_result["success"]:
                comp_result["artifacts"] = [f"{remote_comp_path}/{a}" for a in comp_config.artifacts]
                results["artifacts"].extend(comp_result["artifacts"])
        else:
            Console.error(f"{comp_name} failed")
            if build_result.get("error"):
                Console.error(f"Error: {build_result['error'][:500]}")
            if build_result.get("output"):
                Console.error(f"Output: {build_result['output'][:500]}")
            comp_result["success"] = False
            comp_result["error"] = build_result.get("error", "Build failed")
            results["errors"].append(f"{comp_name}: {comp_result['error']}")

        return comp_result

    # Execute builds
    if parallel and len(components_to_build) > 1:
        Console.info("Building components in parallel...")
        with concurrent.futures.ThreadPoolExecutor(max_workers=len(components_to_build)) as executor:
            futures = {executor.submit(build_component, comp): comp for comp in components_to_build}
            for future in concurrent.futures.as_completed(futures):
                comp_name = futures[future]
                try:
                    comp_result = future.result()
                    results["components"][comp_name] = comp_result
                    if not comp_result["success"]:
                        results["success"] = False
                except Exception as e:
                    logger.exception(f"Build failed for {comp_name}")
                    results["components"][comp_name] = {
                        "name": comp_name,
                        "success": False,
                        "error": str(e)
                    }
                    results["success"] = False
    else:
        # Build sequentially
        for comp_name in components_to_build:
            comp_result = build_component(comp_name)
            results["components"][comp_name] = comp_result
            if not comp_result["success"]:
                results["success"] = False

    results["duration"] = time.time() - start_time

    # Package artifacts on remote if requested
    if output and results["artifacts"]:
        Console.step("package", "Packaging artifacts on remote")
        package_path = f"{rpath}/build-{datetime.now().strftime('%Y%m%d%H%M%S')}.tar.gz"
        package_result = ssh.remote_exec(
            host=host,
            user=user,
            password=password,
            command=f"cd {rpath} && tar -czvf {package_path} {' '.join(results['artifacts'])}",
            timeout=120
        )
        if package_result["success"]:
            Console.success(f"Artifacts packaged: {package_path}")
            results["package"] = package_path

    # Update state
    if results["success"]:
        build_info = BuildInfo(
            build_id=datetime.now().strftime("%Y%m%d%H%M%S"),
            timestamp=datetime.now().isoformat(),
            branch=state_manager.load().current_branch,
            commit=state_manager.load().metadata.get("last_commit", ""),
            success=True,
            duration=results["duration"],
            artifacts=results["artifacts"]
        )
        state_manager.set_build_info(build_info)
        state_manager.update(pipeline_status="built")

    Console.header("Build Summary")
    Console.item("Host", host)
    Console.item("Duration", f"{results['duration']:.2f}s")
    Console.item("Components", f"{len([c for c in results['components'].values() if c['success']])}/{len(components_to_build)} succeeded")

    if results["artifacts"]:
        Console.subheader("Artifacts")
        for artifact in results["artifacts"][:5]:
            Console.info(f"  {artifact}")
        if len(results["artifacts"]) > 5:
            Console.info(f"  ... and {len(results['artifacts']) - 5} more")

    if results["success"]:
        Console.success("Build completed successfully")
    else:
        Console.error(f"Build completed with errors: {len(results['errors'])} failed")

    return results
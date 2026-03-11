"""
Remote deploy command implementation for e2e-flow.
Uploads code to remote server and executes build.
"""

import os
from datetime import datetime
from typing import Dict, Any, Optional

from ..core.config import Config
from ..core.state import StateManager
from ..utils.console import Console
from ..utils.logger import Logger
from ..plugins.ssh import SSHPlugin


def run_remote_deploy(
    config: Config,
    logger: Logger,
    component: str = "all",
    remote_host: Optional[str] = None,
    remote_user: Optional[str] = None,
    remote_password: Optional[str] = None,
    remote_path: Optional[str] = None,
    **kwargs
) -> Dict[str, Any]:
    """
    Deploy code to remote server and build.

    Args:
        config: Config object
        logger: Logger instance
        component: Component name
        remote_host: Remote host address
        remote_user: SSH username
        remote_password: SSH password
        remote_path: Remote directory path

    Returns:
        Deployment result dictionary
    """
    # Get remote server info from config
    # Command-line args take priority over config
    host = remote_host
    user = remote_user or "root"
    password = remote_password
    rpath = remote_path or "/home/test/skills"

    # Read from config.remote if available
    if config.remote:
        host = host or config.remote.host
        user = config.remote.user or user
        password = password or config.remote.password
        rpath = config.remote.remote_path or rpath

    if not host:
        Console.error("Remote server address not configured")
        return {"success": False, "error": "Remote server address not configured"}

    Console.header(f"Remote Deploy to {host}")

    ssh = SSHPlugin(config, logger)
    state_manager = StateManager()

    results = {
        "success": True,
        "host": host,
        "remote_path": rpath,
        "steps": [],
        "errors": []
    }

    # Step 1: Create remote directory
    Console.step("mkdir", f"Creating remote directory: {rpath}")
    mkdir_result = ssh.mkdir_remote(
        host=host,
        user=user,
        password=password,
        path=rpath
    )
    results["steps"].append({"name": "mkdir", "success": mkdir_result["success"]})

    if not mkdir_result["success"]:
        Console.error(f"Failed to create directory: {mkdir_result.get('error')}")
        results["errors"].append(mkdir_result.get("error", "mkdir failed"))
        results["success"] = False
        return results

    Console.success("Remote directory created")

    # Step 2: Upload code
    Console.step("upload", "Uploading code to remote server")

    # Get component list
    components_to_upload = []
    if component == "all":
        components_to_upload = list(config.components.keys())
    else:
        components_to_upload = [component]

    for comp_name in components_to_upload:
        if comp_name not in config.components:
            Console.warning(f"Component not found: {comp_name}")
            continue

        comp = config.components[comp_name]
        local_path = comp.path

        if not os.path.exists(local_path):
            Console.warning(f"Local path not found: {local_path}")
            continue

        Console.info(f"Uploading component: {comp_name}")
        upload_result = ssh.upload(
            host=host,
            user=user,
            password=password,
            local_path=local_path,
            remote_path=f"{rpath}/{os.path.basename(local_path)}"
        )

        if upload_result["success"]:
            Console.success(f"Component {comp_name} uploaded")
        else:
            Console.error(f"Component {comp_name} upload failed: {upload_result.get('error')}")
            results["errors"].append(f"{comp_name}: {upload_result.get('error')}")

    results["steps"].append({"name": "upload", "success": len(results["errors"]) == 0})

    # Step 3: Remote build
    Console.step("build", "Building on remote server")

    for comp_name in components_to_upload:
        if comp_name not in config.components:
            continue

        comp = config.components[comp_name]
        build_cmd = comp.build
        remote_comp_path = f"{rpath}/{os.path.basename(comp.path)}"

        Console.info(f"Building component: {comp_name}")
        Console.info(f"Executing: cd {remote_comp_path} && {build_cmd}")

        build_result = ssh.remote_exec(
            host=host,
            user=user,
            password=password,
            command=f"cd {remote_comp_path} && {build_cmd}"
        )

        if build_result["success"]:
            Console.success(f"Component {comp_name} built successfully")
            if build_result.get("output"):
                Console.info(build_result["output"][:500])
        else:
            Console.error(f"Component {comp_name} build failed")
            if build_result.get("error"):
                Console.error(build_result["error"][:500])
            results["errors"].append(f"{comp_name} build failed")

    results["steps"].append({"name": "build", "success": len(results["errors"]) == 0})

    # Step 4: Run program (optional)
    Console.step("run", "Running program")
    run_result = ssh.remote_exec(
        host=host,
        user=user,
        password=password,
        command=f"cd {rpath}/hello_world && ./hello"
    )

    if run_result["success"]:
        Console.success("Program ran successfully")
        Console.info(f"Output: {run_result.get('output', '').strip()}")
    else:
        Console.warning(f"Run failed or program not found: {run_result.get('error')}")

    results["steps"].append({"name": "run", "success": run_result["success"]})
    results["output"] = run_result.get("output", "")

    # Update state
    if results["success"]:
        state_manager.update(
            pipeline_status="success",
            metadata={"last_remote_deploy": datetime.now().isoformat(), "host": host}
        )
        Console.success("Remote deployment completed!")
    else:
        state_manager.update(
            pipeline_status="failed",
            error_message="; ".join(results["errors"])
        )
        Console.error("Remote deployment failed")

    return results
"""
Sync command implementation for e2e-flow.
Syncs code to remote server using SSH/SFTP.
"""

import os
from datetime import datetime
from typing import Dict, Any, Optional

from ..core.config import Config
from ..core.state import StateManager
from ..utils.console import Console
from ..utils.logger import Logger
from ..plugins.ssh import SSHPlugin


def run_sync(
    config: Config,
    logger: Logger,
    skip_deps: bool = False,
    branch: Optional[str] = None,
    **kwargs
) -> Dict[str, Any]:
    """
    Sync code to remote server using SSH/SFTP.

    Args:
        config: Configuration object
        logger: Logger instance
        skip_deps: Skip dependency installation on remote
        branch: Branch info (stored in state)
        **kwargs: Additional arguments (remote_host, remote_user, etc.)

    Returns:
        Dictionary with sync result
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

    Console.header(f"Syncing to {host}")

    ssh = SSHPlugin(config, logger)
    state_manager = StateManager()

    results = {
        "success": True,
        "host": host,
        "remote_path": rpath,
        "components": [],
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

    if not mkdir_result["success"]:
        Console.error(f"Failed to create directory: {mkdir_result.get('error')}")
        results["success"] = False
        results["errors"].append(mkdir_result.get("error", "mkdir failed"))
        return results

    Console.success("Remote directory ready")

    # Step 2: Upload all components
    Console.step("upload", "Uploading code via SFTP")

    for comp_name, comp_config in config.components.items():
        local_path = comp_config.path

        if not os.path.exists(local_path):
            Console.warning(f"Local path not found: {local_path}, skipping")
            continue

        Console.info(f"Uploading: {comp_name} ({local_path})")

        upload_result = ssh.upload(
            host=host,
            user=user,
            password=password,
            local_path=local_path,
            remote_path=f"{rpath}/{os.path.basename(local_path)}"
        )

        if upload_result["success"]:
            Console.success(f"{comp_name} uploaded")
            results["components"].append(comp_name)
        else:
            Console.error(f"{comp_name} upload failed: {upload_result.get('error')}")
            results["errors"].append(f"{comp_name}: {upload_result.get('error')}")

    # Step 3: Install dependencies on remote (if not skipped)
    if not skip_deps and results["components"]:
        Console.step("deps", "Installing dependencies on remote")

        # Check for requirements.txt
        deps_result = ssh.remote_exec(
            host=host,
            user=user,
            password=password,
            command=f"cd {rpath} && if [ -f requirements.txt ]; then pip install -r requirements.txt; fi"
        )
        if deps_result.get("success"):
            Console.success("Python dependencies checked")

        # Check for package.json
        deps_result = ssh.remote_exec(
            host=host,
            user=user,
            password=password,
            command=f"cd {rpath} && if [ -f package.json ]; then npm install; fi"
        )
        if deps_result.get("success"):
            Console.success("Node.js dependencies checked")

    # Step 4: Verify sync
    Console.step("verify", "Verifying sync")
    verify_result = ssh.remote_exec(
        host=host,
        user=user,
        password=password,
        command=f"ls -la {rpath}"
    )

    if verify_result["success"]:
        Console.success("Sync verified")
        if verify_result.get("output"):
            for line in verify_result["output"].strip().split("\n")[:10]:
                Console.info(f"  {line}")
    else:
        Console.warning("Could not verify sync")

    # Update state
    state_manager.update(
        current_branch=branch,
        last_sync=datetime.now().isoformat(),
        pipeline_status="synced",
        metadata={"sync_host": host, "sync_path": rpath}
    )

    Console.header("Sync Complete")
    Console.item("Host", host)
    Console.item("Remote Path", rpath)
    Console.item("Components", ", ".join(results["components"]) or "None")

    if results["errors"]:
        Console.warning(f"Completed with {len(results['errors'])} warning(s)")
        results["success"] = len(results["errors"]) == 0

    return results
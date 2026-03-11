"""
Build command implementation for e2e-flow.
Builds project components.
"""

import time
import concurrent.futures
from datetime import datetime
from typing import Dict, Any, List, Optional

from ..core.config import Config, ComponentConfig
from ..core.state import StateManager, BuildInfo
from ..utils.console import Console
from ..utils.logger import Logger
from ..utils.shell import ShellExecutor


# Build order for components (dependencies)
BUILD_ORDER = ["openresty", "ace-tao", "java", "vue"]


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
    Run build stage.

    Args:
        config: Configuration object
        logger: Logger instance
        component: Component to build (all, openresty, ace-tao, java, vue)
        parallel: Build components in parallel
        clean: Clean before building
        output: Output directory for artifacts

    Returns:
        Dictionary with build result
    """
    Console.header(f"Building {component}")

    shell = ShellExecutor(logger=logger)
    state_manager = StateManager()

    results = {
        "success": True,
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

        # Change to component directory
        comp_path = comp_config.path
        if not shell.exists(comp_path):
            Console.warning(f"Component path not found: {comp_path}, skipping")
            comp_result["success"] = True
            comp_result["error"] = "Path not found, skipped"
            return comp_result

        # Build command
        build_cmd = comp_config.build

        # Add clean if requested
        if clean:
            if comp_config.language in ["c", "c++", "c/lua"]:
                build_cmd = f"make clean && {build_cmd}"
            elif comp_config.language == "java":
                build_cmd = build_cmd.replace("package", "clean package")

        # Execute build
        build_result = shell.run(
            f"cd {comp_path} && {build_cmd}",
            timeout=comp_config.timeout
        )

        comp_result["duration"] = time.time() - comp_start

        if build_result["success"]:
            Console.success(f"{comp_name} completed in {comp_result['duration']:.2f}s")

            # Collect artifacts
            artifacts = _collect_artifacts(comp_config, shell)
            comp_result["artifacts"] = artifacts
            results["artifacts"].extend(artifacts)
        else:
            Console.error(f"{comp_name} failed: {build_result['error']}")
            comp_result["success"] = False
            comp_result["error"] = build_result["error"]
            results["errors"].append(f"{comp_name}: {build_result['error']}")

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
        # Build sequentially (respecting build order)
        ordered_components = [c for c in BUILD_ORDER if c in components_to_build]
        # Add any components not in the order list
        ordered_components.extend([c for c in components_to_build if c not in ordered_components])

        for comp_name in ordered_components:
            comp_result = build_component(comp_name)
            results["components"][comp_name] = comp_result
            if not comp_result["success"]:
                results["success"] = False
                # Continue building other components even if one fails

    results["duration"] = time.time() - start_time

    # Package artifacts if requested
    if output and results["artifacts"]:
        Console.step("package", "Packaging artifacts")
        shell.mkdir(output)
        package_result = shell.run(
            f"tar -czvf {output}/build-{datetime.now().strftime('%Y%m%d%H%M%S')}.tar.gz " +
            " ".join(results["artifacts"]),
            timeout=120
        )
        if package_result["success"]:
            Console.success(f"Artifacts packaged to {output}")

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

    Console.header("Build Summary")
    Console.item("Duration", f"{results['duration']:.2f}s")
    Console.item("Components", f"{len([c for c in results['components'].values() if c['success']])}/{len(components_to_build)} succeeded")

    if results["artifacts"]:
        Console.subheader("Artifacts")
        Console.list(results["artifacts"][:10])  # Show first 10
        if len(results["artifacts"]) > 10:
            Console.info(f"  ... and {len(results['artifacts']) - 10} more")

    if results["success"]:
        Console.success("Build completed successfully")
    else:
        Console.error(f"Build completed with errors: {len(results['errors'])} failed")

    return results


def _collect_artifacts(comp_config: ComponentConfig, shell: ShellExecutor) -> List[str]:
    """Collect artifacts for a component."""
    artifacts = []

    for pattern in comp_config.artifacts:
        result = shell.run(f"find . -path './{pattern}' -type f 2>/dev/null", timeout=30)
        if result["success"] and result["output"].strip():
            found = result["output"].strip().split("\n")
            artifacts.extend(found)

    return artifacts
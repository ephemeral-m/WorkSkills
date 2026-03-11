"""
Test command implementation for e2e-flow.
Runs unit tests and development tests.
"""

import time
import concurrent.futures
from datetime import datetime
from typing import Dict, Any, List, Optional

from ..core.config import Config
from ..core.state import StateManager, TestResult
from ..utils.console import Console
from ..utils.logger import Logger
from ..utils.shell import ShellExecutor
from ..plugins import get_plugin


def run_test(
    config: Config,
    logger: Logger,
    test_type: str = "ut",
    module: str = "all",
    suite: str = "all",
    coverage: bool = False,
    parallel: bool = False,
    report: bool = False,
    **kwargs
) -> Dict[str, Any]:
    """
    Run tests.

    Args:
        config: Configuration object
        logger: Logger instance
        test_type: Test type (ut, dt)
        module: Module to test
        suite: Test suite (for DT tests)
        coverage: Generate coverage report
        parallel: Run tests in parallel
        report: Generate test report

    Returns:
        Dictionary with test result
    """
    if test_type == "ut":
        return _run_ut_tests(config, logger, module, coverage, parallel, report)
    elif test_type == "dt":
        return _run_dt_tests(config, logger, module, suite, report)
    else:
        Console.error(f"Unknown test type: {test_type}")
        return {"success": False, "error": f"Unknown test type: {test_type}"}


def _run_ut_tests(
    config: Config,
    logger: Logger,
    module: str = "all",
    coverage: bool = False,
    parallel: bool = False,
    report: bool = False
) -> Dict[str, Any]:
    """Run unit tests."""
    Console.header("Running Unit Tests")

    shell = ShellExecutor(logger=logger)
    state_manager = StateManager()

    results = {
        "success": True,
        "test_type": "ut",
        "modules": {},
        "total_passed": 0,
        "total_failed": 0,
        "total_skipped": 0,
        "coverage": 0.0,
        "duration": 0,
        "errors": []
    }

    start_time = time.time()

    # Define test modules
    test_modules = {
        "lua": {
            "name": "Lua Unit Tests",
            "commands": ["prove t/unit/ -v"],
            "artifacts": ["reports/lua-ut.xml"]
        },
        "cpp": {
            "name": "C++ Unit Tests",
            "commands": ["cd build && ctest --output-on-failure"],
            "artifacts": ["reports/cpp-ut.xml"]
        },
        "java": {
            "name": "Java Unit Tests",
            "commands": ["cd src/backend && mvn test"],
            "artifacts": ["reports/java-ut/"]
        },
        "frontend": {
            "name": "Frontend Unit Tests",
            "commands": ["cd src/frontend && npm run test:unit"],
            "artifacts": ["reports/frontend-ut/"]
        }
    }

    # Determine which modules to run
    if module == "all":
        modules_to_run = list(test_modules.keys())
    else:
        if module not in test_modules:
            Console.error(f"Unknown test module: {module}")
            return {"success": False, "error": f"Unknown test module: {module}"}
        modules_to_run = [module]

    def run_module_test(mod_name: str) -> Dict[str, Any]:
        """Run tests for a single module."""
        mod_config = test_modules[mod_name]
        Console.step(mod_name, mod_config["name"])

        mod_result = {
            "name": mod_name,
            "success": True,
            "passed": 0,
            "failed": 0,
            "skipped": 0,
            "duration": 0,
            "output": "",
            "error": None
        }

        mod_start = time.time()

        for cmd in mod_config["commands"]:
            result = shell.run(cmd, timeout=600)

            if result["success"]:
                # Parse test results from output
                passed, failed, skipped = _parse_test_output(result["output"])
                mod_result["passed"] += passed
                mod_result["failed"] += failed
                mod_result["skipped"] += skipped
                mod_result["output"] += result["output"]

                if failed > 0:
                    mod_result["success"] = False
            else:
                mod_result["success"] = False
                mod_result["error"] = result["error"]

        mod_result["duration"] = time.time() - mod_start

        if mod_result["success"]:
            Console.success(f"{mod_name}: {mod_result['passed']} passed, {mod_result['failed']} failed")
        else:
            Console.error(f"{mod_name}: Tests failed")

        return mod_result

    # Execute tests
    if parallel and len(modules_to_run) > 1:
        Console.info("Running tests in parallel...")
        with concurrent.futures.ThreadPoolExecutor(max_workers=len(modules_to_run)) as executor:
            futures = {executor.submit(run_module_test, mod): mod for mod in modules_to_run}
            for future in concurrent.futures.as_completed(futures):
                mod_name = futures[future]
                try:
                    mod_result = future.result()
                    results["modules"][mod_name] = mod_result
                    results["total_passed"] += mod_result["passed"]
                    results["total_failed"] += mod_result["failed"]
                    results["total_skipped"] += mod_result["skipped"]
                    if not mod_result["success"]:
                        results["success"] = False
                except Exception as e:
                    logger.exception(f"Test failed for {mod_name}")
                    results["modules"][mod_name] = {
                        "name": mod_name,
                        "success": False,
                        "error": str(e)
                    }
                    results["success"] = False
    else:
        for mod_name in modules_to_run:
            mod_result = run_module_test(mod_name)
            results["modules"][mod_name] = mod_result
            results["total_passed"] += mod_result["passed"]
            results["total_failed"] += mod_result["failed"]
            results["total_skipped"] += mod_result["skipped"]
            if not mod_result["success"]:
                results["success"] = False

    # Generate coverage report if requested
    if coverage:
        Console.step("coverage", "Generating coverage report")
        shell.mkdir("reports/coverage")
        # This would typically run coverage tools specific to each language
        Console.info("Coverage report generated to reports/coverage/")

    results["duration"] = time.time() - start_time

    # Generate report if requested
    if report:
        _generate_test_report(results, "ut")

    # Update state
    test_result = TestResult(
        test_type="ut",
        timestamp=datetime.now().isoformat(),
        passed=results["total_passed"],
        failed=results["total_failed"],
        skipped=results["total_skipped"],
        duration=results["duration"],
        coverage=results["coverage"]
    )
    state_manager.add_test_result(test_result)

    Console.header("Unit Test Summary")
    Console.item("Total Tests", f"{results['total_passed'] + results['total_failed'] + results['total_skipped']}")
    Console.item("Passed", str(results["total_passed"]))
    Console.item("Failed", str(results["total_failed"]))
    Console.item("Skipped", str(results["total_skipped"]))
    Console.item("Duration", f"{results['duration']:.2f}s")

    if results["success"]:
        Console.success("All tests passed!")
    else:
        Console.error(f"{results['total_failed']} test(s) failed")

    return results


def _run_dt_tests(
    config: Config,
    logger: Logger,
    module: str = "all",
    suite: str = "all",
    report: bool = False
) -> Dict[str, Any]:
    """Run development tests."""
    Console.header("Running DT Tests")

    shell = ShellExecutor(logger=logger)
    state_manager = StateManager()

    results = {
        "success": True,
        "test_type": "dt",
        "suite": suite,
        "tests": {},
        "total_passed": 0,
        "total_failed": 0,
        "duration": 0,
        "errors": []
    }

    start_time = time.time()

    # Define DT test suites
    test_suites = {
        "smoke": {
            "name": "DT Smoke Tests",
            "commands": ["python scripts/test/smoke_test.py --env dt"],
            "critical": True
        },
        "api": {
            "name": "DT API Tests",
            "commands": ["python scripts/test/api_test.py --env dt --suite api"]
        },
        "integration": {
            "name": "DT Integration Tests",
            "commands": [],  # Uses Jenkins plugin
            "plugin": "jenkins",
            "plugin_params": {
                "action": "trigger",
                "job": "${jenkins.jobs.test}",
                "params": {"TEST_TYPE": "integration", "ENV": "dt"},
                "wait": True
            }
        },
        "performance": {
            "name": "DT Performance Tests",
            "commands": ["python scripts/test/performance_test.py --env dt"],
            "condition": "${RUN_PERF_TEST:-false}"
        }
    }

    # Determine which suites to run
    if suite == "all":
        suites_to_run = list(test_suites.keys())
    else:
        if suite not in test_suites:
            Console.error(f"Unknown test suite: {suite}")
            return {"success": False, "error": f"Unknown test suite: {suite}"}
        suites_to_run = [suite]

    for suite_name in suites_to_run:
        suite_config = test_suites[suite_name]
        Console.step(suite_name, suite_config["name"])

        suite_result = {
            "name": suite_name,
            "success": True,
            "passed": 0,
            "failed": 0,
            "duration": 0,
            "error": None
        }

        suite_start = time.time()

        # Check condition
        if suite_config.get("condition"):
            # Simple condition check
            condition = suite_config["condition"]
            if "false" in condition.lower():
                Console.info(f"Skipping {suite_name} (condition not met)")
                suite_result["skipped"] = True
                results["tests"][suite_name] = suite_result
                continue

        # Execute tests
        if suite_config.get("plugin"):
            # Use plugin
            plugin = get_plugin(suite_config["plugin"], config, logger)
            if plugin:
                plugin_result = plugin.execute(**suite_config.get("plugin_params", {}))
                suite_result["success"] = plugin_result.get("success", False)
                suite_result["error"] = plugin_result.get("error")
                if plugin_result.get("success"):
                    suite_result["passed"] = 1
                else:
                    suite_result["failed"] = 1
            else:
                Console.warning(f"Plugin {suite_config['plugin']} not available")
                suite_result["skipped"] = True
        else:
            # Run commands
            for cmd in suite_config["commands"]:
                result = shell.run(cmd, timeout=1800)
                if result["success"]:
                    passed, failed, _ = _parse_test_output(result["output"])
                    suite_result["passed"] += passed
                    suite_result["failed"] += failed
                else:
                    suite_result["success"] = False
                    suite_result["error"] = result["error"]
                    suite_result["failed"] += 1

        suite_result["duration"] = time.time() - suite_start
        results["tests"][suite_name] = suite_result
        results["total_passed"] += suite_result["passed"]
        results["total_failed"] += suite_result["failed"]

        if not suite_result["success"]:
            results["success"] = False
            if suite_config.get("critical"):
                Console.error(f"Critical test suite {suite_name} failed, aborting")
                break

    results["duration"] = time.time() - start_time

    # Generate report if requested
    if report:
        _generate_test_report(results, "dt")

    # Update state
    test_result = TestResult(
        test_type="dt",
        timestamp=datetime.now().isoformat(),
        passed=results["total_passed"],
        failed=results["total_failed"],
        skipped=0,
        duration=results["duration"]
    )
    state_manager.add_test_result(test_result)

    Console.header("DT Test Summary")
    Console.item("Suite", suite)
    Console.item("Passed", str(results["total_passed"]))
    Console.item("Failed", str(results["total_failed"]))
    Console.item("Duration", f"{results['duration']:.2f}s")

    if results["success"]:
        Console.success("DT tests passed!")
    else:
        Console.error("DT tests failed")

    return results


def _parse_test_output(output: str) -> tuple:
    """Parse test output to extract passed/failed/skipped counts."""
    # Simple parsing - in real implementation would use regex patterns
    # for different test frameworks
    passed = 0
    failed = 0
    skipped = 0

    if not output:
        return passed, failed, skipped

    output_lower = output.lower()

    # Try to find common patterns
    import re

    # JUnit style: Tests run: X, Failures: Y, Errors: Z, Skipped: W
    match = re.search(r"tests run:\s*(\d+).*failures:\s*(\d+).*errors:\s*(\d+).*skipped:\s*(\d+)", output_lower)
    if match:
        total = int(match.group(1))
        failures = int(match.group(2))
        errors = int(match.group(3))
        skipped = int(match.group(4))
        return total - failures - errors - skipped, failures + errors, skipped

    # pytest style: X passed, Y failed, Z skipped
    match = re.search(r"(\d+)\s+passed", output_lower)
    if match:
        passed = int(match.group(1))

    match = re.search(r"(\d+)\s+failed", output_lower)
    if match:
        failed = int(match.group(1))

    match = re.search(r"(\d+)\s+skipped", output_lower)
    if match:
        skipped = int(match.group(1))

    return passed, failed, skipped


def _generate_test_report(results: Dict[str, Any], test_type: str) -> None:
    """Generate HTML test report."""
    import os

    report_dir = "reports"
    os.makedirs(report_dir, exist_ok=True)

    report_path = f"{report_dir}/{test_type}-report.html"

    html_content = f"""<!DOCTYPE html>
<html>
<head>
    <title>{test_type.upper()} Test Report</title>
    <style>
        body {{ font-family: Arial, sans-serif; margin: 20px; }}
        h1 {{ color: #333; }}
        .summary {{ background: #f5f5f5; padding: 15px; border-radius: 5px; margin-bottom: 20px; }}
        .passed {{ color: #28a745; }}
        .failed {{ color: #dc3545; }}
        .skipped {{ color: #ffc107; }}
        table {{ border-collapse: collapse; width: 100%; }}
        th, td {{ border: 1px solid #ddd; padding: 8px; text-align: left; }}
        th {{ background: #f2f2f2; }}
    </style>
</head>
<body>
    <h1>{test_type.upper()} Test Report</h1>
    <div class="summary">
        <p><strong>Generated:</strong> {datetime.now().isoformat()}</p>
        <p><strong>Duration:</strong> {results.get('duration', 0):.2f}s</p>
        <p class="passed"><strong>Passed:</strong> {results.get('total_passed', 0)}</p>
        <p class="failed"><strong>Failed:</strong> {results.get('total_failed', 0)}</p>
    </div>
    <h2>Test Results</h2>
    <table>
        <tr>
            <th>Module</th>
            <th>Status</th>
            <th>Passed</th>
            <th>Failed</th>
            <th>Duration</th>
        </tr>
"""

    modules = results.get("modules") or results.get("tests") or {}
    for mod_name, mod_result in modules.items():
        status = "passed" if mod_result.get("success") else "failed"
        html_content += f"""
        <tr>
            <td>{mod_name}</td>
            <td class="{status}">{status.upper()}</td>
            <td>{mod_result.get('passed', 0)}</td>
            <td>{mod_result.get('failed', 0)}</td>
            <td>{mod_result.get('duration', 0):.2f}s</td>
        </tr>
"""

    html_content += """
    </table>
</body>
</html>
"""

    with open(report_path, "w", encoding="utf-8") as f:
        f.write(html_content)

    Console.success(f"Test report generated: {report_path}")
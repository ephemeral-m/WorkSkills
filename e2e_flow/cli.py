#!/usr/bin/env python3
"""
e2e-flow: End-to-End Development Flow Framework CLI

A unified command-line tool for managing development workflows
from code sync to deployment.

Usage:
    e2e-flow init                    Initialize project configuration
    e2e-flow sync                    Sync code and dependencies
    e2e-flow build [component]       Build components
    e2e-flow deploy [env]            Deploy to environment
    e2e-flow test <ut|dt> [module]   Run tests
    e2e-flow run [pipeline]          Execute pipeline
    e2e-flow status                  View status
    e2e-flow rollback [env]          Rollback deployment
"""

import argparse
import json
import sys
import os
from typing import Optional, Dict, Any, List

from e2e_flow import __version__
from e2e_flow.core.config import ConfigLoader, Config
from e2e_flow.core.engine import FlowEngine
from e2e_flow.core.state import StateManager
from e2e_flow.utils.logger import Logger
from e2e_flow.utils.console import Console
from e2e_flow.commands import (
    init_project,
    run_sync,
    run_build,
    run_deploy,
    run_test,
    run_remote_deploy
)


class CLI:
    """Command-line interface for e2e-flow."""

    def __init__(self):
        self.parser = self._create_parser()
        self.config: Optional[Config] = None
        self.logger: Optional[Logger] = None
        self.config_path = ".e2e-flow/config.json"
        self.env_file = ".e2e-flow/.env"
        self.verbose = 0
        self.output_json = False

    def _create_parser(self) -> argparse.ArgumentParser:
        """Create the argument parser."""
        parser = argparse.ArgumentParser(
            prog="e2e-flow",
            description="End-to-End Development Flow Framework",
            formatter_class=argparse.RawDescriptionHelpFormatter,
            epilog="""
Examples:
  e2e-flow init                    Initialize project
  e2e-flow sync                    Sync code and dependencies
  e2e-flow build all --parallel    Build all components in parallel
  e2e-flow deploy dt               Deploy to DT environment
  e2e-flow test ut                 Run unit tests
  e2e-flow run full                Execute full pipeline
  e2e-flow status --json           View status in JSON format
            """
        )

        # Global options
        parser.add_argument(
            "--config", "-c",
            default=".e2e-flow/config.json",
            help="Configuration file path (JSON/YAML)"
        )
        parser.add_argument(
            "--env-file", "-e",
            default=".e2e-flow/.env",
            help="Environment variables file"
        )
        parser.add_argument(
            "--verbose", "-v",
            action="count",
            default=0,
            help="Verbose output (-v, -vv)"
        )
        parser.add_argument(
            "--json", "-j",
            action="store_true",
            help="Output in JSON format"
        )
        parser.add_argument(
            "--version",
            action="version",
            version=f"e2e-flow {__version__}"
        )

        # Subcommands
        subparsers = parser.add_subparsers(dest="command", help="Available commands")

        # init command
        init_parser = subparsers.add_parser("init", help="Initialize project configuration")
        init_parser.add_argument(
            "--template", "-t",
            choices=["default", "microservice", "monolith"],
            default="default",
            help="Configuration template type"
        )
        init_parser.add_argument(
            "--force", "-f",
            action="store_true",
            help="Overwrite existing configuration"
        )
        init_parser.add_argument(
            "--yaml",
            action="store_true",
            help="Use YAML format instead of JSON (requires PyYAML)"
        )

        # sync command
        sync_parser = subparsers.add_parser("sync", help="Sync code to remote server via SSH/SFTP")
        sync_parser.add_argument(
            "--skip-deps",
            action="store_true",
            help="Skip dependency installation"
        )
        sync_parser.add_argument(
            "--branch", "-b",
            help="Branch info (stored in state)"
        )
        sync_parser.add_argument(
            "--host", "-H",
            help="Remote host address"
        )
        sync_parser.add_argument(
            "--user", "-u",
            default="root",
            help="SSH username"
        )
        sync_parser.add_argument(
            "--password", "-p",
            help="SSH password"
        )
        sync_parser.add_argument(
            "--path",
            help="Remote directory path"
        )

        # build command
        build_parser = subparsers.add_parser("build", help="Build components on remote server via SSH")
        build_parser.add_argument(
            "component",
            nargs="?",
            default="all",
            help="Component to build (default: all)"
        )
        build_parser.add_argument(
            "--parallel",
            action="store_true",
            help="Build in parallel"
        )
        build_parser.add_argument(
            "--clean",
            action="store_true",
            help="Clean before building"
        )
        build_parser.add_argument(
            "--output", "-o",
            help="Output directory for artifacts"
        )
        build_parser.add_argument(
            "--host", "-H",
            help="Remote host address"
        )
        build_parser.add_argument(
            "--user", "-u",
            default="root",
            help="SSH username"
        )
        build_parser.add_argument(
            "--password", "-p",
            help="SSH password"
        )
        build_parser.add_argument(
            "--path",
            help="Remote directory path"
        )

        # deploy command
        deploy_parser = subparsers.add_parser("deploy", help="Deploy to environment")
        deploy_parser.add_argument(
            "environment",
            nargs="?",
            choices=["dt", "ut", "prod"],
            default="dt",
            help="Target environment"
        )
        deploy_parser.add_argument(
            "--skip-tests",
            action="store_true",
            help="Skip post-deploy tests"
        )
        deploy_parser.add_argument(
            "--jenkins-job",
            help="Specify Jenkins job name"
        )
        deploy_parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Simulate deployment"
        )

        # test command (group)
        test_parser = subparsers.add_parser("test", help="Run tests")
        test_subparsers = test_parser.add_subparsers(dest="test_type", help="Test type")

        # test ut
        test_ut_parser = test_subparsers.add_parser("ut", help="Run unit tests")
        test_ut_parser.add_argument(
            "module",
            nargs="?",
            default="all",
            help="Module to test (all, lua, cpp, java, frontend)"
        )
        test_ut_parser.add_argument(
            "--coverage",
            action="store_true",
            help="Generate coverage report"
        )
        test_ut_parser.add_argument(
            "--parallel", "-p",
            action="store_true",
            help="Run tests in parallel"
        )
        test_ut_parser.add_argument(
            "--report",
            action="store_true",
            help="Generate test report"
        )

        # test dt
        test_dt_parser = test_subparsers.add_parser("dt", help="Run DT tests")
        test_dt_parser.add_argument(
            "module",
            nargs="?",
            default="all",
            help="Module to test"
        )
        test_dt_parser.add_argument(
            "--suite",
            choices=["all", "smoke", "api", "integration", "performance"],
            default="all",
            help="Test suite to run"
        )
        test_dt_parser.add_argument(
            "--report",
            action="store_true",
            help="Generate test report"
        )

        # run command
        run_parser = subparsers.add_parser("run", help="Execute pipeline")
        run_parser.add_argument(
            "pipeline",
            nargs="?",
            choices=["full", "quick", "build-only", "test-only"],
            default="full",
            help="Pipeline to execute"
        )
        run_parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Simulate execution"
        )
        run_parser.add_argument(
            "--from-stage",
            help="Start from specified stage"
        )
        run_parser.add_argument(
            "--to-stage",
            help="End at specified stage"
        )

        # status command
        status_parser = subparsers.add_parser("status", help="View current status")
        status_parser.add_argument(
            "--json", "-j",
            action="store_true",
            help="Output in JSON format"
        )

        # rollback command
        rollback_parser = subparsers.add_parser("rollback", help="Rollback deployment")
        rollback_parser.add_argument(
            "environment",
            nargs="?",
            choices=["dt", "ut", "prod"],
            default="dt",
            help="Environment to rollback"
        )
        rollback_parser.add_argument(
            "--revision", "-r",
            help="Specify revision to rollback to"
        )

        # remote command
        remote_parser = subparsers.add_parser("remote", help="Deploy to remote server")
        remote_parser.add_argument(
            "component",
            nargs="?",
            default="all",
            help="Component to deploy (default: all)"
        )
        remote_parser.add_argument(
            "--host", "-H",
            help="Remote host address"
        )
        remote_parser.add_argument(
            "--user", "-u",
            default="root",
            help="SSH username"
        )
        remote_parser.add_argument(
            "--password", "-p",
            help="SSH password"
        )
        remote_parser.add_argument(
            "--path",
            help="Remote directory path"
        )

        # help-ai command
        subparsers.add_parser("help-ai", help="Output commands in JSON for AI")

        return parser

    def _load_config(self) -> Config:
        """Load configuration."""
        try:
            return ConfigLoader.load_config(self.config_path, self.env_file)
        except FileNotFoundError:
            Console.error(f"Configuration file not found: {self.config_path}")
            Console.info("Run 'e2e-flow init' to initialize the project")
            sys.exit(1)
        except Exception as e:
            Console.error(f"Failed to load configuration: {e}")
            sys.exit(1)

    def run(self, args: Optional[List[str]] = None):
        """Run the CLI."""
        parsed = self.parser.parse_args(args)

        # Set global options
        self.config_path = parsed.config
        self.env_file = parsed.env_file
        self.verbose = parsed.verbose
        self.output_json = parsed.json
        self.logger = Logger(verbose=self.verbose)

        # Handle no command
        if not parsed.command:
            self.parser.print_help()
            sys.exit(0)

        # Handle help-ai
        if parsed.command == "help-ai":
            self._cmd_help_ai()
            return

        # Route to command handlers
        handlers = {
            "init": self._cmd_init,
            "sync": self._cmd_sync,
            "build": self._cmd_build,
            "deploy": self._cmd_deploy,
            "test": self._cmd_test,
            "run": self._cmd_run,
            "status": self._cmd_status,
            "rollback": self._cmd_rollback,
            "remote": self._cmd_remote,
        }

        handler = handlers.get(parsed.command)
        if handler:
            handler(parsed)
        else:
            self.parser.print_help()
            sys.exit(1)

    def _cmd_init(self, args):
        """Handle init command."""
        # Determine config path based on format
        if args.yaml:
            self.config_path = ".e2e-flow/config.yaml"
        else:
            self.config_path = ".e2e-flow/config.json"

        success = init_project(
            template=args.template,
            config_path=self.config_path,
            force=args.force,
            use_yaml=args.yaml
        )
        sys.exit(0 if success else 1)

    def _cmd_sync(self, args):
        """Handle sync command."""
        config = self._load_config()
        result = run_sync(
            config, self.logger,
            skip_deps=args.skip_deps,
            branch=args.branch,
            remote_host=getattr(args, 'host', None),
            remote_user=getattr(args, 'user', None),
            remote_password=getattr(args, 'password', None),
            remote_path=getattr(args, 'path', None)
        )
        self._output_result(result)

    def _cmd_build(self, args):
        """Handle build command."""
        config = self._load_config()
        result = run_build(
            config, self.logger,
            component=args.component,
            parallel=getattr(args, 'parallel', False),
            clean=getattr(args, 'clean', False),
            output=args.output,
            remote_host=getattr(args, 'host', None),
            remote_user=getattr(args, 'user', None),
            remote_password=getattr(args, 'password', None),
            remote_path=getattr(args, 'path', None)
        )
        self._output_result(result)

    def _cmd_deploy(self, args):
        """Handle deploy command."""
        config = self._load_config()
        result = run_deploy(
            config, self.logger,
            environment=args.environment,
            skip_tests=args.skip_tests,
            jenkins_job=args.jenkins_job,
            dry_run=args.dry_run
        )
        self._output_result(result)

    def _cmd_test(self, args):
        """Handle test command."""
        config = self._load_config()

        if not args.test_type:
            Console.error("Please specify test type: ut or dt")
            sys.exit(1)

        result = run_test(
            config, self.logger,
            test_type=args.test_type,
            module=getattr(args, "module", "all"),
            suite=getattr(args, "suite", "all"),
            coverage=getattr(args, "coverage", False),
            parallel=getattr(args, "parallel", False),
            report=getattr(args, "report", False)
        )
        self._output_result(result)

    def _cmd_run(self, args):
        """Handle run command."""
        config = self._load_config()

        # Check if pipeline exists
        if args.pipeline not in config.pipelines:
            Console.error(f"Pipeline not found: {args.pipeline}")
            Console.info(f"Available pipelines: {', '.join(config.pipelines.keys())}")
            sys.exit(1)

        engine = FlowEngine(config, self.logger)
        result = engine.run_pipeline(
            args.pipeline,
            dry_run=args.dry_run,
            from_stage=args.from_stage,
            to_stage=args.to_stage
        )

        if self.output_json:
            self._output_result(result.to_dict())
        else:
            if result.success:
                Console.success("Pipeline completed successfully")
            else:
                Console.error(f"Pipeline failed at stage: {result.failed_stage}")

        sys.exit(0 if result.success else 1)

    def _cmd_status(self, args):
        """Handle status command."""
        state_manager = StateManager()
        state = state_manager.load()

        output_json = self.output_json or getattr(args, 'json', False)

        if output_json:
            print(json.dumps(state.to_dict(), indent=2, default=str))
        else:
            Console.header("Project Status")
            Console.item("Current Branch", state.current_branch or "N/A")
            Console.item("Last Sync", state.last_sync or "N/A")
            Console.item("Pipeline Status", state.pipeline_status)

            if state.last_build:
                Console.subheader("Last Build")
                Console.item("Build ID", state.last_build.build_id)
                Console.item("Status", "Success" if state.last_build.success else "Failed")
                Console.item("Duration", f"{state.last_build.duration:.2f}s")

            if state.deployments:
                Console.subheader("Deployments")
                for env, dep_info in state.deployments.items():
                    status_icon = "OK" if dep_info.success else "FAIL"
                    Console.item(f"{env.upper()}", f"[{status_icon}] {dep_info.timestamp}")

            if state.error_message:
                Console.subheader("Last Error")
                Console.error(state.error_message)

    def _cmd_rollback(self, args):
        """Handle rollback command."""
        config = self._load_config()
        engine = FlowEngine(config, self.logger)
        result = engine.rollback(args.environment, revision=args.revision)

        if self.output_json:
            self._output_result(result.to_dict())
        else:
            if result.success:
                Console.success(f"Rollback completed for {args.environment.upper()}")
            else:
                Console.error(f"Rollback failed: {result.error}")

        sys.exit(0 if result.success else 1)

    def _cmd_remote(self, args):
        """Handle remote deploy command."""
        config = self._load_config()
        result = run_remote_deploy(
            config, self.logger,
            component=args.component,
            remote_host=args.host,
            remote_user=args.user,
            remote_password=args.password,
            remote_path=args.path
        )

        if self.output_json:
            self._output_result(result)
        else:
            if result["success"]:
                Console.success("Remote deployment successful!")
            else:
                Console.error("Remote deployment failed")

        sys.exit(0 if result.get("success") else 1)

    def _cmd_help_ai(self):
        """Output commands in JSON for AI integration."""
        commands = {
            "name": "e2e-flow",
            "version": __version__,
            "description": "End-to-End Development Flow Framework CLI",
            "commands": [
                {
                    "name": "init",
                    "description": "Initialize project configuration",
                    "options": ["--template", "--force"]
                },
                {
                    "name": "sync",
                    "description": "Sync code and dependencies",
                    "options": ["--skip-deps", "--branch"]
                },
                {
                    "name": "build",
                    "description": "Build components",
                    "arguments": ["all", "openresty", "ace-tao", "java", "vue"],
                    "options": ["--parallel", "--clean", "--output", "--json"]
                },
                {
                    "name": "deploy",
                    "description": "Deploy to environment",
                    "arguments": ["dt", "ut", "prod"],
                    "options": ["--skip-tests", "--jenkins-job", "--dry-run", "--json"]
                },
                {
                    "name": "test ut",
                    "description": "Run unit tests",
                    "arguments": ["all", "lua", "cpp", "java", "frontend"],
                    "options": ["--coverage", "--parallel", "--report", "--json"]
                },
                {
                    "name": "test dt",
                    "description": "Run DT tests",
                    "options": ["--suite", "--report", "--json"]
                },
                {
                    "name": "run",
                    "description": "Execute pipeline",
                    "arguments": ["full", "quick", "build-only", "test-only"],
                    "options": ["--dry-run", "--from-stage", "--to-stage", "--json"]
                },
                {
                    "name": "status",
                    "description": "View current status",
                    "options": ["--json"]
                },
                {
                    "name": "rollback",
                    "description": "Rollback deployment",
                    "arguments": ["dt", "ut", "prod"],
                    "options": ["--revision", "--json"]
                }
            ]
        }
        print(json.dumps(commands, indent=2))

    def _output_result(self, result: Dict[str, Any]):
        """Output result in requested format."""
        if self.output_json:
            print(json.dumps(result, indent=2, default=str))
        sys.exit(0 if result.get("success", True) else 1)


def main():
    """Main entry point."""
    cli = CLI()
    cli.run()


if __name__ == "__main__":
    main()
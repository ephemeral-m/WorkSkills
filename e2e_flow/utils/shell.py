"""
Shell command execution utilities for e2e-flow framework.
"""

import os
import subprocess
import time
from typing import Dict, List, Optional, Tuple, Union

from .logger import Logger


class ShellExecutor:
    """Execute shell commands with timeout, retries, and output capture."""

    def __init__(
        self,
        cwd: Optional[str] = None,
        env: Optional[Dict[str, str]] = None,
        logger: Optional[Logger] = None
    ):
        self.cwd = cwd or os.getcwd()
        self.env = {**os.environ, **(env or {})}
        self.logger = logger or Logger()

    def run(
        self,
        command: Union[str, List[str]],
        timeout: int = 300,
        retries: int = 0,
        retry_interval: int = 30,
        capture_output: bool = True,
        check: bool = False,
        shell: bool = True
    ) -> Dict[str, Union[bool, str, int]]:
        """
        Execute a shell command.

        Args:
            command: Command to execute
            timeout: Timeout in seconds
            retries: Number of retries on failure
            retry_interval: Seconds between retries
            capture_output: Whether to capture stdout/stderr
            check: Raise exception on non-zero exit
            shell: Run command in shell

        Returns:
            Dictionary with success, output, error, return_code
        """
        attempt = 0
        last_error = ""

        while attempt <= retries:
            if attempt > 0:
                self.logger.info(f"Retry {attempt}/{retries} after {retry_interval}s...")
                time.sleep(retry_interval)

            self.logger.command(command if isinstance(command, str) else " ".join(command))

            try:
                result = subprocess.run(
                    command,
                    shell=shell,
                    cwd=self.cwd,
                    env=self.env,
                    timeout=timeout,
                    capture_output=capture_output,
                    text=True
                )

                output = result.stdout or ""
                error = result.stderr or ""

                if result.returncode != 0:
                    last_error = error or f"Command exited with code {result.returncode}"

                    if capture_output:
                        self.logger.output(output)
                    if error:
                        self.logger.output(error)

                    if check:
                        raise subprocess.CalledProcessError(
                            result.returncode, command, output, error
                        )

                    if attempt < retries:
                        continue

                    return {
                        "success": False,
                        "output": output,
                        "error": last_error,
                        "return_code": result.returncode
                    }

                if capture_output:
                    self.logger.output(output)

                return {
                    "success": True,
                    "output": output,
                    "error": error,
                    "return_code": result.returncode
                }

            except subprocess.TimeoutExpired:
                last_error = f"Command timed out after {timeout}s"
                self.logger.error(last_error)

                if attempt < retries:
                    continue

                return {
                    "success": False,
                    "output": "",
                    "error": last_error,
                    "return_code": -1
                }

            except Exception as e:
                last_error = str(e)
                self.logger.exception(f"Command execution failed: {e}")

                if attempt < retries:
                    continue

                return {
                    "success": False,
                    "output": "",
                    "error": last_error,
                    "return_code": -1
                }

            finally:
                attempt += 1

        return {
            "success": False,
            "output": "",
            "error": last_error,
            "return_code": -1
        }

    def run_async(
        self,
        command: Union[str, List[str]],
        timeout: int = 3600
    ) -> subprocess.Popen:
        """
        Execute a command asynchronously.

        Args:
            command: Command to execute
            timeout: Not used, kept for API consistency

        Returns:
            Popen object
        """
        self.logger.command(command if isinstance(command, str) else " ".join(command))

        return subprocess.Popen(
            command,
            shell=True,
            cwd=self.cwd,
            env=self.env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True
        )

    def which(self, command: str) -> Optional[str]:
        """Find the full path to a command."""
        result = self.run(f"which {command}", timeout=10, check=False)
        if result["success"] and result["output"].strip():
            return result["output"].strip()
        return None

    def exists(self, path: str) -> bool:
        """Check if a file or directory exists."""
        return os.path.exists(os.path.join(self.cwd, path))

    def mkdir(self, path: str) -> bool:
        """Create directory and parents."""
        try:
            os.makedirs(os.path.join(self.cwd, path), exist_ok=True)
            return True
        except Exception as e:
            self.logger.error(f"Failed to create directory: {e}")
            return False

    def rm(self, path: str) -> bool:
        """Remove file or directory."""
        result = self.run(f"rm -rf {path}", timeout=60)
        return result["success"]

    def cp(self, src: str, dst: str) -> bool:
        """Copy file or directory."""
        result = self.run(f"cp -r {src} {dst}", timeout=60)
        return result["success"]

    def mv(self, src: str, dst: str) -> bool:
        """Move file or directory."""
        result = self.run(f"mv {src} {dst}", timeout=60)
        return result["success"]


class GitShell:
    """Git-specific shell commands."""

    def __init__(self, shell: ShellExecutor):
        self.shell = shell

    def status(self) -> Dict[str, Union[bool, str]]:
        """Get git status."""
        result = self.shell.run("git status --porcelain", timeout=30)
        return result

    def current_branch(self) -> Optional[str]:
        """Get current branch name."""
        result = self.shell.run("git rev-parse --abbrev-ref HEAD", timeout=10)
        if result["success"]:
            return result["output"].strip()
        return None

    def current_commit(self) -> Optional[str]:
        """Get current commit hash."""
        result = self.shell.run("git rev-parse HEAD", timeout=10)
        if result["success"]:
            return result["output"].strip()[:8]
        return None

    def fetch(self, remote: str = "origin") -> bool:
        """Fetch from remote."""
        result = self.shell.run(f"git fetch {remote}", timeout=120)
        return result["success"]

    def pull(self, remote: str = "origin", branch: Optional[str] = None) -> bool:
        """Pull from remote."""
        cmd = f"git pull {remote}"
        if branch:
            cmd += f" {branch}"
        result = self.shell.run(cmd, timeout=120)
        return result["success"]

    def checkout(self, branch: str, create: bool = False) -> bool:
        """Checkout or create branch."""
        cmd = f"git checkout {'-b' if create else ''} {branch}".strip()
        result = self.shell.run(cmd, timeout=30)
        return result["success"]

    def clone(self, url: str, path: str) -> bool:
        """Clone repository."""
        result = self.shell.run(f"git clone {url} {path}", timeout=300)
        return result["success"]

    def is_clean(self) -> bool:
        """Check if working directory is clean."""
        result = self.shell.run("git status --porcelain", timeout=10)
        return result["success"] and not result["output"].strip()
"""
Git plugin for e2e-flow framework.
Provides Git operations integration.
"""

import os
from typing import Any, Dict, Optional

from .base import BasePlugin


class GitPlugin(BasePlugin):
    """Git version control integration plugin."""

    name = "git"
    description = "Git version control operations"

    def execute(self, **kwargs) -> Dict[str, Any]:
        """Execute Git action."""
        action = kwargs.get("action", "status")

        if action == "status":
            return self.get_status(**kwargs)
        elif action == "fetch":
            return self.fetch(**kwargs)
        elif action == "pull":
            return self.pull(**kwargs)
        elif action == "push":
            return self.push(**kwargs)
        elif action == "checkout":
            return self.checkout(**kwargs)
        elif action == "branch":
            return self.get_current_branch(**kwargs)
        elif action == "commit":
            return self.get_current_commit(**kwargs)
        elif action == "clone":
            return self.clone(**kwargs)
        elif action == "diff":
            return self.get_diff(**kwargs)
        else:
            return {"success": False, "error": f"Unknown action: {action}"}

    def get_status(self, **kwargs) -> Dict[str, Any]:
        """Get repository status."""
        from ..utils.shell import ShellExecutor

        shell = ShellExecutor(logger=self.logger)
        result = shell.run("git status --porcelain", timeout=30)

        if result["success"]:
            changes = result["output"].strip().split("\n") if result["output"].strip() else []
            return {
                "success": True,
                "clean": len(changes) == 0,
                "changes": changes,
                "output": result["output"]
            }
        return result

    def fetch(self, remote: str = "origin", **kwargs) -> Dict[str, Any]:
        """Fetch from remote."""
        from ..utils.shell import ShellExecutor

        shell = ShellExecutor(logger=self.logger)
        result = shell.run(f"git fetch {remote}", timeout=120)
        return result

    def pull(self, remote: str = "origin", branch: Optional[str] = None, **kwargs) -> Dict[str, Any]:
        """Pull from remote."""
        from ..utils.shell import ShellExecutor

        shell = ShellExecutor(logger=self.logger)
        cmd = f"git pull {remote}"
        if branch:
            cmd += f" {branch}"
        result = shell.run(cmd, timeout=120)
        return result

    def push(self, remote: str = "origin", branch: Optional[str] = None,
             force: bool = False, **kwargs) -> Dict[str, Any]:
        """Push to remote."""
        from ..utils.shell import ShellExecutor

        shell = ShellExecutor(logger=self.logger)
        cmd = f"git push {'--force' if force else ''} {remote}"
        if branch:
            cmd += f" {branch}"
        result = shell.run(cmd, timeout=120)
        return result

    def checkout(self, branch: str, create: bool = False, **kwargs) -> Dict[str, Any]:
        """Checkout or create branch."""
        from ..utils.shell import ShellExecutor

        shell = ShellExecutor(logger=self.logger)
        cmd = f"git checkout {'-b' if create else ''} {branch}".strip()
        result = shell.run(cmd, timeout=30)
        return result

    def get_current_branch(self, **kwargs) -> Dict[str, Any]:
        """Get current branch name."""
        from ..utils.shell import ShellExecutor

        shell = ShellExecutor(logger=self.logger)
        result = shell.run("git rev-parse --abbrev-ref HEAD", timeout=10)

        if result["success"]:
            return {
                "success": True,
                "branch": result["output"].strip(),
                "output": result["output"].strip()
            }
        return result

    def get_current_commit(self, **kwargs) -> Dict[str, Any]:
        """Get current commit hash."""
        from ..utils.shell import ShellExecutor

        shell = ShellExecutor(logger=self.logger)
        result = shell.run("git rev-parse HEAD", timeout=10)

        if result["success"]:
            commit = result["output"].strip()
            return {
                "success": True,
                "commit": commit,
                "short_commit": commit[:8],
                "output": commit
            }
        return result

    def clone(self, url: str, path: str, branch: Optional[str] = None,
              depth: Optional[int] = None, **kwargs) -> Dict[str, Any]:
        """Clone repository."""
        from ..utils.shell import ShellExecutor

        error = self.validate_params(["url", "path"], {"url": url, "path": path})
        if error:
            return {"success": False, "error": error}

        shell = ShellExecutor(logger=self.logger)
        cmd = f"git clone {url} {path}"

        if branch:
            cmd += f" -b {branch}"
        if depth:
            cmd += f" --depth {depth}"

        result = shell.run(cmd, timeout=300)
        return result

    def get_diff(self, staged: bool = False, **kwargs) -> Dict[str, Any]:
        """Get diff."""
        from ..utils.shell import ShellExecutor

        shell = ShellExecutor(logger=self.logger)
        cmd = f"git diff {'--staged' if staged else ''}"
        result = shell.run(cmd, timeout=60)
        return result

    def get_remote_url(self, remote: str = "origin", **kwargs) -> Dict[str, Any]:
        """Get remote URL."""
        from ..utils.shell import ShellExecutor

        shell = ShellExecutor(logger=self.logger)
        result = shell.run(f"git remote get-url {remote}", timeout=10)

        if result["success"]:
            return {
                "success": True,
                "url": result["output"].strip(),
                "output": result["output"].strip()
            }
        return result

    def is_clean(self, **kwargs) -> Dict[str, Any]:
        """Check if working directory is clean."""
        status = self.get_status(**kwargs)
        return {
            "success": True,
            "clean": status.get("clean", False),
            "output": "Working directory is clean" if status.get("clean") else "Working directory has changes"
        }

    def get_tags(self, **kwargs) -> Dict[str, Any]:
        """Get list of tags."""
        from ..utils.shell import ShellExecutor

        shell = ShellExecutor(logger=self.logger)
        result = shell.run("git tag -l", timeout=30)

        if result["success"]:
            tags = result["output"].strip().split("\n") if result["output"].strip() else []
            return {
                "success": True,
                "tags": tags,
                "output": result["output"]
            }
        return result

    def create_tag(self, tag: str, message: Optional[str] = None, **kwargs) -> Dict[str, Any]:
        """Create a tag."""
        from ..utils.shell import ShellExecutor

        error = self.validate_params(["tag"], {"tag": tag})
        if error:
            return {"success": False, "error": error}

        shell = ShellExecutor(logger=self.logger)
        cmd = f"git tag -a {tag}"
        if message:
            cmd += f" -m '{message}'"
        result = shell.run(cmd, timeout=30)
        return result
"""
Jenkins plugin for e2e-flow framework.
Integrates with Jenkins CI/CD server.
"""

import time
from typing import Any, Dict, Optional

from .base import BasePlugin, PluginResult

try:
    import jenkins
    JENKINS_AVAILABLE = True
except ImportError:
    JENKINS_AVAILABLE = False


class JenkinsPlugin(BasePlugin):
    """Jenkins CI/CD integration plugin."""

    name = "jenkins"
    description = "Jenkins CI/CD server integration"

    def __init__(self, config, logger):
        super().__init__(config, logger)
        self._client = None

    @property
    def client(self):
        """Get Jenkins client instance."""
        if not self._client and JENKINS_AVAILABLE:
            jenkins_config = self.config.jenkins
            if jenkins_config:
                self._client = jenkins.Jenkins(
                    jenkins_config.url,
                    token=jenkins_config.credentials
                )
        return self._client

    def execute(self, **kwargs) -> Dict[str, Any]:
        """Execute Jenkins action."""
        action = kwargs.get("action", "trigger")

        if action == "trigger":
            return self.trigger_job(**kwargs)
        elif action == "status":
            return self.get_build_status(**kwargs)
        elif action == "log":
            return self.get_build_log(**kwargs)
        elif action == "wait":
            return self.wait_for_build(**kwargs)
        elif action == "list":
            return self.list_jobs(**kwargs)
        else:
            return {
                "success": False,
                "error": f"Unknown action: {action}"
            }

    def trigger_job(self, job: str, params: Optional[Dict] = None, wait: bool = False,
                    timeout: int = 3600, **kwargs) -> Dict[str, Any]:
        """
        Trigger a Jenkins job.

        Args:
            job: Job name
            params: Build parameters
            wait: Wait for build to complete
            timeout: Timeout in seconds for waiting

        Returns:
            Dictionary with build_number, build_url, and status
        """
        error = self.validate_params(["job"], {"job": job})
        if error:
            return {"success": False, "error": error}

        if not JENKINS_AVAILABLE:
            return {"success": False, "error": "python-jenkins not installed"}

        if not self.client:
            return {"success": False, "error": "Jenkins not configured"}

        self.log_execution(f"Triggering job: {job}", {"params": params})

        try:
            # Get next build number before triggering
            job_info = self.client.get_job_info(job)
            next_build_number = job_info["nextBuildNumber"]

            # Trigger the build
            if params:
                self.client.build_job(job, parameters=params)
            else:
                self.client.build_job(job)

            build_url = f"{self.config.jenkins.url}/job/{job}/{next_build_number}"

            self.logger.info(f"Build triggered: {job} #{next_build_number}")

            result = {
                "success": True,
                "output": f"Build #{next_build_number} triggered",
                "build_number": next_build_number,
                "build_url": build_url,
                "job_name": job
            }

            if wait:
                self.logger.info(f"Waiting for build to complete (timeout: {timeout}s)...")
                wait_result = self.wait_for_build(job, next_build_number, timeout)
                result["build_status"] = wait_result.get("status")
                result["success"] = wait_result.get("success", False)
                if not result["success"]:
                    result["error"] = f"Build failed with status: {result['build_status']}"

            return result

        except Exception as e:
            self.logger.exception(f"Failed to trigger job: {e}")
            return {"success": False, "error": str(e)}

    def get_build_status(self, job: str, build_number: int, **kwargs) -> Dict[str, Any]:
        """Get the status of a build."""
        if not JENKINS_AVAILABLE or not self.client:
            return {"success": False, "error": "Jenkins not available"}

        try:
            build_info = self.client.get_build_info(job, build_number)
            status = "running" if build_info["building"] else build_info.get("result", "UNKNOWN")

            return {
                "success": True,
                "status": status.lower(),
                "building": build_info["building"],
                "duration": build_info.get("duration", 0),
                "timestamp": build_info.get("timestamp", 0)
            }

        except Exception as e:
            return {"success": False, "error": str(e)}

    def get_build_log(self, job: str, build_number: int, **kwargs) -> Dict[str, Any]:
        """Get build console log."""
        if not JENKINS_AVAILABLE or not self.client:
            return {"success": False, "error": "Jenkins not available"}

        try:
            log = self.client.get_build_console_output(job, build_number)
            return {
                "success": True,
                "output": log
            }

        except Exception as e:
            return {"success": False, "error": str(e)}

    def wait_for_build(self, job: str, build_number: int, timeout: int = 3600,
                       poll_interval: int = 10, **kwargs) -> Dict[str, Any]:
        """Wait for a build to complete."""
        if not JENKINS_AVAILABLE or not self.client:
            return {"success": False, "error": "Jenkins not available"}

        start_time = time.time()

        while True:
            elapsed = time.time() - start_time
            if elapsed > timeout:
                return {
                    "success": False,
                    "error": f"Timeout waiting for build after {timeout}s"
                }

            status_result = self.get_build_status(job, build_number)
            if not status_result.get("success"):
                return status_result

            if not status_result.get("building"):
                status = status_result.get("status")
                return {
                    "success": status == "success",
                    "status": status,
                    "duration": status_result.get("duration", 0)
                }

            self.logger.debug(f"Build running... ({elapsed:.0f}s elapsed)")
            time.sleep(poll_interval)

    def list_jobs(self, **kwargs) -> Dict[str, Any]:
        """List all Jenkins jobs."""
        if not JENKINS_AVAILABLE or not self.client:
            return {"success": False, "error": "Jenkins not available"}

        try:
            jobs = self.client.get_all_jobs()
            return {
                "success": True,
                "output": "\n".join(job["name"] for job in jobs),
                "jobs": [job["name"] for job in jobs]
            }

        except Exception as e:
            return {"success": False, "error": str(e)}

    def get_last_build(self, job: str, **kwargs) -> Dict[str, Any]:
        """Get the last build number for a job."""
        if not JENKINS_AVAILABLE or not self.client:
            return {"success": False, "error": "Jenkins not available"}

        try:
            job_info = self.client.get_job_info(job)
            last_build = job_info.get("lastBuild")
            if last_build:
                return {
                    "success": True,
                    "build_number": last_build["number"],
                    "build_url": last_build["url"]
                }
            return {
                "success": True,
                "build_number": None,
                "build_url": None
            }

        except Exception as e:
            return {"success": False, "error": str(e)}
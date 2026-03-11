"""
SSH plugin for e2e-flow framework.
Provides remote execution and file transfer capabilities.
Uses paramiko for cross-platform support (Windows/Linux/macOS).
"""

import os
import stat
import subprocess
from typing import Any, Dict, Optional

from .base import BasePlugin

# Try to import paramiko, fall back to sshpass if not available
try:
    import paramiko
    PARAMIKO_AVAILABLE = True
except ImportError:
    PARAMIKO_AVAILABLE = False


class SSHPlugin(BasePlugin):
    """SSH plugin for remote operations."""

    name = "ssh"
    description = "SSH remote execution and file transfer"

    def __init__(self, config, logger):
        super().__init__(config, logger)
        self._sshpass_available = self._check_sshpass()

    def _check_sshpass(self) -> bool:
        """Check if sshpass is available (Linux fallback)."""
        try:
            result = subprocess.run(
                ["sshpass", "-V"],
                capture_output=True,
                timeout=5
            )
            return result.returncode == 0
        except:
            return False

    def _get_client(self, host: str, user: str, password: Optional[str], port: int = 22):
        """Get SSH client connection using paramiko."""
        if not PARAMIKO_AVAILABLE:
            raise ImportError("paramiko is not installed. Run: pip install paramiko")

        client = paramiko.SSHClient()
        client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        client.connect(
            hostname=host,
            port=port,
            username=user,
            password=password,
            timeout=30,
            allow_agent=True,
            look_for_keys=True
        )
        return client

    def execute(self, **kwargs) -> Dict[str, Any]:
        """Execute SSH action."""
        action = kwargs.get("action", "exec")

        if action == "exec":
            return self.remote_exec(**kwargs)
        elif action == "upload":
            return self.upload(**kwargs)
        elif action == "download":
            return self.download(**kwargs)
        else:
            return {"success": False, "error": f"Unknown action: {action}"}

    def remote_exec(
        self,
        host: str,
        user: str = "root",
        password: Optional[str] = None,
        command: str = "",
        port: int = 22,
        timeout: int = 300,
        **kwargs
    ) -> Dict[str, Any]:
        """
        Execute command on remote host.

        Args:
            host: Remote host address
            user: SSH username
            password: SSH password
            command: Command to execute
            port: SSH port
            timeout: Command timeout

        Returns:
            Dictionary with success, output, error
        """
        if not command:
            return {"success": False, "error": "No command specified"}

        self.log_execution(f"SSH exec: {host}", {"user": user, "command": command})

        # Use paramiko if available (cross-platform)
        if PARAMIKO_AVAILABLE:
            return self._exec_paramiko(host, user, password, command, port, timeout)

        # Fall back to sshpass (Linux only)
        if self._sshpass_available:
            return self._exec_sshpass(host, user, password, command, port, timeout)

        return {
            "success": False,
            "error": "No SSH method available. Install paramiko: pip install paramiko"
        }

    def _exec_paramiko(
        self,
        host: str,
        user: str,
        password: Optional[str],
        command: str,
        port: int,
        timeout: int
    ) -> Dict[str, Any]:
        """Execute using paramiko."""
        client = None
        try:
            client = self._get_client(host, user, password, port)
            stdin, stdout, stderr = client.exec_command(command, timeout=timeout)

            output = stdout.read().decode('utf-8', errors='replace')
            error = stderr.read().decode('utf-8', errors='replace')
            return_code = stdout.channel.recv_exit_status()

            return {
                "success": return_code == 0,
                "output": output,
                "error": error,
                "return_code": return_code
            }

        except paramiko.AuthenticationException:
            return {"success": False, "error": "Authentication failed"}
        except paramiko.SSHException as e:
            return {"success": False, "error": f"SSH error: {e}"}
        except Exception as e:
            return {"success": False, "error": str(e)}
        finally:
            if client:
                client.close()

    def _exec_sshpass(
        self,
        host: str,
        user: str,
        password: Optional[str],
        command: str,
        port: int,
        timeout: int
    ) -> Dict[str, Any]:
        """Execute using sshpass (Linux fallback)."""
        try:
            if password:
                ssh_cmd = [
                    "sshpass", "-p", password,
                    "ssh", "-o", "StrictHostKeyChecking=no",
                    "-o", "UserKnownHostsFile=/dev/null",
                    "-p", str(port),
                    f"{user}@{host}",
                    command
                ]
            else:
                ssh_cmd = [
                    "ssh", "-o", "StrictHostKeyChecking=no",
                    "-o", "UserKnownHostsFile=/dev/null",
                    "-p", str(port),
                    f"{user}@{host}",
                    command
                ]

            result = subprocess.run(
                ssh_cmd,
                capture_output=True,
                text=True,
                timeout=timeout
            )

            return {
                "success": result.returncode == 0,
                "output": result.stdout,
                "error": result.stderr,
                "return_code": result.returncode
            }

        except subprocess.TimeoutExpired:
            return {"success": False, "error": f"Command timeout after {timeout}s"}
        except FileNotFoundError as e:
            return {"success": False, "error": f"Command not found: {e}"}
        except Exception as e:
            return {"success": False, "error": str(e)}

    def upload(
        self,
        host: str,
        user: str = "root",
        password: Optional[str] = None,
        local_path: str = "",
        remote_path: str = "",
        port: int = 22,
        timeout: int = 300,
        **kwargs
    ) -> Dict[str, Any]:
        """
        Upload files to remote host.

        Args:
            host: Remote host address
            user: SSH username
            password: SSH password
            local_path: Local file/directory path
            remote_path: Remote destination path
            port: SSH port

        Returns:
            Dictionary with success, output, error
        """
        if not local_path or not remote_path:
            return {"success": False, "error": "local_path and remote_path required"}

        self.log_execution(f"Upload: {host}", {"local": local_path, "remote": remote_path})

        # Use paramiko if available
        if PARAMIKO_AVAILABLE:
            return self._upload_paramiko(host, user, password, local_path, remote_path, port)

        # Fall back to sshpass
        if self._sshpass_available:
            return self._upload_sshpass(host, user, password, local_path, remote_path, port, timeout)

        return {
            "success": False,
            "error": "No SSH method available. Install paramiko: pip install paramiko"
        }

    def _upload_paramiko(
        self,
        host: str,
        user: str,
        password: Optional[str],
        local_path: str,
        remote_path: str,
        port: int
    ) -> Dict[str, Any]:
        """Upload using paramiko SFTP."""
        client = None
        try:
            client = self._get_client(host, user, password, port)
            sftp = client.open_sftp()

            if os.path.isfile(local_path):
                # Upload single file
                sftp.put(local_path, remote_path)
            else:
                # Upload directory recursively
                self._upload_dir(sftp, local_path, remote_path)

            return {
                "success": True,
                "output": f"Uploaded {local_path} to {host}:{remote_path}"
            }

        except Exception as e:
            return {"success": False, "error": str(e)}
        finally:
            if client:
                client.close()

    def _upload_dir(self, sftp, local_dir: str, remote_dir: str):
        """Upload directory recursively."""
        try:
            sftp.stat(remote_dir)
        except IOError:
            # Directory doesn't exist, create it
            sftp.mkdir(remote_dir)

        for item in os.listdir(local_dir):
            local_path = os.path.join(local_dir, item)
            remote_path = f"{remote_dir}/{item}"

            if os.path.isfile(local_path):
                sftp.put(local_path, remote_path)
            else:
                self._upload_dir(sftp, local_path, remote_path)

    def _upload_sshpass(
        self,
        host: str,
        user: str,
        password: Optional[str],
        local_path: str,
        remote_path: str,
        port: int,
        timeout: int
    ) -> Dict[str, Any]:
        """Upload using sshpass and scp."""
        try:
            if password:
                scp_cmd = [
                    "sshpass", "-p", password,
                    "scp", "-o", "StrictHostKeyChecking=no",
                    "-o", "UserKnownHostsFile=/dev/null",
                    "-P", str(port),
                    "-r",
                    local_path,
                    f"{user}@{host}:{remote_path}"
                ]
            else:
                scp_cmd = [
                    "scp", "-o", "StrictHostKeyChecking=no",
                    "-o", "UserKnownHostsFile=/dev/null",
                    "-P", str(port),
                    "-r",
                    local_path,
                    f"{user}@{host}:{remote_path}"
                ]

            result = subprocess.run(
                scp_cmd,
                capture_output=True,
                text=True,
                timeout=timeout
            )

            return {
                "success": result.returncode == 0,
                "output": f"Uploaded {local_path} to {host}:{remote_path}",
                "error": result.stderr
            }

        except subprocess.TimeoutExpired:
            return {"success": False, "error": f"Upload timeout after {timeout}s"}
        except Exception as e:
            return {"success": False, "error": str(e)}

    def download(
        self,
        host: str,
        user: str = "root",
        password: Optional[str] = None,
        remote_path: str = "",
        local_path: str = "",
        port: int = 22,
        timeout: int = 300,
        **kwargs
    ) -> Dict[str, Any]:
        """Download files from remote host."""
        if not remote_path or not local_path:
            return {"success": False, "error": "remote_path and local_path required"}

        self.log_execution(f"Download: {host}", {"remote": remote_path, "local": local_path})

        if PARAMIKO_AVAILABLE:
            return self._download_paramiko(host, user, password, remote_path, local_path, port)

        if self._sshpass_available:
            return self._download_sshpass(host, user, password, remote_path, local_path, port, timeout)

        return {
            "success": False,
            "error": "No SSH method available. Install paramiko: pip install paramiko"
        }

    def _download_paramiko(
        self,
        host: str,
        user: str,
        password: Optional[str],
        remote_path: str,
        local_path: str,
        port: int
    ) -> Dict[str, Any]:
        """Download using paramiko SFTP."""
        client = None
        try:
            client = self._get_client(host, user, password, port)
            sftp = client.open_sftp()

            # Create local directory if needed
            os.makedirs(os.path.dirname(local_path) if os.path.dirname(local_path) else local_path, exist_ok=True)

            sftp.get(remote_path, local_path)

            return {
                "success": True,
                "output": f"Downloaded {host}:{remote_path} to {local_path}"
            }

        except Exception as e:
            return {"success": False, "error": str(e)}
        finally:
            if client:
                client.close()

    def _download_sshpass(
        self,
        host: str,
        user: str,
        password: Optional[str],
        remote_path: str,
        local_path: str,
        port: int,
        timeout: int
    ) -> Dict[str, Any]:
        """Download using sshpass and scp."""
        try:
            if password:
                scp_cmd = [
                    "sshpass", "-p", password,
                    "scp", "-o", "StrictHostKeyChecking=no",
                    "-o", "UserKnownHostsFile=/dev/null",
                    "-P", str(port),
                    "-r",
                    f"{user}@{host}:{remote_path}",
                    local_path
                ]
            else:
                scp_cmd = [
                    "scp", "-o", "StrictHostKeyChecking=no",
                    "-o", "UserKnownHostsFile=/dev/null",
                    "-P", str(port),
                    "-r",
                    f"{user}@{host}:{remote_path}",
                    local_path
                ]

            result = subprocess.run(
                scp_cmd,
                capture_output=True,
                text=True,
                timeout=timeout
            )

            return {
                "success": result.returncode == 0,
                "output": f"Downloaded {host}:{remote_path} to {local_path}",
                "error": result.stderr
            }

        except Exception as e:
            return {"success": False, "error": str(e)}

    def mkdir_remote(
        self,
        host: str,
        user: str = "root",
        password: Optional[str] = None,
        path: str = "",
        port: int = 22,
        **kwargs
    ) -> Dict[str, Any]:
        """Create directory on remote host."""
        return self.remote_exec(
            host=host,
            user=user,
            password=password,
            port=port,
            command=f"mkdir -p {path}"
        )
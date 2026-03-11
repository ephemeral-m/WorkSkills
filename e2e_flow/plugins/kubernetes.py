"""
Kubernetes plugin for e2e-flow framework.
Integrates with Kubernetes clusters for deployment management.
"""

import json
import time
from typing import Any, Dict, List, Optional

from .base import BasePlugin

try:
    from kubernetes import client, config
    from kubernetes.client.rest import ApiException
    K8S_AVAILABLE = True
except ImportError:
    K8S_AVAILABLE = False


class KubernetesPlugin(BasePlugin):
    """Kubernetes integration plugin."""

    name = "kubernetes"
    description = "Kubernetes cluster integration for deployments"

    def __init__(self, config, logger):
        super().__init__(config, logger)
        self._clients = {}

    def get_client(self, context: Optional[str] = None):
        """Get Kubernetes client for a context."""
        if not K8S_AVAILABLE:
            return None

        cache_key = context or "default"

        if cache_key not in self._clients:
            try:
                # Try to load from kubeconfig
                config.load_kube_config(context=context)
                api_client = client.ApiClient()
                self._clients[cache_key] = {
                    "core": client.CoreV1Api(api_client),
                    "apps": client.AppsV1Api(api_client),
                    "batch": client.BatchV1Api(api_client),
                    "custom": client.CustomObjectsApi(api_client),
                }
            except Exception as e:
                self.logger.error(f"Failed to load Kubernetes config: {e}")
                return None

        return self._clients.get(cache_key)

    def execute(self, **kwargs) -> Dict[str, Any]:
        """Execute Kubernetes action."""
        action = kwargs.get("action", "apply")

        if action == "apply":
            return self.apply_manifest(**kwargs)
        elif action == "delete":
            return self.delete_manifest(**kwargs)
        elif action == "status":
            return self.get_deployment_status(**kwargs)
        elif action == "logs":
            return self.get_pod_logs(**kwargs)
        elif action == "rollback":
            return self.rollback_deployment(**kwargs)
        elif action == "scale":
            return self.scale_deployment(**kwargs)
        elif action == "exec":
            return self.exec_in_pod(**kwargs)
        else:
            return {"success": False, "error": f"Unknown action: {action}"}

    def apply_manifest(
        self,
        context: Optional[str] = None,
        namespace: str = "default",
        manifest: Optional[str] = None,
        manifest_path: Optional[str] = None,
        **kwargs
    ) -> Dict[str, Any]:
        """
        Apply a Kubernetes manifest.

        Args:
            context: Kubernetes context
            namespace: Target namespace
            manifest: YAML/JSON manifest content
            manifest_path: Path to manifest file

        Returns:
            Dictionary with success and resource info
        """
        import yaml
        import os

        # Get manifest content
        if manifest_path and os.path.exists(manifest_path):
            with open(manifest_path, "r") as f:
                manifest_content = yaml.safe_load_all(f.read())
        elif manifest:
            manifest_content = yaml.safe_load_all(manifest)
        else:
            return {"success": False, "error": "No manifest provided"}

        clients = self.get_client(context)
        if not clients:
            return {"success": False, "error": "Kubernetes not available"}

        results = []
        try:
            for doc in manifest_content:
                if not doc:
                    continue

                kind = doc.get("kind", "").lower()
                name = doc.get("metadata", {}).get("name", "")
                ns = doc.get("metadata", {}).get("namespace", namespace)

                self.logger.info(f"Applying {kind}/{name} in {ns}")

                # Apply based on resource type
                result = self._apply_resource(clients, kind, name, ns, doc)
                results.append(result)

            return {
                "success": all(r.get("success") for r in results),
                "output": f"Applied {len(results)} resources",
                "resources": results
            }

        except Exception as e:
            self.logger.exception(f"Failed to apply manifest: {e}")
            return {"success": False, "error": str(e)}

    def _apply_resource(self, clients: dict, kind: str, name: str, namespace: str, body: dict) -> Dict[str, Any]:
        """Apply a single resource."""
        try:
            if kind == "deployment":
                try:
                    clients["apps"].read_namespaced_deployment(name, namespace)
                    clients["apps"].patch_namespaced_deployment(name, namespace, body)
                    return {"success": True, "kind": kind, "name": name, "action": "updated"}
                except ApiException as e:
                    if e.status == 404:
                        clients["apps"].create_namespaced_deployment(namespace, body)
                        return {"success": True, "kind": kind, "name": name, "action": "created"}
                    raise

            elif kind == "service":
                try:
                    clients["core"].read_namespaced_service(name, namespace)
                    clients["core"].patch_namespaced_service(name, namespace, body)
                    return {"success": True, "kind": kind, "name": name, "action": "updated"}
                except ApiException as e:
                    if e.status == 404:
                        clients["core"].create_namespaced_service(namespace, body)
                        return {"success": True, "kind": kind, "name": name, "action": "created"}
                    raise

            elif kind == "configmap":
                try:
                    clients["core"].read_namespaced_config_map(name, namespace)
                    clients["core"].patch_namespaced_config_map(name, namespace, body)
                    return {"success": True, "kind": kind, "name": name, "action": "updated"}
                except ApiException as e:
                    if e.status == 404:
                        clients["core"].create_namespaced_config_map(namespace, body)
                        return {"success": True, "kind": kind, "name": name, "action": "created"}
                    raise

            elif kind == "secret":
                try:
                    clients["core"].read_namespaced_secret(name, namespace)
                    clients["core"].patch_namespaced_secret(name, namespace, body)
                    return {"success": True, "kind": kind, "name": name, "action": "updated"}
                except ApiException as e:
                    if e.status == 404:
                        clients["core"].create_namespaced_secret(namespace, body)
                        return {"success": True, "kind": kind, "name": name, "action": "created"}
                    raise

            else:
                # Generic apply using custom objects API
                return {"success": False, "kind": kind, "name": name, "error": f"Unsupported resource type: {kind}"}

        except ApiException as e:
            return {"success": False, "kind": kind, "name": name, "error": str(e)}

    def get_deployment_status(
        self,
        context: Optional[str] = None,
        namespace: str = "default",
        name: Optional[str] = None,
        **kwargs
    ) -> Dict[str, Any]:
        """Get deployment status."""
        clients = self.get_client(context)
        if not clients:
            return {"success": False, "error": "Kubernetes not available"}

        try:
            if name:
                deployment = clients["apps"].read_namespaced_deployment(name, namespace)
                return {
                    "success": True,
                    "name": deployment.metadata.name,
                    "replicas": deployment.spec.replicas,
                    "available": deployment.status.available_replicas or 0,
                    "ready": deployment.status.ready_replicas or 0,
                    "updated": deployment.status.updated_replicas or 0,
                    "conditions": [
                        {"type": c.type, "status": c.status, "message": c.message}
                        for c in (deployment.status.conditions or [])
                    ]
                }
            else:
                deployments = clients["apps"].list_namespaced_deployment(namespace)
                return {
                    "success": True,
                    "deployments": [
                        {
                            "name": d.metadata.name,
                            "replicas": d.spec.replicas,
                            "available": d.status.available_replicas or 0
                        }
                        for d in deployments.items
                    ]
                }

        except ApiException as e:
            return {"success": False, "error": str(e)}

    def rollback_deployment(
        self,
        context: Optional[str] = None,
        namespace: str = "default",
        name: Optional[str] = None,
        revision: Optional[int] = None,
        **kwargs
    ) -> Dict[str, Any]:
        """Rollback a deployment."""
        clients = self.get_client(context)
        if not clients:
            return {"success": False, "error": "Kubernetes not available"}

        if not name:
            return {"success": False, "error": "Deployment name required"}

        try:
            # Get deployment history
            history = clients["apps"].list_namespaced_replica_set(namespace, label_selector=f"app={name}")

            if not history.items:
                return {"success": False, "error": "No history found"}

            # Sort by revision
            sorted_history = sorted(
                history.items,
                key=lambda rs: rs.metadata.annotations.get("deployment.kubernetes.io/revision", "0"),
                reverse=True
            )

            # Get the previous revision
            if revision:
                target_rs = next((rs for rs in sorted_history if
                                rs.metadata.annotations.get("deployment.kubernetes.io/revision") == str(revision)),
                               None)
            else:
                target_rs = sorted_history[1] if len(sorted_history) > 1 else None

            if not target_rs:
                return {"success": False, "error": "No revision to rollback to"}

            # Perform rollback by updating the deployment
            deployment = clients["apps"].read_namespaced_deployment(name, namespace)
            deployment.spec.template.spec = target_rs.spec.template.spec
            clients["apps"].patch_namespaced_deployment(name, namespace, deployment)

            return {
                "success": True,
                "output": f"Rolled back {name} to revision {revision or 'previous'}"
            }

        except ApiException as e:
            return {"success": False, "error": str(e)}

    def scale_deployment(
        self,
        context: Optional[str] = None,
        namespace: str = "default",
        name: str = "",
        replicas: int = 1,
        **kwargs
    ) -> Dict[str, Any]:
        """Scale a deployment."""
        clients = self.get_client(context)
        if not clients:
            return {"success": False, "error": "Kubernetes not available"}

        if not name:
            return {"success": False, "error": "Deployment name required"}

        try:
            body = {"spec": {"replicas": replicas}}
            clients["apps"].patch_namespaced_deployment_scale(name, namespace, body)
            return {
                "success": True,
                "output": f"Scaled {name} to {replicas} replicas"
            }

        except ApiException as e:
            return {"success": False, "error": str(e)}

    def get_pod_logs(
        self,
        context: Optional[str] = None,
        namespace: str = "default",
        pod_name: str = "",
        container: Optional[str] = None,
        tail_lines: int = 100,
        **kwargs
    ) -> Dict[str, Any]:
        """Get pod logs."""
        clients = self.get_client(context)
        if not clients:
            return {"success": False, "error": "Kubernetes not available"}

        if not pod_name:
            return {"success": False, "error": "Pod name required"}

        try:
            logs = clients["core"].read_namespaced_pod_log(
                pod_name,
                namespace,
                container=container,
                tail_lines=tail_lines
            )
            return {
                "success": True,
                "output": logs
            }

        except ApiException as e:
            return {"success": False, "error": str(e)}

    def exec_in_pod(
        self,
        context: Optional[str] = None,
        namespace: str = "default",
        pod_name: str = "",
        command: List[str] = None,
        **kwargs
    ) -> Dict[str, Any]:
        """Execute command in pod."""
        # This would require a WebSocket connection, which is complex
        # For now, return a message indicating use of kubectl
        return {
            "success": False,
            "error": "Direct exec not implemented. Use kubectl exec instead.",
            "suggestion": f"kubectl exec -n {namespace} {pod_name} -- {' '.join(command or [])}"
        }

    def health_check(
        self,
        context: Optional[str] = None,
        namespace: str = "default",
        name: str = "",
        timeout: int = 300,
        **kwargs
    ) -> Dict[str, Any]:
        """Wait for deployment to become healthy."""
        clients = self.get_client(context)
        if not clients:
            return {"success": False, "error": "Kubernetes not available"}

        start_time = time.time()

        while True:
            elapsed = time.time() - start_time
            if elapsed > timeout:
                return {"success": False, "error": f"Health check timeout after {timeout}s"}

            status = self.get_deployment_status(context, namespace, name)
            if status.get("success"):
                if status.get("replicas") == status.get("available"):
                    return {"success": True, "output": "Deployment is healthy"}

            time.sleep(5)

    def rollback(
        self,
        context: Optional[str] = None,
        namespace: str = "default",
        name: Optional[str] = None,
        revision: Optional[str] = None,
        **kwargs
    ) -> Dict[str, Any]:
        """
        Rollback a deployment (alias for rollback_deployment for compatibility).
        """
        # Convert revision from string if needed
        rev = int(revision) if revision else None
        return self.rollback_deployment(context, namespace, name, rev)
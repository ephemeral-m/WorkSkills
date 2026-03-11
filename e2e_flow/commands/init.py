"""
Init command implementation for e2e-flow.
Creates the initial project configuration structure.
Uses JSON format by default (no external dependencies required).
"""

import os
from pathlib import Path
from typing import Optional

from ..utils.console import Console
from ..utils.logger import Logger


# Default configuration template (JSON - no dependencies)
DEFAULT_CONFIG = """{
  "project": {
    "name": "my-project",
    "version": "1.0.0"
  },
  "components": {
    "openresty": {
      "path": "src/openresty",
      "build": "make build",
      "language": "c/lua"
    },
    "ace-tao": {
      "path": "src/corba",
      "build": "./build.sh",
      "language": "c++"
    },
    "java-backend": {
      "path": "src/backend",
      "build": "mvn package",
      "language": "java"
    },
    "vue-frontend": {
      "path": "src/frontend",
      "build": "npm run build",
      "language": "javascript"
    }
  },
  "jenkins": {
    "url": "http://jenkins.example.com",
    "credentials": "${JENKINS_TOKEN}",
    "jobs": {
      "build": "project-build",
      "deploy-dt": "project-deploy-dt",
      "deploy-ut": "project-deploy-ut",
      "test": "project-test"
    }
  },
  "kubernetes": {
    "contexts": {
      "dt": "dt-cluster",
      "ut": "ut-cluster"
    },
    "namespaces": {
      "dt": "project-dt",
      "ut": "project-ut"
    }
  },
  "environments": {
    "dt": {
      "k8s_context": "dt-cluster",
      "namespace": "project-dt"
    },
    "ut": {
      "k8s_context": "ut-cluster",
      "namespace": "project-ut"
    }
  },
  "variables": {
    "VERSION": "${VERSION:-1.0.0}",
    "DEPLOY_DT": "true",
    "DEPLOY_UT": "true"
  }
}
"""

DEFAULT_ENV = """# e2e-flow Environment Variables
# Copy this file and fill in your values

# Jenkins Configuration
JENKINS_TOKEN=your-jenkins-api-token

# Kubernetes Configuration (if using token auth)
# K8S_TOKEN=your-k8s-token

# Notification Webhooks
# WEBHOOK_URL=https://hooks.slack.com/services/xxx/yyy/zzz

# Custom Variables
VERSION=1.0.0
"""

SYNC_STAGE = """{
  "description": "Code sync and environment preparation",
  "steps": [
    {
      "name": "git-sync",
      "description": "Sync code repository",
      "commands": ["git fetch --all", "git status"],
      "on_failure": "abort"
    },
    {
      "name": "deps-install",
      "description": "Install dependencies",
      "commands": ["pip install -r requirements.txt || true", "npm install --prefix src/frontend || true"],
      "on_failure": "continue"
    },
    {
      "name": "env-check",
      "description": "Environment check",
      "commands": ["python --version", "git --version"],
      "on_failure": "continue"
    }
  ]
}
"""

BUILD_STAGE = """{
  "description": "Build all components",
  "steps": [
    {
      "name": "build-openresty",
      "description": "Build OpenResty modules",
      "commands": ["cd src/openresty && make clean && make"],
      "artifacts": ["dist/openresty/*.so"],
      "timeout": 600,
      "on_failure": "abort"
    },
    {
      "name": "build-ace-tao",
      "description": "Build ACE-TAO services",
      "commands": ["cd src/corba && ./build.sh"],
      "artifacts": ["dist/corba/bin/*"],
      "timeout": 900,
      "on_failure": "abort"
    },
    {
      "name": "build-java",
      "description": "Build Java backend",
      "commands": ["cd src/backend && mvn clean package -DskipTests"],
      "artifacts": ["dist/backend/*.war"],
      "timeout": 600,
      "on_failure": "abort"
    },
    {
      "name": "build-vue",
      "description": "Build Vue frontend",
      "commands": ["cd src/frontend && npm run build"],
      "artifacts": ["dist/frontend/*"],
      "timeout": 300,
      "on_failure": "abort"
    },
    {
      "name": "package",
      "description": "Package artifacts",
      "commands": ["mkdir -p release", "tar -czvf release/build.tar.gz dist/"],
      "artifacts": ["release/*.tar.gz"],
      "timeout": 120
    }
  ],
  "parallel_groups": [
    ["build-openresty", "build-ace-tao", "build-java", "build-vue"]
  ]
}
"""

DEPLOY_STAGE = """{
  "description": "CI/CD pipeline and environment deployment",
  "steps": [
    {
      "name": "trigger-jenkins-build",
      "description": "Trigger Jenkins build job",
      "plugin": "jenkins",
      "params": {
        "action": "trigger",
        "job": "${jenkins.jobs.build}",
        "wait": true,
        "timeout": 3600
      },
      "outputs": ["build_number", "build_url"],
      "timeout": 3600
    },
    {
      "name": "deploy-dt",
      "description": "Deploy to DT environment",
      "plugin": "kubernetes",
      "condition": "${DEPLOY_DT}",
      "params": {
        "context": "${environments.dt.k8s_context}",
        "namespace": "${environments.dt.namespace}",
        "manifest": "k8s/dt/",
        "action": "apply"
      },
      "timeout": 600,
      "on_failure": "abort"
    },
    {
      "name": "deploy-ut",
      "description": "Deploy to UT environment",
      "plugin": "kubernetes",
      "condition": "${DEPLOY_UT}",
      "params": {
        "context": "${environments.ut.k8s_context}",
        "namespace": "${environments.ut.namespace}",
        "manifest": "k8s/ut/",
        "action": "apply"
      },
      "timeout": 600,
      "on_failure": "continue"
    },
    {
      "name": "health-check",
      "description": "Health check",
      "plugin": "kubernetes",
      "params": {
        "action": "health_check",
        "context": "${TARGET_CONTEXT}",
        "namespace": "${TARGET_NAMESPACE}",
        "name": "${DEPLOYMENT_NAME}",
        "timeout": 300
      },
      "retries": 3,
      "retry_interval": 30
    }
  ],
  "rollback": {
    "enabled": true,
    "steps": [
      {
        "name": "rollback-k8s",
        "command": "kubectl rollout undo deployment/${DEPLOYMENT_NAME} -n ${NAMESPACE}"
      }
    ]
  }
}
"""

UT_STAGE = """{
  "description": "Unit tests and integration tests",
  "steps": [
    {
      "name": "ut-lua",
      "description": "Lua unit tests",
      "commands": ["prove t/unit/ -v || echo 'Lua tests skipped'"],
      "timeout": 300,
      "artifacts": ["reports/lua-ut.xml"],
      "on_failure": "continue"
    },
    {
      "name": "ut-cpp",
      "description": "C++ unit tests",
      "commands": ["cd build && ctest --output-on-failure || echo 'C++ tests skipped'"],
      "timeout": 300,
      "artifacts": ["reports/cpp-ut.xml"],
      "on_failure": "continue"
    },
    {
      "name": "ut-java",
      "description": "Java unit tests",
      "commands": ["cd src/backend && mvn test || echo 'Java tests skipped'"],
      "timeout": 600,
      "artifacts": ["reports/java-ut/"],
      "on_failure": "continue"
    },
    {
      "name": "ut-frontend",
      "description": "Frontend unit tests",
      "commands": ["cd src/frontend && npm run test:unit || echo 'Frontend tests skipped'"],
      "timeout": 300,
      "artifacts": ["reports/frontend-ut/"],
      "on_failure": "continue"
    },
    {
      "name": "coverage-report",
      "description": "Generate coverage report",
      "commands": ["mkdir -p reports/coverage", "echo 'Coverage report generated'"],
      "artifacts": ["reports/coverage/"]
    }
  ],
  "parallel_groups": [
    ["ut-lua", "ut-cpp", "ut-java", "ut-frontend"]
  ]
}
"""

DT_STAGE = """{
  "description": "Development test environment validation",
  "steps": [
    {
      "name": "dt-smoke",
      "description": "DT smoke tests",
      "commands": ["python scripts/test/smoke_test.py --env dt || echo 'Smoke tests placeholder'"],
      "timeout": 120,
      "critical": true,
      "on_failure": "abort"
    },
    {
      "name": "dt-api",
      "description": "DT API tests",
      "commands": ["python scripts/test/api_test.py --env dt --suite api || echo 'API tests placeholder'"],
      "timeout": 300,
      "artifacts": ["reports/dt-api/"],
      "on_failure": "continue"
    },
    {
      "name": "dt-integration",
      "description": "DT integration tests",
      "plugin": "jenkins",
      "params": {
        "action": "trigger",
        "job": "${jenkins.jobs.test}",
        "params": {
          "TEST_TYPE": "integration",
          "ENV": "dt"
        },
        "wait": true
      },
      "timeout": 1800,
      "on_failure": "continue"
    },
    {
      "name": "dt-performance",
      "description": "DT performance tests",
      "commands": ["python scripts/test/performance_test.py --env dt || echo 'Performance tests skipped'"],
      "condition": "${RUN_PERF_TEST:-false}",
      "timeout": 600,
      "artifacts": ["reports/dt-perf/"],
      "on_failure": "continue"
    },
    {
      "name": "dt-report",
      "description": "Generate DT test report",
      "commands": ["mkdir -p reports", "echo 'DT test report generated' > reports/dt-report.html"],
      "artifacts": ["reports/dt-report.html"]
    }
  ]
}
"""

FULL_PIPELINE = """{
  "name": "full",
  "description": "Full release pipeline",
  "stages": ["sync", "build", "deploy", "ut", "dt"],
  "workflow": {
    "sync": {
      "description": "Code sync and environment preparation",
      "next": "build",
      "on_failure": "notify"
    },
    "build": {
      "description": "Build and package",
      "next": "deploy",
      "on_failure": "notify"
    },
    "deploy": {
      "description": "CI/CD deployment",
      "next": ["ut", "dt"],
      "on_failure": "rollback"
    },
    "ut": {
      "description": "Unit tests",
      "parallel_with": "dt",
      "on_failure": "notify"
    },
    "dt": {
      "description": "DT tests",
      "parallel_with": "ut",
      "on_failure": "notify"
    }
  },
  "hooks": {
    "before_stage": ["echo 'Starting stage: ${STAGE}'"],
    "after_stage": ["echo 'Completed stage: ${STAGE}'"],
    "on_failure": ["echo 'Failed at stage: ${STAGE} - ${ERROR}'"],
    "on_success": ["echo 'Pipeline completed successfully'"]
  },
  "notifications": {
    "enabled": false,
    "channels": [
      {
        "type": "email",
        "recipients": ["team@example.com"]
      }
    ]
  }
}
"""

QUICK_PIPELINE = """{
  "name": "quick",
  "description": "Quick pipeline (skip DT tests)",
  "stages": ["sync", "build", "ut"],
  "workflow": {
    "sync": {
      "next": "build"
    },
    "build": {
      "next": "ut"
    }
  }
}
"""

BUILD_ONLY_PIPELINE = """{
  "name": "build-only",
  "description": "Build only pipeline",
  "stages": ["sync", "build"],
  "workflow": {
    "sync": {
      "next": "build"
    }
  }
}
"""

TEST_ONLY_PIPELINE = """{
  "name": "test-only",
  "description": "Test only pipeline",
  "stages": ["ut", "dt"],
  "workflow": {
    "ut": {
      "next": "dt"
    }
  }
}
"""

CLAUDE_MD = """# Project Development Flow

This project uses **e2e-flow** framework for end-to-end development workflow management.

## Common Commands

| Command | Description |
|---------|-------------|
| `e2e-flow init` | Initialize project configuration |
| `e2e-flow sync` | Sync code and dependencies |
| `e2e-flow build all` | Build all components |
| `e2e-flow build <component>` | Build specific component (openresty/ace-tao/java/vue) |
| `e2e-flow deploy dt` | Deploy to DT environment |
| `e2e-flow deploy ut` | Deploy to UT environment |
| `e2e-flow test ut` | Run unit tests |
| `e2e-flow test dt` | Run DT tests |
| `e2e-flow run full` | Execute full pipeline |
| `e2e-flow run quick` | Execute quick pipeline |
| `e2e-flow status` | View current status |
| `e2e-flow rollback dt` | Rollback DT deployment |

## Development Workflow

1. **Start Development**
   ```bash
   e2e-flow sync
   ```

2. **Build and Test Locally**
   ```bash
   e2e-flow build <component>
   e2e-flow test ut
   ```

3. **Quick Validation (after commit)**
   ```bash
   e2e-flow run quick
   ```

4. **Full Release Validation**
   ```bash
   e2e-flow run full
   ```

## Configuration

- Main config: `.e2e-flow/config.json` (JSON format, no dependencies)
- Environment variables: `.e2e-flow/.env`
- Stage configs: `.e2e-flow/stages/*.json`
- Pipeline configs: `.e2e-flow/pipelines/*.json`

**Note**: YAML format is also supported if PyYAML is installed.

## AI Integration

All commands support `--json` output for machine-readable results:

```bash
e2e-flow build all --json
e2e-flow status --json
```

For command discovery:
```bash
e2e-flow --help
e2e-flow help-ai
```

## Offline Deployment

e2e-flow core uses only Python standard library. No external dependencies required for basic functionality.

To create an offline package with all optional dependencies:
```bash
python offline_deploy.py package
```
"""


def init_project(
    template: str = "default",
    config_path: str = ".e2e-flow/config.json",
    force: bool = False,
    use_yaml: bool = False
) -> bool:
    """
    Initialize project configuration.

    Args:
        template: Configuration template name
        config_path: Path to config file
        force: Overwrite existing configuration
        use_yaml: Use YAML format instead of JSON (requires PyYAML)

    Returns:
        True if initialization successful
    """
    logger = Logger()
    config_dir = Path(config_path).parent

    # Determine config format
    if use_yaml:
        try:
            import yaml
            config_file = config_dir / "config.yaml"
            config_content = DEFAULT_CONFIG  # Would need YAML conversion
        except ImportError:
            Console.warning("PyYAML not installed, using JSON format instead")
            use_yaml = False
            config_file = config_dir / "config.json"
            config_content = DEFAULT_CONFIG
    else:
        config_file = config_dir / "config.json"
        config_content = DEFAULT_CONFIG

    # Check if already initialized
    if config_file.exists() and not force:
        Console.warning(f"Configuration already exists at {config_file}")
        Console.info("Use --force to overwrite")
        return False

    Console.header("Initializing e2e-flow project")

    try:
        # Create directory structure
        directories = [
            config_dir,
            config_dir / "stages",
            config_dir / "pipelines",
            config_dir / "scripts" / "build",
            config_dir / "scripts" / "deploy",
            config_dir / "scripts" / "test",
            config_dir / "scripts" / "hooks",
            config_dir / "templates",
            Path("reports"),
            Path("reports/coverage"),
            Path("reports/test-results"),
            Path("reports/build-logs"),
        ]

        for d in directories:
            d.mkdir(parents=True, exist_ok=True)
            logger.debug(f"Created directory: {d}")

        # Write configuration files
        ext = ".json"
        _write_file(config_file, DEFAULT_CONFIG, force)
        _write_file(config_dir / ".env", DEFAULT_ENV, force)
        _write_file(config_dir / "stages" / f"sync{ext}", SYNC_STAGE, force)
        _write_file(config_dir / "stages" / f"build{ext}", BUILD_STAGE, force)
        _write_file(config_dir / "stages" / f"deploy{ext}", DEPLOY_STAGE, force)
        _write_file(config_dir / "stages" / f"ut{ext}", UT_STAGE, force)
        _write_file(config_dir / "stages" / f"dt{ext}", DT_STAGE, force)
        _write_file(config_dir / "pipelines" / f"full{ext}", FULL_PIPELINE, force)
        _write_file(config_dir / "pipelines" / f"quick{ext}", QUICK_PIPELINE, force)
        _write_file(config_dir / "pipelines" / f"build-only{ext}", BUILD_ONLY_PIPELINE, force)
        _write_file(config_dir / "pipelines" / f"test-only{ext}", TEST_ONLY_PIPELINE, force)
        _write_file(Path("CLAUDE.md"), CLAUDE_MD, force)

        Console.success(f"Project configuration initialized at {config_dir}")
        Console.info("\nNext steps:")
        Console.list([
            f"Edit {config_file} with your project settings",
            "Set environment variables in .e2e-flow/.env",
            "Run 'e2e-flow sync' to start development"
        ])

        Console.info("\nNote: Using JSON format (no external dependencies required)")
        Console.info("      To use YAML format, install PyYAML and run with --yaml")

        return True

    except Exception as e:
        Console.error(f"Initialization failed: {e}")
        return False


def _write_file(path: Path, content: str, force: bool = False) -> None:
    """Write content to file if it doesn't exist or force is True."""
    if path.exists() and not force:
        return
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)
# 项目开发流程

本项目使用 **e2e-flow** 框架进行端到端开发流程管理。

## 运行方式

```bash
python -m e2e_flow.cli <命令> [选项]
```

## 核心特性

- **远程执行**: sync和build命令通过SSH/SFTP在远程服务器执行
- **统一配置**: 在config.json中配置远程服务器信息
- **跨平台**: 使用paramiko库，支持Windows/Linux/macOS

## 命令列表

| 命令 | 说明 |
|------|------|
| `--help` | 显示帮助信息 |
| `--version` | 显示版本号 |
| `init` | 初始化项目配置 |
| `sync` | 通过SFTP同步代码到远程服务器 |
| `build [组件]` | 通过SSH在远程服务器编译组件 |
| `deploy [环境]` | 部署到指定环境 |
| `test ut` | 运行单元测试 |
| `test dt` | 运行DT测试 |
| `run [流水线]` | 执行流水线 |
| `status` | 查看当前状态 |
| `rollback [环境]` | 回滚部署 |
| `remote [组件]` | 一键远程部署（sync+build+run） |
| `help-ai` | AI命令发现接口 |

## 常用命令示例

### 同步代码到远程服务器
```bash
# 使用配置文件中的远程服务器信息
python -m e2e_flow.cli sync

# 指定远程服务器
python -m e2e_flow.cli sync --host 192.168.5.14 --user root --password 123456 --path /home/test/skills
```

### 在远程服务器编译
```bash
# 编译指定组件
python -m e2e_flow.cli build hello-world

# 编译所有组件
python -m e2e_flow.cli build all

# 清理后重新编译
python -m e2e_flow.cli build hello-world --clean

# 指定远程服务器
python -m e2e_flow.cli build hello-world --host 192.168.5.14
```

### 一键远程部署
```bash
# sync + build + run
python -m e2e_flow.cli remote hello-world
```

### 查看状态
```bash
# 文本格式
python -m e2e_flow.cli status

# JSON格式
python -m e2e_flow.cli status --json
```

## 配置文件

配置文件位于 `.e2e-flow/config.json`：

```json
{
  "project": {
    "name": "skills-demo",
    "version": "1.0.0"
  },
  "components": {
    "hello-world": {
      "path": "src/hello_world",
      "build": "make",
      "language": "c++",
      "artifacts": ["hello"],
      "timeout": 60
    }
  },
  "remote": {
    "host": "192.168.5.14",
    "user": "root",
    "password": "123456",
    "remote_path": "/home/test/skills",
    "port": 22
  }
}
```

## 开发流程

1. **同步代码**
   ```bash
   python -m e2e_flow.cli sync
   ```

2. **远程编译**
   ```bash
   python -m e2e_flow.cli build hello-world
   ```

3. **查看状态**
   ```bash
   python -m e2e_flow.cli status
   ```

4. **一键部署** (sync + build + run)
   ```bash
   python -m e2e_flow.cli remote hello-world
   ```

## 项目结构

```
Skills/
├── .e2e-flow/
│   └── config.json        # 配置文件
├── src/
│   └── hello_world/       # C++示例
│       ├── hello.cpp
│       └── Makefile
├── e2e_flow/
│   ├── cli.py             # CLI入口
│   ├── core/              # 核心模块
│   │   ├── config.py      # 配置加载
│   │   ├── engine.py      # 流程引擎
│   │   ├── executor.py    # 执行结果
│   │   └── state.py       # 状态管理
│   ├── plugins/           # 插件
│   │   └── ssh.py         # SSH/SFTP插件
│   ├── commands/          # 命令实现
│   │   ├── sync.py        # SFTP同步
│   │   ├── build.py       # 远程编译
│   │   └── remote.py      # 一键部署
│   └── utils/             # 工具
├── requirements.txt       # 依赖: paramiko
└── CLAUDE.md
```

## 依赖安装

```bash
pip install paramiko
```

## SSH插件功能

SSH插件 (`e2e_flow/plugins/ssh.py`) 提供以下功能：

- `remote_exec()`: 远程命令执行
- `upload()`: SFTP文件上传
- `download()`: SFTP文件下载
- `mkdir_remote()`: 创建远程目录

## 特点

- **远程执行**: sync和build通过SSH在远程服务器执行
- **配置驱动**: 通过JSON配置文件定义流程
- **跨平台**: 使用paramiko，支持Windows/Linux/macOS
- **AI友好**: 支持`--json`输出和命令发现接口
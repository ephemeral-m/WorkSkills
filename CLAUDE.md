# 项目开发流程

本项目使用 **e2e-flow** 框架进行端到端开发流程管理。

## 运行方式

```bash
python -m e2e_flow.cli <命令> [选项]
```

## 命令列表

| 命令 | 说明 |
|------|------|
| `--help` | 显示帮助信息 |
| `--version` | 显示版本号 |
| `init` | 初始化项目配置 |
| `sync` | 同步代码和依赖 |
| `build [组件]` | 编译组件 |
| `deploy [环境]` | 部署到指定环境 |
| `test ut` | 运行单元测试 |
| `test dt` | 运行DT测试 |
| `run [流水线]` | 执行流水线 |
| `status` | 查看当前状态 |
| `rollback [环境]` | 回滚部署 |
| `remote [组件]` | 远程部署 |
| `help-ai` | AI命令发现接口 |

## 常用命令示例

### 查看帮助
```bash
python -m e2e_flow.cli --help
```

### 同步代码
```bash
python -m e2e_flow.cli sync
```

### 编译组件
```bash
# 编译所有组件
python -m e2e_flow.cli build all

# 编译指定组件
python -m e2e_flow.cli build hello-world
```

### 远程部署
```bash
# 使用配置文件中的远程服务器信息
python -m e2e_flow.cli remote hello-world

# 指定远程服务器
python -m e2e_flow.cli remote hello-world --host 192.168.5.14 --user root --password 123456 --path /home/test/skills
```

### 执行流水线
```bash
# 模拟执行
python -m e2e_flow.cli run quick --dry-run

# 实际执行
python -m e2e_flow.cli run quick
```

### 查看状态
```bash
# 文本格式
python -m e2e_flow.cli status

# JSON格式
python -m e2e_flow.cli status --json
```

## 配置文件

配置文件位于 `.e2e-flow/` 目录：

```
.e2e-flow/
├── config.json      # 主配置文件
├── .env             # 环境变量
├── state.json       # 状态文件（自动生成）
├── stages/          # 阶段配置
│   ├── sync.json
│   ├── build.json
│   ├── deploy.json
│   ├── ut.json
│   └── dt.json
└── pipelines/       # 流水线配置
    ├── full.json
    └── quick.json
```

## 配置示例

### 主配置 (config.json)

```json
{
  "project": {
    "name": "my-project",
    "version": "1.0.0"
  },
  "components": {
    "hello-world": {
      "path": "src/hello_world",
      "build": "make",
      "language": "c++"
    }
  },
  "remote": {
    "host": "192.168.5.14",
    "user": "root",
    "password": "123456",
    "remote_path": "/home/test/skills"
  }
}
```

## 开发流程

1. **开始开发**
   ```bash
   python -m e2e_flow.cli sync
   ```

2. **本地编译测试**
   ```bash
   python -m e2e_flow.cli build hello-world
   python -m e2e_flow.cli test ut
   ```

3. **提交后验证**
   ```bash
   python -m e2e_flow.cli run quick --dry-run
   ```

4. **远程部署**
   ```bash
   python -m e2e_flow.cli remote hello-world
   ```

## 项目结构

```
e2e_flow/
├── cli.py           # CLI入口
├── core/            # 核心模块
│   ├── config.py    # 配置加载
│   ├── engine.py    # 流程引擎
│   ├── executor.py  # 执行结果
│   └── state.py     # 状态管理
├── plugins/         # 插件
│   ├── git.py       # Git操作
│   ├── jenkins.py   # Jenkins集成
│   ├── kubernetes.py # K8s集成
│   └── ssh.py       # SSH远程操作
├── commands/        # 命令实现
│   ├── init.py
│   ├── sync.py
│   ├── build.py
│   ├── deploy.py
│   ├── test.py
│   └── remote.py    # 远程部署
└── utils/           # 工具
    ├── console.py   # 控制台输出
    ├── logger.py    # 日志
    └── shell.py     # Shell执行
```

## 特点

- **零依赖**: 核心功能仅使用Python标准库
- **配置驱动**: 通过JSON/YAML配置文件定义流程
- **可扩展**: 支持插件机制扩展功能
- **AI友好**: 支持`--json`输出和命令发现接口
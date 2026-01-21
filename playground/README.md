# EvoMaster Playground 开发指南

本文档为想要使用 EvoMaster 框架搭建自己系统的开发者提供详细的指导。通过分析 `minimal` 和 `minimal_multi_agent` 两个示例，我们将深入理解框架的代码继承和复用机制。

## 目录

- [框架概述](#框架概述)
- [架构设计](#架构设计)
- [代码继承与复用机制](#代码继承与复用机制)
- [快速开始：创建你的第一个 Playground](#快速开始创建你的第一个-playground)
- [单智能体 Playground（基于 minimal）](#单智能体-playground基于-minimal)
- [多智能体 Playground（基于 minimal_multi_agent）](#多智能体-playground基于-minimal_multi_agent)
- [配置文件详解](#配置文件详解)
- [高级定制](#高级定制)
- [最佳实践](#最佳实践)

---

## 框架概述

EvoMaster 是一个基于 LLM 的自主科学发现框架。Playground 是框架的核心抽象，用于定义特定任务的工作流。

### 核心组件

1. **BasePlayground**: 所有 Playground 的基类，提供通用的生命周期管理
2. **BaseExp**: 实验基类，定义单次实验的执行逻辑
3. **Agent**: 智能体，负责与 LLM 交互和执行任务
4. **Session**: 执行环境（本地或 Docker）
5. **Tools**: 工具注册表，提供文件操作、命令执行等功能

### 目录结构约定

```
EvoMaster/
├── playground/              # 所有 playground 实现
│   ├── minimal/            # 单智能体示例
│   │   ├── core/
│   │   │   ├── __init__.py
│   │   │   └── playground.py
│   │   └── prompts/        # 提示词文件
│   │       ├── system_prompt.txt
│   │       └── user_prompt.txt
│   └── minimal_multi_agent/ # 多智能体示例
│       ├── core/
│       │   ├── __init__.py
│       │   ├── playground.py
│       │   └── exp.py      # 自定义 Exp 类
│       └── prompts/
│           ├── planning_system_prompt.txt
│           ├── planning_user_prompt.txt
│           ├── coding_system_prompt.txt
│           └── coding_user_prompt.txt
├── configs/
│   └── agent/
│       ├── minimal/
│       │   └── config.yaml
│       └── minimal_multi_agent/
│           └── config.yaml
└── evomaster/
    └── core/
        ├── playground.py    # BasePlayground 基类
        └── exp.py           # BaseExp 基类
```

---

## 架构设计

### 继承层次

```
BasePlayground (基类)
    ├── MinimalPlayground (单智能体，几乎完全使用默认实现)
    └── MultiAgentPlayground (多智能体，覆盖 setup() 和 _create_exp())

BaseExp (基类)
    └── MultiAgentExp (多智能体实验，覆盖 run() 和 save_results())
```

### 生命周期流程

```
初始化 (__init__)
    ↓
设置运行目录 (set_run_dir) - 可选
    ↓
运行 (run)
    ├── 设置 (setup)
    │   ├── 准备 LLM 配置 (_setup_llm_config)
    │   ├── 创建 Session (_setup_session)
    │   ├── 创建工具 (_setup_tools)
    │   └── 创建 Agent(s) (_create_agent)
    ├── 创建实验 (_create_exp)
    ├── 执行实验 (exp.run)
    └── 保存结果 (exp.save_results)
    ↓
清理 (cleanup)
```

---

## 代码继承与复用机制

### 1. BasePlayground 提供的可复用方法

`BasePlayground` 提供了大量可复用的方法，子类可以直接调用：

#### 核心设置方法

- `_setup_llm_config()`: 准备 LLM 配置字典
- `_setup_session()`: 创建并打开 Session（本地或 Docker）
- `_setup_tools()`: 创建工具注册表并初始化 MCP 工具
- `_create_agent()`: 创建单个 Agent 实例（每个 Agent 使用独立的 LLM 实例）

#### 辅助方法

- `_get_output_config()`: 获取 LLM 输出配置
- `_setup_mcp_tools()`: 初始化 MCP 工具
- `_update_workspace_path()`: 动态更新工作空间路径
- `_setup_logging()`: 设置日志文件

### 2. MinimalPlayground 的极简实现

`MinimalPlayground` 展示了最简单的使用方式：

```python
@register_playground("minimal")
class MinimalPlayground(BasePlayground):
    def __init__(self, config_dir: Path = None, config_path: Path = None):
        if config_path is None and config_dir is None:
            config_dir = Path(__file__).parent.parent.parent.parent / "configs" / "agent" / "minimal"
        super().__init__(config_dir=config_dir, config_path=config_path)
        self.logger = logging.getLogger(self.__class__.__name__)
```

**关键点**：
- 只覆盖 `__init__` 方法，设置默认配置目录
- 完全使用 `BasePlayground` 的默认实现
- 使用 `@register_playground` 装饰器注册

### 3. MultiAgentPlayground 的扩展实现

`MultiAgentPlayground` 展示了如何扩展基类功能：

#### 覆盖 `setup()` 方法

```python
def setup(self) -> None:
    """初始化所有组件
    
    覆盖基类方法，复用基类的公共方法来创建多个Agent。
    每个Agent使用独立的LLM实例，确保日志记录独立。
    """
    # 1. 复用基类方法准备 LLM 配置
    llm_config_dict = self._setup_llm_config()
    
    # 2. 复用基类方法创建 Session
    self._setup_session()
    
    # 3. 复用基类方法创建工具
    self._setup_tools()
    
    # 4. 创建多个 Agent（复用 _create_agent 方法）
    agents_config = getattr(self.config, 'agents', {})
    
    if 'planning' in agents_config:
        self.planning_agent = self._create_agent(
            name="planning",
            agent_config=agents_config['planning'],
            enable_tools=agents_config['planning'].get('enable_tools', False),
            llm_config_dict=llm_config_dict,
        )
    
    if 'coding' in agents_config:
        self.coding_agent = self._create_agent(
            name="coding",
            agent_config=agents_config['coding'],
            enable_tools=agents_config['coding'].get('enable_tools', True),
            llm_config_dict=llm_config_dict,
        )
```

**关键点**：
- 复用基类的 `_setup_llm_config()`, `_setup_session()`, `_setup_tools()` 方法
- 多次调用 `_create_agent()` 创建多个 Agent
- 每个 Agent 使用独立的 LLM 实例（通过 `llm_config_dict` 参数）

#### 覆盖 `_create_exp()` 方法

```python
def _create_exp(self):
    """创建多智能体实验实例
    
    覆盖基类方法，创建 MultiAgentExp 实例。
    """
    exp = MultiAgentExp(
        planning_agent=self.planning_agent,
        coding_agent=self.coding_agent,
        config=self.config
    )
    if self.run_dir:
        exp.set_run_dir(self.run_dir)
    return exp
```

#### 覆盖 `run()` 方法（可选）

```python
def run(self, task_description: str, output_file: str | None = None) -> dict:
    """运行工作流（覆盖基类方法）"""
    try:
        self.setup()
        exp = self._create_exp()
        # ... 自定义执行逻辑 ...
        return result
    finally:
        self.cleanup()
```

### 4. MultiAgentExp 的扩展实现

`MultiAgentExp` 继承 `BaseExp`，覆盖核心方法：

```python
class MultiAgentExp(BaseExp):
    def __init__(self, planning_agent, coding_agent, config):
        # 为了兼容基类，传入第一个agent
        super().__init__(planning_agent, config)
        self.planning_agent = planning_agent
        self.coding_agent = coding_agent
    
    def run(self, task_description: str, task_id: str = "exp_001") -> dict:
        """运行多智能体实验
        
        工作流：
        1. Planning Agent分析任务并制定计划
        2. Coding Agent根据计划执行代码任务
        """
        # Step 1: Planning Agent
        planning_trajectory = self.planning_agent.run(planning_task)
        planning_result = self._extract_agent_response(planning_trajectory)
        
        # Step 2: Coding Agent（使用 planning_result）
        self.coding_agent._prompt_format_kwargs.update({
            'planning_result': planning_result
        })
        coding_trajectory = self.coding_agent.run(coding_task)
        
        return results
    
    def save_results(self, output_file: str):
        """保存实验结果
        
        覆盖基类方法，支持多agent轨迹的保存格式。
        """
        # 自定义保存逻辑，将多个轨迹分别保存
```

**关键点**：
- 继承 `BaseExp`，复用基类的初始化逻辑
- 覆盖 `run()` 方法实现多智能体协作流程
- 覆盖 `save_results()` 方法自定义结果保存格式

---

## 快速开始：创建你的第一个 Playground

### 步骤 1: 创建目录结构

```bash
mkdir -p playground/my_playground/core
mkdir -p playground/my_playground/prompts
mkdir -p configs/agent/my_playground
```

### 步骤 2: 创建 Playground 类

创建 `playground/my_playground/core/playground.py`:

```python
"""My Playground 实现"""

import logging
from pathlib import Path

from evomaster.core import BasePlayground, register_playground


@register_playground("my_playground")
class MyPlayground(BasePlayground):
    """我的自定义 Playground"""

    def __init__(self, config_dir: Path = None, config_path: Path = None):
        """初始化 MyPlayground

        Args:
            config_dir: 配置目录路径，默认为 configs/agent/my_playground/
            config_path: 配置文件完整路径（如果提供，会覆盖 config_dir）
        """
        if config_path is None and config_dir is None:
            # 默认配置目录
            config_dir = Path(__file__).parent.parent.parent.parent / "configs" / "agent" / "my_playground"

        super().__init__(config_dir=config_dir, config_path=config_path)
        self.logger = logging.getLogger(self.__class__.__name__)
```

创建 `playground/my_playground/core/__init__.py`:

```python
"""My Playground Core"""
```

### 步骤 3: 创建提示词文件

创建 `playground/my_playground/prompts/system_prompt.txt`:

```
你是一个自主科学发现智能体（EvoMaster）。

你的目标是通过循环迭代实验来发现科学规律。

可用工具：
- execute_bash: 执行 bash 命令进行计算或处理
- view: 查看文件内容
- create: 创建新文件
- edit: 编辑文件
- think: 思考和分析
- finish: 任务完成

工作流程：
1. 理解任务需求
2. 制定实验计划
3. 执行实验
4. 分析结果
5. 得出结论

请用中文思考和输出。
```

创建 `playground/my_playground/prompts/user_prompt.txt`:

```
请完成以下任务：

任务 ID：{task_id}
任务类型：{task_type}
描述：{description}

附加信息：
{input_data}
```

### 步骤 4: 创建配置文件

创建 `configs/agent/my_playground/config.yaml`:

```yaml
# My Playground 配置文件

# LLM 配置
llm:
  openai:
    provider: "openai"
    model: "gpt-4"
    api_key: "your-api-key"
    base_url: "https://api.openai.com/v1"
    temperature: 0.7
    max_tokens: 16384
  default: "openai"

# Agent 配置（单智能体模式）
agent:
  llm: "openai"
  max_turns: 50
  enable_tools: true
  
  context:
    max_tokens: 128000
    truncation_strategy: "latest_half"
    preserve_system_messages: true
    preserve_recent_turns: 5
  
  # 提示词配置（相对于 playground/my_playground/）
  system_prompt_file: "prompts/system_prompt.txt"
  user_prompt_file: "prompts/user_prompt.txt"

# Session 配置
session:
  type: "local"
  local:
    working_dir: "./playground/my_playground/workspace"
    timeout: 60

# 日志配置
logging:
  level: "INFO"
  format: "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
  console: true
```

### 步骤 5: 运行你的 Playground

```bash
python run.py --agent my_playground --task "你的任务描述"
```

---

## 单智能体 Playground（基于 minimal）

### 完整代码示例

参考 `playground/minimal/core/playground.py`:

```python
@register_playground("minimal")
class MinimalPlayground(BasePlayground):
    def __init__(self, config_dir: Path = None, config_path: Path = None):
        if config_path is None and config_dir is None:
            config_dir = Path(__file__).parent.parent.parent.parent / "configs" / "agent" / "minimal"
        super().__init__(config_dir=config_dir, config_path=config_path)
        self.logger = logging.getLogger(self.__class__.__name__)
```

### 配置要点

在 `config.yaml` 中使用 `agent:` 配置单个 Agent：

```yaml
agent:
  llm: "openai"
  max_turns: 50
  enable_tools: true
  system_prompt_file: "prompts/system_prompt.txt"
  user_prompt_file: "prompts/user_prompt.txt"
```

### 工作流程

1. `BasePlayground.setup()` 自动检测到 `agent:` 配置
2. 创建单个 Agent 实例
3. `BasePlayground._create_exp()` 创建 `BaseExp` 实例
4. `BaseExp.run()` 执行单智能体任务

---

## 多智能体 Playground（基于 minimal_multi_agent）

### 完整代码示例

#### 1. Playground 类

参考 `playground/minimal_multi_agent/core/playground.py`:

```python
@register_playground("minimal_multi_agent")
class MultiAgentPlayground(BasePlayground):
    def __init__(self, config_dir: Path = None, config_path: Path = None):
        if config_path is None and config_dir is None:
            config_dir = Path(__file__).parent.parent.parent.parent / "configs" / "agent" / "minimal_multi_agent"
        super().__init__(config_dir=config_dir, config_path=config_path)
        self.logger = logging.getLogger(self.__class__.__name__)
        
        # 存储多个Agent
        self.planning_agent = None
        self.coding_agent = None
        self.mcp_manager = None
    
    def setup(self) -> None:
        """覆盖基类方法，创建多个Agent"""
        # 复用基类方法
        llm_config_dict = self._setup_llm_config()
        self._setup_session()
        self._setup_tools()
        
        # 创建多个Agent
        agents_config = getattr(self.config, 'agents', {})
        
        if 'planning' in agents_config:
            self.planning_agent = self._create_agent(
                name="planning",
                agent_config=agents_config['planning'],
                enable_tools=agents_config['planning'].get('enable_tools', False),
                llm_config_dict=llm_config_dict,
            )
        
        if 'coding' in agents_config:
            self.coding_agent = self._create_agent(
                name="coding",
                agent_config=agents_config['coding'],
                enable_tools=agents_config['coding'].get('enable_tools', True),
                llm_config_dict=llm_config_dict,
            )
    
    def _create_exp(self):
        """覆盖基类方法，创建 MultiAgentExp"""
        exp = MultiAgentExp(
            planning_agent=self.planning_agent,
            coding_agent=self.coding_agent,
            config=self.config
        )
        if self.run_dir:
            exp.set_run_dir(self.run_dir)
        return exp
```

#### 2. Exp 类

参考 `playground/minimal_multi_agent/core/exp.py`:

```python
class MultiAgentExp(BaseExp):
    def __init__(self, planning_agent, coding_agent, config):
        super().__init__(planning_agent, config)
        self.planning_agent = planning_agent
        self.coding_agent = coding_agent
    
    def run(self, task_description: str, task_id: str = "exp_001") -> dict:
        """多智能体协作流程"""
        # Step 1: Planning Agent
        planning_task = TaskInstance(
            task_id=f"{task_id}_planning",
            task_type="planning",
            description=task_description,
        )
        planning_trajectory = self.planning_agent.run(planning_task)
        planning_result = self._extract_agent_response(planning_trajectory)
        
        # Step 2: Coding Agent（使用 planning_result）
        self.coding_agent._prompt_format_kwargs.update({
            'planning_result': planning_result
        })
        coding_task = TaskInstance(
            task_id=f"{task_id}_coding",
            task_type="coding",
            description=task_description,
        )
        coding_trajectory = self.coding_agent.run(coding_task)
        
        return results
```

### 配置要点

在 `config.yaml` 中使用 `agents:` 配置多个 Agent：

```yaml
agents:
  planning:
    llm: "openai"
    max_turns: 10
    enable_tools: false
    system_prompt_file: "prompts/planning_system_prompt.txt"
    user_prompt_file: "prompts/planning_user_prompt.txt"
  
  coding:
    llm: "openai"
    max_turns: 50
    enable_tools: true
    system_prompt_file: "prompts/coding_system_prompt.txt"
    user_prompt_file: "prompts/coding_user_prompt.txt"
```

### 提示词参数传递

在 `coding_user_prompt.txt` 中使用 `{planning_result}` 占位符：

```
请根据以下规划执行代码任务：

任务描述：{description}

Planning Agent的规划：
{planning_result}
```

在 `MultiAgentExp.run()` 中动态设置：

```python
self.coding_agent._prompt_format_kwargs.update({
    'planning_result': planning_result
})
```

---

## 配置文件详解

### 基本结构

```yaml
# LLM 配置
llm:
  openai:
    provider: "openai"
    model: "gpt-4"
    api_key: "your-api-key"
    base_url: "https://api.openai.com/v1"
    temperature: 0.7
    max_tokens: 16384
  default: "openai"

# 单智能体配置
agent:
  llm: "openai"
  max_turns: 50
  enable_tools: true
  system_prompt_file: "prompts/system_prompt.txt"
  user_prompt_file: "prompts/user_prompt.txt"

# 多智能体配置（与 agent 二选一）
agents:
  agent1:
    llm: "openai"
    max_turns: 50
    enable_tools: true
    system_prompt_file: "prompts/agent1_system_prompt.txt"
    user_prompt_file: "prompts/agent1_user_prompt.txt"

# Session 配置
session:
  type: "local"  # 或 "docker"
  local:
    working_dir: "./workspace"
    timeout: 60

# 日志配置
logging:
  level: "INFO"
  format: "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
  console: true
```

### 提示词文件路径

提示词文件路径可以是：

1. **绝对路径**: `/path/to/prompt.txt`
2. **相对路径（相对于 playground 目录）**: `prompts/system_prompt.txt`

框架会自动解析相对路径：

```python
playground_base = Path(str(self.config_dir).replace("configs/agent", "playground"))
system_prompt_file = str((playground_base / prompt_path).resolve())
```

### Agent 配置参数

- `llm`: 使用的 LLM 配置名称（对应 `llm:` 下的键）
- `max_turns`: 最大对话轮数
- `enable_tools`: 是否启用工具调用
- `context`: 上下文管理配置
  - `max_tokens`: 最大上下文长度
  - `truncation_strategy`: 截断策略（如 "latest_half"）
  - `preserve_system_messages`: 是否保留系统消息
  - `preserve_recent_turns`: 保留最近 N 轮对话
- `system_prompt_file`: 系统提示词文件路径
- `user_prompt_file`: 用户提示词文件路径
- `prompt_format_kwargs`: 提示词格式化参数字典（可选）

---

## 高级定制

### 1. 自定义 Exp 类

如果你需要自定义实验逻辑，创建自己的 Exp 类：

```python
from evomaster.core.exp import BaseExp

class MyExp(BaseExp):
    def run(self, task_description: str, task_id: str = "exp_001") -> dict:
        """自定义执行逻辑"""
        # 你的自定义逻辑
        task = TaskInstance(
            task_id=task_id,
            task_type="custom",
            description=task_description,
        )
        trajectory = self.agent.run(task)
        return {"trajectory": trajectory, "status": trajectory.status}
    
    def save_results(self, output_file: str):
        """自定义保存格式"""
        # 你的自定义保存逻辑
        pass
```

在 Playground 中使用：

```python
def _create_exp(self):
    return MyExp(self.agent, self.config)
```

### 2. 覆盖 setup() 方法

如果需要额外的初始化逻辑：

```python
def setup(self) -> None:
    """自定义初始化"""
    # 先调用基类方法
    super().setup()
    
    # 你的额外初始化逻辑
    self.custom_component = CustomComponent()
```

### 3. 覆盖 run() 方法

如果需要完全自定义运行流程：

```python
def run(self, task_description: str, output_file: str | None = None) -> dict:
    """完全自定义运行流程"""
    try:
        self.setup()
        # 你的自定义逻辑
        result = self.custom_run_logic(task_description)
        
        if output_file:
            self.save_custom_results(output_file, result)
        
        return result
    finally:
        self.cleanup()
```

### 4. 使用 MCP 工具

在配置文件中启用 MCP：

```yaml
mcp:
  config_file: "mcp_config.json"
  enabled: true
```

框架会自动加载并注册 MCP 工具。

### 5. 使用 Docker Session

```yaml
session:
  type: "docker"
  docker:
    image: "evomaster/base:latest"
    working_dir: "/workspace"
    volumes:
      "./workspace": "/workspace"
    memory_limit: "8g"
    cpu_limit: 4.0
    gpu_devices: "0"
    auto_remove: false
```

---

## 最佳实践

### 1. 代码复用

- **优先使用基类方法**: 尽量复用 `BasePlayground` 提供的 `_setup_*` 方法
- **最小化覆盖**: 只覆盖必要的方法，保持代码简洁
- **调用 super()**: 覆盖方法时，先调用 `super()` 方法

### 2. 配置管理

- **使用默认配置目录**: 在 `__init__` 中设置默认配置目录路径
- **支持配置覆盖**: 同时支持 `config_dir` 和 `config_path` 参数
- **相对路径**: 提示词文件使用相对路径，便于维护

### 3. 日志记录

- **使用类名作为 logger 名称**: `self.logger = logging.getLogger(self.__class__.__name__)`
- **记录关键步骤**: 在 `setup()`, `run()` 等关键方法中记录日志

### 4. 错误处理

- **使用 try-finally**: 在 `run()` 方法中使用 `try-finally` 确保 `cleanup()` 被调用
- **异常传播**: 让异常自然传播，不要吞掉异常

### 5. 多智能体设计

- **独立 LLM 实例**: 每个 Agent 使用独立的 LLM 实例（通过 `llm_config_dict` 参数）
- **共享 Session**: 所有 Agent 共享同一个 Session
- **共享工具**: 所有 Agent 共享同一个工具注册表
- **参数传递**: 使用 `_prompt_format_kwargs` 在 Agent 之间传递数据

### 6. 提示词设计

- **分离系统提示词和用户提示词**: 便于维护和版本控制
- **使用占位符**: 在用户提示词中使用 `{variable}` 占位符
- **动态参数**: 通过 `prompt_format_kwargs` 动态设置参数

### 7. 测试和调试

- **使用 run_dir**: 设置 `run_dir` 以便保存日志和轨迹
- **查看日志**: 检查 `run_dir/logs/` 下的日志文件
- **查看轨迹**: 检查 `run_dir/trajectories/` 下的轨迹文件

---

## 总结

通过分析 `minimal` 和 `minimal_multi_agent` 两个示例，我们了解到：

1. **单智能体 Playground**: 只需继承 `BasePlayground`，设置默认配置目录即可
2. **多智能体 Playground**: 需要覆盖 `setup()` 和 `_create_exp()` 方法，创建多个 Agent 和自定义 Exp
3. **代码复用**: 大量复用基类的 `_setup_*` 和 `_create_agent()` 方法
4. **配置驱动**: 通过配置文件灵活控制 Agent 行为

遵循这些模式和最佳实践，你可以快速构建自己的 Playground 系统。

---

## 参考资源

- `playground/minimal/`: 单智能体示例
- `playground/minimal_multi_agent/`: 多智能体示例
- `evomaster/core/playground.py`: BasePlayground 实现
- `evomaster/core/exp.py`: BaseExp 实现
- `configs/agent/minimal/config.yaml`: 单智能体配置示例
- `configs/agent/minimal_multi_agent/config.yaml`: 多智能体配置示例

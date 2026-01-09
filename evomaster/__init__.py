"""EvoMaster - 科学实验迭代 Agent 系统

EvoMaster 是一个用于迭代完成科学实验任务的 Agent 系统，
主要针对 MLE、Phys、Embody 等科学实验场景。

核心组件（三层架构）：
- agent: 智能体（包含 Session、Tools）
- env: 环境（集群调度、Docker 沙箱）
- skills: 技能（Knowledge、Operator）
"""

__version__ = "0.1.0"

# 从 agent 模块导出常用类
from evomaster.agent import (
    # Agent
    BaseAgent,
    SimpleAgent,
    AgentConfig,
    # Types
    Dialog,
    Message,
    Trajectory,
    TaskInstance,
    # Session
    BaseSession,
    SessionConfig,
    DockerSession,
    DockerSessionConfig,
    # Tools
    BaseTool,
    ToolRegistry,
    create_default_registry,
)

__all__ = [
    # Agent
    "BaseAgent",
    "SimpleAgent",
    "AgentConfig",
    # Types
    "Dialog",
    "Message",
    "Trajectory",
    "TaskInstance",
    # Session
    "BaseSession",
    "SessionConfig",
    "DockerSession",
    "DockerSessionConfig",
    # Tools
    "BaseTool",
    "ToolRegistry",
    "create_default_registry",
]

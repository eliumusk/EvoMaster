"""EvoMaster Env 模块

Env 是 EvoMaster 的环境组件，负责：
- 可执行沙盒（Docker）
- 集群调度（k8s、ray、skypilot）
- 资源管理

当前实现了简易的本地环境方案。
"""

from .base import BaseEnv, EnvConfig
from .local import LocalEnv, LocalEnvConfig

__all__ = [
    "BaseEnv",
    "EnvConfig",
    "LocalEnv",
    "LocalEnvConfig",
]


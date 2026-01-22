"""Agent Builder Playground - 继承 BasePlayground

针对 Agent 生成场景的定制化 Playground 实现。
"""

import logging
from pathlib import Path

from evomaster.core import BasePlayground, register_playground


@register_playground("agent-builder")
class AgentBuilderPlayground(BasePlayground):
    """Agent Builder Playground

    继承 BasePlayground，针对自动生成 playground 的场景进行定制。

    当前使用默认实现：
    - 使用 BasePlayground 的 run() 方法
    - 使用 BaseExp 进行实验
    - 不需要自定义初始化逻辑

    如果未来需要自定义：
    - 覆盖 setup() 添加额外初始化
    - 覆盖 _create_exp() 使用自定义 Exp 类
    """

    def __init__(self, config_dir: Path = None, config_path: Path = None):
        """初始化 AgentBuilderPlayground

        Args:
            config_dir: 配置目录路径，默认为 configs/agent/agent-builder/
            config_path: 配置文件完整路径（如果提供，会覆盖 config_dir）
        """
        if config_path is None and config_dir is None:
            # 配置目录在 configs/agent/agent-builder/
            config_dir = Path(__file__).parent.parent.parent.parent / "configs" / "agent" / "agent-builder"

        super().__init__(config_dir=config_dir, config_path=config_path)
        self.logger = logging.getLogger(self.__class__.__name__)

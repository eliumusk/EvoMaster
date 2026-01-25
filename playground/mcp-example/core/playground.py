"""MCP Example Playground 实现

展示如何在 EvoMaster 中使用 MCP (Model Context Protocol) 工具。
"""

import logging
from pathlib import Path

from evomaster.core import BasePlayground, register_playground


@register_playground("mcp-example")
class McpExamplePlayground(BasePlayground):
    """MCP Example Playground

    展示如何在 EvoMaster 中使用 MCP 工具。
    当前使用默认的 BasePlayground 行为，MCP 配置通过 config.yaml 管理。

    MCP 工具配置：
        在 configs/agent/mcp-example/config.yaml 中配置 mcp_servers，
        BasePlayground 会自动加载并初始化这些 MCP 服务。

    使用方式：
        # 通过统一入口
        python run.py --agent mcp-example --task "使用 MCP 工具"

        # 或使用独立入口
        python playground/mcp-example/main.py
    """

    def __init__(self, config_dir: Path = None, config_path: Path = None):
        """初始化 McpExamplePlayground

        Args:
            config_dir: 配置目录路径，默认为 configs/agent/mcp-example/
            config_path: 配置文件完整路径（如果提供，会覆盖 config_dir）
        """
        if config_path is None and config_dir is None:
            # 默认配置目录
            config_dir = Path(__file__).parent.parent.parent.parent / "configs" / "agent" / "mcp-example"

        super().__init__(config_dir=config_dir, config_path=config_path)
        self.logger = logging.getLogger(self.__class__.__name__)

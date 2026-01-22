"""MCP Tools 使用示例

展示如何在 EvoMaster 中使用 MCP 工具。
"""

import logging
import sys
from pathlib import Path

# 添加项目根目录到 Python 路径，以便导入 evomaster 模块
project_root = Path(__file__).parent.parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from evomaster.core import BasePlayground


def setup_logging():
    """配置日志"""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )


def main():
    """主入口函数"""
    setup_logging()
    logger = logging.getLogger(__name__)

    # 定义任务：使用 MCP 工具
    # task = """
    # 使用可用的工具完成以下任务：

    # 1. 列出当前工作目录的文件
    # 2. 创建一个名为 test.txt 的文件，内容为 "Hello from MCP!"
    # 3. 读取该文件内容验证
    # 4. 总结完成的操作

    # 请使用可用的工具（包括 MCP 工具）完成这些操作。
    # """
    task = """
    使用可用的工具完成以下任务：

    1. 调用 stock-analysis_getStockQuote，查询印度股票 “RELIANCE.NS” 的当前报价（symbol="RELIANCE.NS"）。
    2. 将返回的原始内容保存到本地文件 stock.txt 中
    3. 读取该文件内容验证
    4. 总结完成的操作

    请使用可用的工具（包括 MCP 工具）完成这些操作。
    """

    try:
        logger.info("Starting MCP Tools Example")
        logger.info("=" * 60)

        # 配置目录在 configs/agent/mcp-example/
        config_dir = Path(__file__).parent.parent.parent / "configs" / "agent" / "mcp-example"

        # 创建 Playground
        playground = BasePlayground(config_dir=config_dir)

        # 运行实验
        result = playground.run(
            task_description=task,
            output_file="mcp_results.json",
        )

        # 输出结果
        logger.info("=" * 60)
        logger.info(f"Task Status: {result['status']}")
        logger.info(f"Total Steps: {result['steps']}")
        logger.info("Experiment completed successfully!")

        return 0

    except Exception as e:
        logger.error(f"Error: {e}", exc_info=True)
        return 1


if __name__ == "__main__":
    import sys
    sys.exit(main())

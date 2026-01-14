"""Minimal Playground - 最小化演示

展示如何用最少代码实现自主科学发现智能体。
配置全部在 config.yaml 中。
"""

import logging
from pathlib import Path

from evomaster.core import BasePlayground


def setup_logging():
    """配置日志"""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )


def main():
    """主入口函数

    只需要：
    1. 定义任务
    2. 创建 Playground
    3. 运行
    """
    setup_logging()
    logger = logging.getLogger(__name__)

    # 定义要发现的任务
    task = """
    发现一个数学规律：
    给定一个序列：1, 4, 9, 16, 25, 36, 49, 64, 81, 100

    请通过实验和分析找出这个序列的规律。
    你可以：
    1. 生成更多数据验证假设
    2. 计算差值、比值等
    3. 尝试找出通用公式
    4. 验证你的发现

    最后得出结论。
    """

    try:
        logger.info("Starting EvoMaster Minimal Playground")
        logger.info("=" * 60)

        # 指定配置目录
        config_dir = Path(__file__).parent / "configs"

        # 创建 Playground（直接使用基类）
        playground = BasePlayground(config_dir=config_dir)

        # 运行实验
        result = playground.run(
            task_description=task,
            output_file="results.json",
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

"""Minimal Playground - 最小化演示

展示如何用最少代码实现自主科学发现智能体。
配置全部在 config.yaml 中。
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

        # 配置目录在 configs/agent/minimal/
        config_dir = Path(__file__).parent.parent.parent / "configs" / "agent" / "minimal"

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

        # 保存日志文件
        _save_log_file(playground, logger)

        return 0

    except Exception as e:
        logger.error(f"Error: {e}", exc_info=True)
        # 即使出错也尝试保存日志
        try:
            config_dir = Path(__file__).parent.parent.parent / "configs" / "agent" / "minimal"
            playground = BasePlayground(config_dir=config_dir)
            _save_log_file(playground, logger)
        except:
            pass
        return 1


def _save_log_file(playground: BasePlayground, logger: logging.Logger) -> None:
    """保存日志文件"""
    try:
        # 刷新所有日志处理器
        for handler in logging.root.handlers:
            handler.flush()
        
        # 如果配置了日志路径，显示保存位置
        if hasattr(playground, 'log_path') and playground.log_path:
            log_path = Path(playground.log_path).absolute()
            logger.info("=" * 60)
            logger.info(f"Log file saved to: {log_path}")
            print(f"\n日志文件已保存到: {log_path}")
    except Exception as e:
        logger.warning(f"Failed to save log file: {e}")


if __name__ == "__main__":
    import sys
    sys.exit(main())

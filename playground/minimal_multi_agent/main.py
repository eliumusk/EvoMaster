"""多智能体 Playground - 演示

展示如何使用多个Agent协作完成代码任务。
包含Planning Agent和Coding Agent的工作流。
"""

import logging
import sys
from pathlib import Path


def truncate_content(content: str, max_length: int = 5000, head_length: int = 2500, tail_length: int = 2500) -> str:
    """截断内容，如果超过最大长度，保留开头和结尾部分
    
    Args:
        content: 要截断的内容
        max_length: 最大长度阈值，超过此长度才截断
        head_length: 保留的开头部分长度
        tail_length: 保留的结尾部分长度
    
    Returns:
        截断后的内容
    """
    if len(content) <= max_length:
        return content
    return content[:head_length] + "\n... [truncated] ...\n" + content[-tail_length:]

# 添加项目根目录到 Python 路径，以便导入 evomaster 模块
project_root = Path(__file__).parent.parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

# 使用相对导入
from playground.minimal_multi_agent.playground import MultiAgentPlayground


def setup_logging():
    """配置日志"""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )


def main():
    """主入口函数

    多智能体工作流：
    1. Planning Agent分析任务并制定计划
    2. Coding Agent根据计划执行代码任务
    """
    setup_logging()
    logger = logging.getLogger(__name__)

    # 定义代码任务
    task = """
    编写一个Python程序，实现以下功能：
    1. 读取一个文本文件（如果不存在则创建示例文件）
    2. 统计文件中每个单词的出现次数
    3. 按照出现次数从高到低排序
    4. 将结果保存到新文件 word_count.txt 中
    5. 在终端输出前10个最常见的单词

    请确保代码具有良好的错误处理和注释。
    """

    try:
        logger.info("Starting EvoMaster Multi-Agent Playground")
        logger.info("=" * 60)

        # 指定配置目录
        config_dir = Path(__file__).parent / "configs"

        # 创建多智能体 Playground
        playground = MultiAgentPlayground(config_dir=config_dir)

        # 运行多智能体任务
        result = playground.run(
            task_description=task,
            output_file="results.json",
        )

        # 输出结果
        logger.info("=" * 60)
        logger.info("Multi-Agent Task Execution Summary")
        logger.info("=" * 60)
        logger.info(f"Task Status: {result.get('status', 'unknown')}")
        
        if result.get('planning_result'):
            logger.info("\nPlanning Agent Result:")
            logger.info("-" * 60)
            logger.info(truncate_content(result.get('planning_result', '')))
        
        if result.get('coding_result'):
            logger.info("\nCoding Agent Result:")
            logger.info("-" * 60)
            logger.info(truncate_content(result.get('coding_result', '')))
        
        if result.get('error'):
            logger.error(f"\nError: {result['error']}")
        
        logger.info("\nMulti-agent task completed!")

        # 保存日志文件
        _save_log_file(playground, logger)

        return 0

    except Exception as e:
        logger.error(f"Error: {e}", exc_info=True)
        # 即使出错也尝试保存日志
        try:
            playground = MultiAgentPlayground(config_dir=Path(__file__).parent / "configs")
            _save_log_file(playground, logger)
        except:
            pass
        return 1


def _save_log_file(playground: MultiAgentPlayground, logger: logging.Logger) -> None:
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

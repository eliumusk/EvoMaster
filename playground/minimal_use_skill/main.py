"""Minimal Use Skill Playground - 测试 Skills 功能

展示 Agent 如何使用 Skills 系统来完成任务。
任务：分析数据并生成 PDF 报告。
"""

import logging
from pathlib import Path

from evomaster.core import BasePlayground


def setup_logging():
    """配置日志"""
    try:
        from rich.logging import RichHandler  # type: ignore

        logging.basicConfig(
            level=logging.INFO,
            format="%(name)s - %(message)s",
            datefmt="[%X]",
            handlers=[
                RichHandler(
                    rich_tracebacks=True,
                    enable_link_path=False,
                    show_time=True,
                    show_level=True,
                    show_path=True,
                )
            ],
        )
    except Exception:
        logging.basicConfig(
            level=logging.INFO,
            format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        )


def main():
    """主入口函数

    测试 Skills 系统：
    1. 定义任务（需要生成 PDF 报告）
    2. 创建 Playground（启用 Skills）
    3. 运行并验证 Agent 是否使用了 pdf skill
    """
    setup_logging()
    logger = logging.getLogger(__name__)

    # 定义任务：分析数据并生成 PDF 报告
    task = """
    任务：数据分析与 PDF 报告生成

    给定一组销售数据：
    - 第1周：销售额 1000 元，增长率 10%
    - 第2周：销售额 1100 元，增长率 8%
    - 第3周：销售额 1188 元，增长率 12%
    - 第4周：销售额 1331 元，增长率 15%

    请完成以下任务：
    1. 分析销售趋势（计算平均增长率、总销售额等）
    2. 预测下一周的销售额
    3. 生成一份 PDF 报告，包含：
       - 标题："销售数据分析报告"
       - 数据表格
       - 分析结论
       - 预测结果

    提示：
    - PDF 文件保存为 "sales_report.pdf"
    """

    try:
        logger.info("Starting EvoMaster Minimal Use Skill Playground")
        logger.info("=" * 60)
        logger.info("Testing Skills System Integration")
        logger.info("=" * 60)

        # 指定配置目录
        config_dir = Path(__file__).parent / "configs"

        # 创建 Playground
        playground = BasePlayground(config_dir=config_dir)

        # 运行实验
        logger.info("Running task: Generate PDF report with data analysis")
        result = playground.run(
            task_description=task,
            output_file="results.json",
        )

        # 输出结果
        logger.info("=" * 60)
        logger.info(f"Task Status: {result['status']}")
        logger.info(f"Total Steps: {result['steps']}")

        # 检查是否生成了 PDF
        pdf_path = Path("/data/zexi/EvoMaster/playground/minimal_use_skill/workspace/sales_report.pdf")
        if pdf_path.exists():
            logger.info(f"✓ PDF report generated successfully: {pdf_path}")
            logger.info(f"  File size: {pdf_path.stat().st_size} bytes")
        else:
            logger.warning("⚠ PDF report not found")

        logger.info("Experiment completed!")
        logger.info("=" * 60)

        return 0

    except Exception as e:
        logger.error(f"Error: {e}", exc_info=True)
        return 1


if __name__ == "__main__":
    import sys
    sys.exit(main())

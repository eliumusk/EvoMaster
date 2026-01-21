"""命令行参数解析"""

import argparse


def parse_args() -> argparse.Namespace:
    """解析命令行参数

    Returns:
        解析后的参数
    """
    parser = argparse.ArgumentParser(
        description="EvoMaster Agent Builder - 自动生成领域智能体",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
使用示例:

  # 交互式模式
  python main.py --interactive

  # 命令行参数模式
  python main.py --name sentiment-analysis --scenario "分析用户评论的情感倾向"

  # 从文件读取场景
  python main.py --name data-pipeline --scenario-file scenarios/data_pipeline.txt

  # 学习现有 playground
  python main.py --name my-agent --scenario "..." --reference minimal

  # 列出可用的参考 playground
  python main.py --list-playgrounds

  # 配置文件驱动（读取 scenario.yaml）
  python main.py
        """
    )

    parser.add_argument("--name", help="Playground 名称（小写，使用连字符，如 'sentiment-analysis'）")
    parser.add_argument("--description", help="简短描述")
    parser.add_argument("--scenario", help="场景描述（或使用 --scenario-file）")
    parser.add_argument("--scenario-file", help="场景描述文件路径")
    parser.add_argument(
        "--session-type",
        default="local",
        choices=["local", "docker"],
        help="Session 类型（默认：local）"
    )
    parser.add_argument("--max-turns", type=int, default=50, help="最大轮数（默认：50）")
    parser.add_argument("--reference", help="参考的 playground 名称（用于学习）")
    parser.add_argument("--output-dir", help="输出目录（默认：playground/）")
    parser.add_argument(
        "--interactive",
        action="store_true",
        help="交互式模式（忽略其他参数）"
    )
    parser.add_argument(
        "--list-playgrounds",
        action="store_true",
        help="列出可用的参考 playground"
    )

    return parser.parse_args()

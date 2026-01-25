"""EvoMaster Agent Builder - 主入口

这是一个元智能体，能够根据用户描述的场景自动生成一个完整的 playground 实现。

支持三种使用方式：
1. 交互式模式：python main.py --interactive
2. 命令行参数：python main.py --name xxx --scenario "..."
3. 配置文件：python main.py（读取 scenario.yaml）
"""

import logging
import sys
from pathlib import Path

# 添加项目根目录到 Python 路径
project_root = Path(__file__).parent.parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from cli import parse_args, interactive_mode, validate_playground_name
from cli.utils import print_available_playgrounds
from core import AgentBuilderPlayground, build_task_description


def setup_logging():
    """配置日志系统"""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )


def load_from_config(config_file: str = "scenario.yaml") -> dict:
    """从配置文件加载场景描述

    Args:
        config_file: 配置文件路径

    Returns:
        配置参数字典
    """
    import yaml

    config_path = Path(config_file)
    if not config_path.exists():
        raise FileNotFoundError(f"配置文件不存在: {config_file}")

    with open(config_path, 'r', encoding='utf-8') as f:
        config = yaml.safe_load(f)

    # 验证必需字段
    required_fields = ['name', 'scenario']
    for field in required_fields:
        if field not in config:
            raise ValueError(f"配置文件缺少必需字段: {field}")

    return {
        'name': config['name'],
        'description': config.get('description', ''),
        'scenario': config['scenario'],
        'session_type': config.get('session_type', 'local'),
        'max_turns': config.get('max_turns', 50),
        'reference': config.get('reference'),
        'output_dir': config.get('output_dir')
    }


def main():
    """主入口函数"""
    setup_logging()
    logger = logging.getLogger(__name__)

    try:
        args = parse_args()

        # 特殊命令：列出可用 playground
        if args.list_playgrounds:
            print_available_playgrounds()
            return 0

        # 优先级 1: 交互式模式
        if args.interactive:
            logger.info("进入交互式模式")
            params = interactive_mode()

        # 优先级 2: 命令行参数
        elif args.name and (args.scenario or args.scenario_file):
            logger.info("使用命令行参数模式")

            # 验证名称
            if not validate_playground_name(args.name):
                logger.error(f"无效的 playground 名称: {args.name}")
                print(f"❌ 错误：名称格式不正确")
                print("   名称只能包含小写字母、数字和连字符")
                print("   例如：sentiment-analysis, data-analyzer, my-agent-2")
                return 1

            params = {
                'name': args.name,
                'description': args.description or "",
                'scenario': args.scenario or Path(args.scenario_file).read_text(encoding='utf-8'),
                'session_type': args.session_type,
                'max_turns': args.max_turns,
                'reference': args.reference,
                'output_dir': args.output_dir
            }

        # 优先级 3: 配置文件（scenario.yaml）
        elif Path("scenario.yaml").exists():
            logger.info("从 scenario.yaml 加载配置")
            params = load_from_config("scenario.yaml")

            # 验证名称
            if not validate_playground_name(params['name']):
                logger.error(f"无效的 playground 名称: {params['name']}")
                print(f"❌ 错误：配置文件中的名称格式不正确")
                print("   名称只能包含小写字母、数字和连字符")
                return 1

        # 默认：交互式模式
        else:
            logger.info("未提供参数，进入交互式模式")
            print("未提供参数，进入交互式模式...\n")
            params = interactive_mode()

        # 生成 playground
        print(f"\n🚀 开始生成 playground: {params['name']}")

        # 构建任务描述
        task_description = build_task_description(params)

        # 创建 playground 并运行
        playground = AgentBuilderPlayground()
        result = playground.run(
            task_description=task_description,
            output_file=f"generated_{params['name']}.json"
        )

        # 输出结果
        print("\n" + "=" * 60)
        print(f"✅ Playground '{params['name']}' 生成完成！")
        print(f"📁 位置：playground/{params['name']}/")
        print(f"🚀 运行：cd playground/{params['name']} && python main.py")
        print(f"📊 任务状态：{result.get('status', 'unknown')}")
        print(f"🔢 执行步数：{result.get('steps', 0)}")
        print("=" * 60)

        return 0

    except KeyboardInterrupt:
        logger.info("用户中断")
        print("\n\n❌ 用户中断")
        return 130

    except Exception as e:
        logger.error(f"错误: {e}", exc_info=True)
        print(f"\n❌ 错误: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())

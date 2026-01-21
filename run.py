#!/usr/bin/env python3
"""EvoMaster 统一入口

使用方式：
  python run.py --agent minimal --task "你的任务描述"
  python run.py --agent agent-builder --config configs/agent/agent-builder/config.yaml
  python run.py --agent mcp-example --interactive

参数说明：
  --agent: 指定 playground 名称（必需）
  --config: 指定配置文件路径（可选，默认使用 configs/agent/{agent}/config.yaml）
  --task: 任务描述（可选，如不提供则进入交互式输入）
  --interactive: 交互式模式（可选）
  --run-dir: 指定 run 目录（可选，默认自动创建 runs/{agent}_{timestamp}/）
"""

import argparse
import logging
import sys
import importlib
from pathlib import Path
from datetime import datetime

# 添加项目根目录到 sys.path
project_root = Path(__file__).parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from evomaster.core import get_playground_class, list_registered_playgrounds


def parse_args():
    """解析命令行参数"""
    parser = argparse.ArgumentParser(
        description="EvoMaster 统一入口 - 运行指定的 playground agent",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例：
  # 使用默认配置运行 minimal agent
  python run.py --agent minimal --task "分析数据"

  # 使用自定义配置
  python run.py --agent minimal --config my_config.yaml --task "分析数据"

  # 交互式模式
  python run.py --agent agent-builder --interactive

  # 指定 run 目录
  python run.py --agent minimal --task "分析数据" --run-dir runs/my_experiment
        """
    )

    parser.add_argument(
        "--agent",
        required=True,
        help="Playground agent 名称（如 minimal, agent-builder, mcp-example）"
    )

    parser.add_argument(
        "--config",
        help="配置文件路径（默认：configs/agent/{agent}/config.yaml）"
    )

    parser.add_argument(
        "--task",
        help="任务描述"
    )

    parser.add_argument(
        "--interactive",
        action="store_true",
        help="交互式模式（手动输入任务）"
    )

    parser.add_argument(
        "--run-dir",
        help="指定 run 目录（默认自动创建 runs/{agent}_{timestamp}/）"
    )

    return parser.parse_args()


def setup_logging():
    """配置基础日志"""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )


def get_task_description(args):
    """获取任务描述"""
    if args.task:
        return args.task

    if args.interactive:
        print("\n" + "=" * 60)
        print("📝 请输入任务描述（输入空行结束）：")
        print("=" * 60)
        lines = []
        while True:
            try:
                line = input()
                if not line.strip():
                    break
                lines.append(line)
            except EOFError:
                break

        if not lines:
            print("❌ 错误：未提供任务描述")
            sys.exit(1)

        return '\n'.join(lines)

    # 既没有 --task 也没有 --interactive
    print("❌ 错误：请使用 --task 提供任务描述或使用 --interactive 进入交互式模式")
    sys.exit(1)


def auto_import_playgrounds():
    """自动导入所有 playground 模块以触发装饰器注册

    遍历 playground 目录下的所有 agent 子目录，尝试导入其 core.playground 模块。
    这样可以确保所有使用 @register_playground 装饰器的类都被注册。
    """
    logger = logging.getLogger(__name__)
    playground_dir = project_root / "playground"

    if not playground_dir.exists():
        logger.warning(f"Playground 目录不存在: {playground_dir}")
        return

    imported_count = 0
    for agent_dir in playground_dir.iterdir():
        if not agent_dir.is_dir() or agent_dir.name.startswith('_'):
            continue

        # 尝试导入 playground.{agent}.core.playground
        # 注意：目录名可以包含连字符，importlib 可以直接导入
        module_name = f"playground.{agent_dir.name}.core.playground"
        try:
            importlib.import_module(module_name)
            logger.debug(f"Imported {module_name}")
            imported_count += 1
        except ImportError as e:
            # 如果没有 core/playground.py，跳过（agent 可能使用默认 BasePlayground）
            logger.debug(f"No custom playground for '{agent_dir.name}': {e}")
        except Exception as e:
            # 其他错误（语法错误等）应该警告
            logger.warning(f"Failed to import {module_name}: {e}")

    logger.debug(f"Auto-imported {imported_count} playground modules")


def main():
    """主入口函数"""
    setup_logging()
    logger = logging.getLogger(__name__)

    # 自动导入所有 playground 模块（触发装饰器注册）
    auto_import_playgrounds()

    # 调试：显示已注册的 playground
    registered = list_registered_playgrounds()
    if registered:
        logger.debug(f"Registered playgrounds: {registered}")

    args = parse_args()

    # 1. 确定配置文件路径
    if args.config:
        config_path = Path(args.config)
    else:
        config_path = project_root / "configs" / "agent" / args.agent / "config.yaml"

    if not config_path.exists():
        logger.error(f"配置文件不存在: {config_path}")
        sys.exit(1)

    config_dir = config_path.parent

    # 2. 确定 run 目录
    if args.run_dir:
        run_dir = Path(args.run_dir)
    else:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        run_dir = project_root / "runs" / f"{args.agent}_{timestamp}"

    # 3. 获取任务描述
    task_description = get_task_description(args)

    # 4. 打印运行信息
    logger.info("=" * 60)
    logger.info("🚀 EvoMaster 启动")
    logger.info("=" * 60)
    logger.info(f"Agent: {args.agent}")
    logger.info(f"Config: {config_path}")
    logger.info(f"Run Directory: {run_dir}")
    logger.info("=" * 60)

    # 5. 创建 Playground 并运行
    try:
        # 使用注册表加载 Playground（支持自定义实现）
        playground = get_playground_class(args.agent, config_dir=config_dir)

        # 设置 run_dir（会自动创建目录结构并复制配置）
        playground.set_run_dir(run_dir)

        # 运行实验
        result = playground.run(
            task_description=task_description,
        )

        # 输出结果
        logger.info("=" * 60)
        logger.info("✅ 实验完成")
        logger.info("=" * 60)
        logger.info(f"状态: {result['status']}")
        logger.info(f"步数: {result['steps']}")
        logger.info(f"结果目录: {run_dir}")
        logger.info(f"  - 配置: {run_dir}/config.yaml")
        logger.info(f"  - 日志: {run_dir}/logs/")
        logger.info(f"  - 轨迹: {run_dir}/trajectories/")
        logger.info("=" * 60)

        return 0

    except Exception as e:
        logger.error(f"运行失败: {e}", exc_info=True)
        return 1


if __name__ == "__main__":
    sys.exit(main())

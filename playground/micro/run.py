#!/usr/bin/env python3
"""EvoMaster Micro Pipeline 运行入口

提供命令行接口来运行 Micro Pipeline，配置从 config.yaml 读取。
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

from evomaster.agent import AssistantMessage, Dialog
from evomaster.config import ConfigManager
from evomaster.utils import LLMConfig, create_llm

from .pipeline import MicroPipeline


def setup_logging(level: str = "INFO") -> None:
    """配置日志"""
    logging.basicConfig(
        level=getattr(logging, level.upper()),
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )


def get_llm_model_fn(llm_name: str | None = None) -> callable:
    """从配置创建 LLM 模型函数

    Args:
        llm_name: LLM 配置名称（如 'openai', 'anthropic'）

    Returns:
        LLM 模型函数
    """
    # 加载配置
    config_dir = Path(__file__).parent / "configs"
    config_manager = ConfigManager(config_dir=config_dir)

    # 获取 LLM 配置
    llm_config_dict = config_manager.get_llm_config(llm_name)

    # 创建 LLM
    llm_config = LLMConfig(**llm_config_dict)
    llm = create_llm(llm_config)

    def model_fn(dialog: Dialog) -> AssistantMessage:
        """LLM 模型函数"""
        return llm.chat(dialog)

    return model_fn


def main():
    """主入口"""
    parser = argparse.ArgumentParser(description="Run EvoMaster Micro Pipeline")

    # 任务相关参数
    parser.add_argument(
        "--task",
        "-t",
        type=str,
        required=True,
        help="Task description",
    )
    parser.add_argument(
        "--task-type",
        type=str,
        default="general",
        help="Task type (default: general)",
    )

    # 配置相关参数
    parser.add_argument(
        "--config",
        "-c",
        type=str,
        default="config.yaml",
        help="Config file name (default: config.yaml)",
    )
    parser.add_argument(
        "--config-dir",
        type=str,
        default=None,
        help="Config directory (default: ./configs/)",
    )

    # LLM 相关参数
    parser.add_argument(
        "--llm",
        type=str,
        default=None,
        help="LLM config name (openai, anthropic, local_vllm, etc.)",
    )

    # 执行相关参数（可覆盖配置文件中的值）
    parser.add_argument(
        "--max-turns",
        type=int,
        default=None,
        help="Maximum execution turns (overrides config file)",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=None,
        help="Command timeout in seconds (overrides config file)",
    )
    parser.add_argument(
        "--docker-image",
        type=str,
        default=None,
        help="Docker image to use (overrides config file)",
    )

    # 日志相关参数
    parser.add_argument(
        "--log-level",
        type=str,
        default="INFO",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="Logging level (default: INFO)",
    )

    # 输出相关参数
    parser.add_argument(
        "--output",
        "-o",
        type=str,
        help="Output file for trajectory JSON",
    )

    args = parser.parse_args()

    # 配置日志
    setup_logging(args.log_level)
    logger = logging.getLogger(__name__)

    try:
        # 创建 LLM 模型函数
        logger.info(f"Loading LLM config: {args.llm or 'default'}")
        model_fn = get_llm_model_fn(args.llm)

        # 准备 Pipeline 配置覆盖参数
        config_overrides = {}
        if args.max_turns is not None:
            config_overrides["max_turns"] = args.max_turns
        if args.timeout is not None:
            config_overrides["timeout"] = args.timeout
        if args.docker_image is not None:
            config_overrides["docker_image"] = args.docker_image

        # 创建 Pipeline（从配置文件）
        logger.info(f"Creating pipeline with config: {args.config}")
        config_dir = args.config_dir or str(Path(__file__).parent / "configs")
        pipeline = MicroPipeline.from_config_file(
            model_fn=model_fn,
            config_file=args.config,
            config_dir=config_dir,
            **config_overrides,
        )

        # 执行任务
        logger.info(f"Running task: {args.task}")
        trajectory = pipeline.run_simple(
            description=args.task,
            task_type=args.task_type,
        )

        # 输出结果
        logger.info(f"Task completed with status: {trajectory.status}")
        logger.info(f"Total steps: {len(trajectory.steps)}")

        if args.output:
            with open(args.output, "w") as f:
                json.dump(trajectory.model_dump(), f, indent=2, default=str)
            logger.info(f"Trajectory saved to: {args.output}")

        # 返回状态码
        if trajectory.status == "completed":
            sys.exit(0)
        else:
            sys.exit(1)

    except Exception as e:
        logger.error(f"Error running pipeline: {e}", exc_info=args.log_level == "DEBUG")
        sys.exit(2)


if __name__ == "__main__":
    main()


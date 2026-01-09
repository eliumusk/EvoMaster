#!/usr/bin/env python3
"""EvoMaster Micro Pipeline 运行入口

提供命令行接口来运行 Micro Pipeline。
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from typing import Any

from evomaster.agent import AssistantMessage, Dialog, ToolCall

from .pipeline import MicroPipeline, MicroPipelineConfig


def setup_logging(level: str = "INFO") -> None:
    """配置日志"""
    logging.basicConfig(
        level=getattr(logging, level.upper()),
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )


def create_openai_model_fn(
    api_key: str,
    model: str = "gpt-4o",
    base_url: str | None = None,
) -> callable:
    """创建 OpenAI 兼容的模型函数
    
    Args:
        api_key: API Key
        model: 模型名称
        base_url: API Base URL（用于兼容其他服务）
        
    Returns:
        模型函数
    """
    try:
        from openai import OpenAI
    except ImportError:
        raise ImportError("Please install openai: pip install openai")
    
    client = OpenAI(api_key=api_key, base_url=base_url)
    
    def model_fn(dialog: Dialog) -> AssistantMessage:
        messages = dialog.get_messages_for_api()
        tools = [tool.model_dump() for tool in dialog.tools] if dialog.tools else None
        
        response = client.chat.completions.create(
            model=model,
            messages=messages,
            tools=tools,
        )
        
        choice = response.choices[0]
        message = choice.message
        
        tool_calls = None
        if message.tool_calls:
            tool_calls = [
                ToolCall(
                    id=tc.id,
                    function={
                        "name": tc.function.name,
                        "arguments": tc.function.arguments,
                    }
                )
                for tc in message.tool_calls
            ]
        
        return AssistantMessage(
            content=message.content,
            tool_calls=tool_calls,
        )
    
    return model_fn


def main():
    """主入口"""
    parser = argparse.ArgumentParser(description="Run EvoMaster Micro Pipeline")
    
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
    parser.add_argument(
        "--api-key",
        type=str,
        help="OpenAI API Key (or set OPENAI_API_KEY env var)",
    )
    parser.add_argument(
        "--model",
        type=str,
        default="gpt-4o",
        help="Model name (default: gpt-4o)",
    )
    parser.add_argument(
        "--base-url",
        type=str,
        default=None,
        help="API Base URL for OpenAI-compatible services",
    )
    parser.add_argument(
        "--docker-image",
        type=str,
        default="python:3.11-slim",
        help="Docker image to use (default: python:3.11-slim)",
    )
    parser.add_argument(
        "--max-turns",
        type=int,
        default=50,
        help="Maximum execution turns (default: 50)",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=300,
        help="Command timeout in seconds (default: 300)",
    )
    parser.add_argument(
        "--log-level",
        type=str,
        default="INFO",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="Logging level (default: INFO)",
    )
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
    
    # 获取 API Key
    api_key = args.api_key
    if not api_key:
        import os
        api_key = os.environ.get("OPENAI_API_KEY")
    
    if not api_key:
        logger.error("API Key not provided. Use --api-key or set OPENAI_API_KEY env var.")
        sys.exit(1)
    
    # 创建模型函数
    logger.info(f"Using model: {args.model}")
    model_fn = create_openai_model_fn(
        api_key=api_key,
        model=args.model,
        base_url=args.base_url,
    )
    
    # 创建 Pipeline
    config = MicroPipelineConfig(
        max_turns=args.max_turns,
        docker_image=args.docker_image,
        timeout=args.timeout,
    )
    pipeline = MicroPipeline(model_fn=model_fn, config=config)
    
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


if __name__ == "__main__":
    main()

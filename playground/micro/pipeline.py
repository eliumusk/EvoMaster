"""EvoMaster Micro Pipeline

简单的任务执行流程，用于演示和测试基础框架。
"""

from __future__ import annotations

import json
import logging
import uuid
from pathlib import Path
from typing import Callable

from pydantic import BaseModel, Field

from evomaster.agent import (
    AgentConfig,
    AssistantMessage,
    BaseAgent,
    Dialog,
    SimpleAgent,
    TaskInstance,
    ToolCall,
    Trajectory,
    # Session
    DockerSession,
    DockerSessionConfig,
    # Tools
    ToolRegistry,
    create_default_registry,
)
from evomaster.config import ConfigManager, EvoMasterConfig


class MicroPipelineConfig(BaseModel):
    """Micro Pipeline 配置

    从 ConfigManager 加载的配置对象。
    """
    max_turns: int = Field(default=50, description="最大执行轮数")
    docker_image: str = Field(default="python:3.11-slim", description="Docker 镜像")
    system_prompt: str | None = Field(default=None, description="自定义系统提示词")
    timeout: int = Field(default=300, description="默认命令超时时间")
    auto_cleanup: bool = Field(default=True, description="执行完成后自动清理")

    @classmethod
    def from_evomaster_config(cls, config: EvoMasterConfig, **override) -> MicroPipelineConfig:
        """从 EvoMasterConfig 创建 MicroPipelineConfig

        Args:
            config: EvoMasterConfig 实例
            **override: 用于覆盖的参数

        Returns:
            MicroPipelineConfig 实例
        """
        # 从 EvoMasterConfig 中提取相关配置
        session_config = config.session.get("docker", {})
        agent_config = config.agent

        params = {
            "max_turns": agent_config.get("max_turns", 50),
            "docker_image": session_config.get("image", "python:3.11-slim"),
            "timeout": session_config.get("timeout", 300),
        }

        # 用 override 参数覆盖
        params.update(override)

        return cls(**params)


class MicroPipeline:
    """简单的任务执行 Pipeline
    
    提供一个简单的执行流程：
    1. 初始化 Session 和 Agent
    2. 执行任务直到完成或达到最大轮数
    3. 返回执行轨迹
    
    适用于简单的单任务执行场景。
    """

    def __init__(
        self,
        model_fn: Callable[[Dialog], AssistantMessage],
        config: MicroPipelineConfig | None = None,
    ):
        """初始化 Pipeline
        
        Args:
            model_fn: LLM 调用函数，签名为 (dialog: Dialog) -> AssistantMessage
            config: Pipeline 配置
        """
        self.model_fn = model_fn
        self.config = config or MicroPipelineConfig()
        self.logger = logging.getLogger(self.__class__.__name__)
        
        self._session: BaseSession | None = None
        self._agent: BaseAgent | None = None
        self._tools: ToolRegistry | None = None

    def run(self, task: TaskInstance) -> Trajectory:
        """执行任务
        
        Args:
            task: 任务实例
            
        Returns:
            执行轨迹
        """
        self.logger.info(f"Starting pipeline for task: {task.task_id}")
        
        try:
            # 初始化
            self._setup()
            
            # 执行
            trajectory = self._agent.run(task)
            
            self.logger.info(f"Pipeline completed with status: {trajectory.status}")
            return trajectory
            
        finally:
            if self.config.auto_cleanup:
                self._cleanup()

    def run_simple(
        self,
        description: str,
        task_type: str = "general",
        input_data: dict[str, Any] | None = None,
    ) -> Trajectory:
        """简化的任务执行接口
        
        Args:
            description: 任务描述
            task_type: 任务类型
            input_data: 额外输入数据
            
        Returns:
            执行轨迹
        """
        task = TaskInstance(
            task_id=f"task-{uuid.uuid4().hex[:8]}",
            task_type=task_type,
            description=description,
            input_data=input_data or {},
        )
        return self.run(task)

    def _setup(self) -> None:
        """初始化执行环境"""
        self.logger.debug("Setting up pipeline...")

        # 创建工具注册中心
        self._tools = create_default_registry()

        # 创建 Session
        session_config = DockerSessionConfig(
            image=self.config.docker_image,
            timeout=self.config.timeout,
        )
        self._session = DockerSession(session_config)
        self._session.open()

        # 创建 Agent
        agent_config = AgentConfig(
            max_turns=self.config.max_turns,
        )
        self._agent = SimpleAgent(
            session=self._session,
            tools=self._tools,
            model_fn=self.model_fn,
            system_prompt=self.config.system_prompt,
            config=agent_config,
        )

        self.logger.debug("Pipeline setup complete")

    @classmethod
    def from_config_file(
        cls,
        model_fn: Callable[[Dialog], AssistantMessage],
        config_file: str | Path | None = None,
        config_dir: str | Path | None = None,
        **override,
    ) -> MicroPipeline:
        """从配置文件创建 Pipeline

        Args:
            model_fn: LLM 调用函数
            config_file: 配置文件名（默认为 config.yaml）
            config_dir: 配置文件目录（默认为 configs/）
            **override: 用于覆盖的参数

        Returns:
            MicroPipeline 实例
        """
        # 如果没有指定配置目录，使用当前目录的 configs
        if config_dir is None:
            config_dir = Path(__file__).parent / "configs"

        # 创建配置管理器
        config_manager = ConfigManager(config_dir=config_dir, config_file=config_file)

        # 加载配置
        evo_config = config_manager.load()

        # 创建 Pipeline 配置
        pipeline_config = MicroPipelineConfig.from_evomaster_config(evo_config, **override)

        return cls(model_fn=model_fn, config=pipeline_config)

    def _cleanup(self) -> None:
        """清理资源"""
        self.logger.debug("Cleaning up pipeline...")
        
        if self._session:
            try:
                self._session.close()
            except Exception as e:
                self.logger.warning(f"Error closing session: {e}")
            self._session = None
        
        self._agent = None
        self._tools = None
        
        self.logger.debug("Pipeline cleanup complete")


# ============================================================================
# Mock Model Function for Testing
# ============================================================================

def create_mock_model_fn(responses: list[dict[str, Any]]) -> Callable[[Dialog], AssistantMessage]:
    """创建一个 Mock 模型函数用于测试
    
    Args:
        responses: 预设的响应列表，每个响应是一个字典：
            - content: 响应内容（可选）
            - tool_calls: 工具调用列表（可选）
                - name: 工具名称
                - arguments: 工具参数（字典）
    
    Returns:
        模型函数
    
    Example:
        ```python
        model_fn = create_mock_model_fn([
            {"tool_calls": [{"name": "execute_bash", "arguments": {"command": "pwd"}}]},
            {"tool_calls": [{"name": "finish", "arguments": {"message": "Done", "task_completed": "true"}}]},
        ])
        ```
    """
    call_count = [0]  # 使用列表以便在闭包中修改
    
    def mock_model(dialog: Dialog) -> AssistantMessage:
        if call_count[0] >= len(responses):
            # 默认返回 finish
            return AssistantMessage(
                content="No more responses, finishing.",
                tool_calls=[
                    ToolCall(
                        id=f"call_{uuid.uuid4().hex[:8]}",
                        function={
                            "name": "finish",
                            "arguments": json.dumps({
                                "message": "No more mock responses",
                                "task_completed": "false"
                            })
                        }
                    )
                ]
            )
        
        response = responses[call_count[0]]
        call_count[0] += 1
        
        tool_calls = None
        if "tool_calls" in response:
            tool_calls = [
                ToolCall(
                    id=f"call_{uuid.uuid4().hex[:8]}",
                    function={
                        "name": tc["name"],
                        "arguments": json.dumps(tc.get("arguments", {}))
                    }
                )
                for tc in response["tool_calls"]
            ]
        
        return AssistantMessage(
            content=response.get("content"),
            tool_calls=tool_calls,
        )
    
    return mock_model


# ============================================================================
# Example Usage
# ============================================================================

def example_usage():
    """示例用法"""
    # 配置日志
    logging.basicConfig(level=logging.DEBUG)
    
    # 创建 mock 模型函数
    model_fn = create_mock_model_fn([
        {
            "content": "I'll check the current directory first.",
            "tool_calls": [{"name": "execute_bash", "arguments": {"command": "pwd"}}]
        },
        {
            "content": "Now let me create a simple Python file.",
            "tool_calls": [{"name": "str_replace_editor", "arguments": {
                "command": "create",
                "path": "/workspace/hello.py",
                "file_text": "print('Hello, EvoMaster!')"
            }}]
        },
        {
            "content": "Let me run the file.",
            "tool_calls": [{"name": "execute_bash", "arguments": {"command": "python /workspace/hello.py"}}]
        },
        {
            "tool_calls": [{"name": "finish", "arguments": {
                "message": "Successfully created and ran hello.py",
                "task_completed": "true"
            }}]
        },
    ])
    
    # 创建 Pipeline
    config = MicroPipelineConfig(
        max_turns=10,
        docker_image="python:3.11-slim",
    )
    pipeline = MicroPipeline(model_fn=model_fn, config=config)
    
    # 执行任务
    trajectory = pipeline.run_simple(
        description="Create a simple Python hello world program and run it.",
        task_type="coding",
    )
    
    print(f"Task completed with status: {trajectory.status}")
    print(f"Total steps: {len(trajectory.steps)}")


if __name__ == "__main__":
    example_usage()

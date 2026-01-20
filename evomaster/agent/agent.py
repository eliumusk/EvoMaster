"""EvoMaster Agent 基础实现

提供 Agent 的基础抽象，支持工具调用、对话管理、轨迹记录等功能。
"""

from __future__ import annotations

import logging
import sys
from abc import ABC, abstractmethod
from typing import TYPE_CHECKING, Any

from pydantic import BaseModel, Field

from .context import ContextConfig, ContextManager
from evomaster.utils.types import (
    AssistantMessage,
    Dialog,
    StepRecord,
    SystemMessage,
    TaskInstance,
    ToolMessage,
    UserMessage,
)

if TYPE_CHECKING:
    from evomaster.utils import BaseLLM
    from .session import BaseSession
    from .tools import ToolRegistry


class AgentConfig(BaseModel):
    """Agent 配置"""
    max_turns: int = Field(default=100, description="最大执行轮数")
    context_config: ContextConfig = Field(
        default_factory=ContextConfig,
        description="上下文管理配置"
    )


class BaseAgent(ABC):
    """Agent 基类

    提供 Agent 的基础功能：
    - 对话管理（Dialog）
    - 轨迹记录（Trajectory）
    - 工具调用执行
    - 上下文管理

    子类需要实现：
    - _get_system_prompt(): 获取系统提示词
    - _get_user_prompt(task): 获取用户提示词
    """

    VERSION: str = "1.0"

    def __init__(
        self,
        llm: BaseLLM,
        session: BaseSession,
        tools: ToolRegistry,
        config: AgentConfig | None = None,
        output_config: dict[str, Any] | None = None,
    ):
        """初始化 Agent

        Args:
            llm: LLM 实例
            session: 环境会话，用于执行工具
            tools: 工具注册中心
            config: Agent 配置
            output_config: 输出显示配置
        """
        self.llm = llm
        self.session = session
        self.tools = tools
        self.config = config or AgentConfig()

        # 输出配置
        self.output_config = output_config or {}
        self.show_in_console = self.output_config.get("show_in_console", False)
        self.log_to_file = self.output_config.get("log_to_file", False)

        # 上下文管理器
        self.context_manager = ContextManager(self.config.context_config)

        # 当前对话
        self.current_dialog: Dialog | None = None

        # 执行轨迹
        self.trajectory = None

        # 日志
        self.logger = logging.getLogger(self.__class__.__name__)

        # 当前步骤计数
        self._step_count = 0

    def run(self, task: TaskInstance):
        """执行任务

        Args:
            task: 任务实例

        Returns:
            执行轨迹
        """
        from evomaster.utils.types import Trajectory

        self.logger.info(f"Starting task: {task.task_id}")

        # 初始化
        self._initialize(task)

        try:
            # 执行循环
            for turn in range(self.config.max_turns):
                self.logger.debug(f"Turn {turn + 1}/{self.config.max_turns}")

                should_finish = self._step()
                if should_finish:
                    self.logger.info("Agent finished task")
                    self.trajectory.finish("completed")
                    break
            else:
                self.logger.warning("Reached max turns limit")
                self.trajectory.finish("failed", {"reason": "max_turns_exceeded"})

        except Exception as e:
            self.logger.error(f"Agent execution failed: {e}")
            self.trajectory.finish("failed", {"reason": str(e)})
            raise

        return self.trajectory

    def _initialize(self, task: TaskInstance) -> None:
        """初始化执行环境

        Args:
            task: 任务实例
        """
        from evomaster.utils.types import Trajectory

        # 创建轨迹
        self.trajectory = Trajectory(
            task_id=task.task_id,
            meta={
                "agent_version": self.VERSION,
                "task_type": task.task_type,
            }
        )

        # 创建对话
        self.current_dialog = Dialog(
            messages=[
                self._create_system_message(),
                self._create_user_message(task),
            ],
            tools=self._get_tool_specs(),
        )

        self.trajectory.dialogs.append(self.current_dialog)
        self._step_count = 0

    def _step(self) -> bool:
        """执行一步

        Returns:
            是否应该结束（True 表示结束）
        """
        self._step_count += 1

        # 准备对话（可能需要截断）
        dialog_for_query = self.context_manager.prepare_for_query(self.current_dialog)

        # 查询模型（使用 LLM）
        assistant_message = self.llm.query(dialog_for_query)
        self.current_dialog.add_message(assistant_message)

        # 创建步骤记录
        step_record = StepRecord(
            step_id=self._step_count,
            assistant_message=assistant_message,
        )

        # 如果没有工具调用，提示继续
        if not assistant_message.tool_calls:
            self._handle_no_tool_call()
            self.trajectory.add_step(step_record)
            return False

        # 处理工具调用
        should_finish = False
        for tool_call in assistant_message.tool_calls:
            self.logger.debug(f"Processing tool call: {tool_call.function.name}")

            # 检查是否是 finish 工具
            if tool_call.function.name == "finish":
                should_finish = True
                break

            # 执行工具
            observation, info = self._execute_tool(tool_call)

            # 创建工具响应消息
            tool_message = ToolMessage(
                content=observation,
                tool_call_id=tool_call.id,
                name=tool_call.function.name,
                meta={"info": info}
            )

            self.current_dialog.add_message(tool_message)
            step_record.tool_responses.append(tool_message)

        self.trajectory.add_step(step_record)
        return should_finish

    def _execute_tool(self, tool_call) -> tuple[str, dict[str, Any]]:
        """执行工具调用

        Args:
            tool_call: 工具调用

        Returns:
            (observation, info) 元组
        """
        tool_name = tool_call.function.name
        tool_args = tool_call.function.arguments

        # 记录工具调用开始
        self._log_tool_start(tool_name, tool_args)

        # 获取工具并执行
        tool = self.tools.get_tool(tool_name)
        if tool is None:
            error_msg = f"Unknown tool: {tool_name}"
            self._log_tool_end(tool_name, error_msg, {"error": "tool_not_found"})
            return error_msg, {"error": "tool_not_found"}

        try:
            # 执行工具
            observation, info = tool.execute(self.session, tool_args)
            
            # 记录工具调用结束
            self._log_tool_end(tool_name, observation, info)
            
            return observation, info
        except Exception as e:
            error_msg = f"Tool execution error: {str(e)}"
            self.logger.error(f"Tool execution failed: {e}", exc_info=True)
            self._log_tool_end(tool_name, error_msg, {"error": str(e)})
            return error_msg, {"error": str(e)}

    def _log_tool_start(self, tool_name: str, tool_args: str) -> None:
        """记录工具调用开始"""
        if self.log_to_file:
            self.logger.info("=" * 80)
            self.logger.info(f"Tool Call Start: {tool_name}")
            self.logger.info(f"Arguments: {tool_args}")
            self.logger.info("=" * 80)
        
        if self.show_in_console:
            print(f"\n[Tool Call] {tool_name}")
            if tool_args:
                # 尝试格式化JSON参数
                try:
                    import json
                    args_dict = json.loads(tool_args)
                    print(f"  Arguments: {json.dumps(args_dict, indent=2, ensure_ascii=False)}")
                except:
                    print(f"  Arguments: {tool_args}")
            print("-" * 60)

    def _log_tool_end(self, tool_name: str, observation: str, info: dict[str, Any]) -> None:
        """记录工具调用结束"""
        if self.log_to_file:
            self.logger.info("=" * 80)
            self.logger.info(f"Tool Call End: {tool_name}")
            # 截断过长的输出
            obs_display = observation
            if len(obs_display) > 2000:
                obs_display = obs_display[:2000] + "... [truncated]"
            self.logger.info(f"Output: {obs_display}")
            if info:
                self.logger.info(f"Info: {info}")
            self.logger.info("=" * 80)
        
        if self.show_in_console:
            print(f"\n[Tool Output] {tool_name}")
            print("-" * 60)
            # 一次性输出
            obs_display = observation
            if len(obs_display) > 1000:
                obs_display = obs_display[:1000] + "... [truncated]"
            print(obs_display)
            print("-" * 60)

    def _handle_no_tool_call(self) -> None:
        """处理没有工具调用的情况"""
        # 添加用户消息提示继续
        prompt = (
            "Please continue working on the task.\n"
            "When you have completed the task, use the finish tool.\n"
            "IMPORTANT: You should not ask for human help."
        )
        self.current_dialog.add_message(UserMessage(content=prompt))

    def _create_system_message(self) -> SystemMessage:
        """创建系统消息"""
        return SystemMessage(content=self._get_system_prompt())

    def _create_user_message(self, task: TaskInstance) -> UserMessage:
        """创建用户消息"""
        return UserMessage(content=self._get_user_prompt(task))

    def _get_tool_specs(self) -> list:
        """获取工具规格列表"""
        return self.tools.get_tool_specs()

    @abstractmethod
    def _get_system_prompt(self) -> str:
        """获取系统提示词

        子类必须实现此方法。
        """
        pass

    @abstractmethod
    def _get_user_prompt(self, task: TaskInstance) -> str:
        """获取用户提示词

        子类必须实现此方法。

        Args:
            task: 任务实例
        """
        pass


class Agent(BaseAgent):
    """标准 Agent 实现

    使用可配置的提示词模板。
    """

    def __init__(
        self,
        llm: BaseLLM,
        session: BaseSession,
        tools: ToolRegistry,
        system_prompt: str | None = None,
        config: AgentConfig | None = None,
        output_config: dict[str, Any] | None = None,
    ):
        """初始化 Agent

        Args:
            llm: LLM 实例
            session: 环境会话
            tools: 工具注册中心
            system_prompt: 自定义系统提示词
            config: Agent 配置
            output_config: 输出显示配置
        """
        super().__init__(llm, session, tools, config, output_config)
        self._system_prompt = system_prompt or self._default_system_prompt()

    def _default_system_prompt(self) -> str:
        """默认系统提示词"""
        return """You are a helpful AI assistant that can execute tasks using tools.

You have access to the following tools:
- execute_bash: Execute bash commands in a terminal
- str_replace_editor: View, create, and edit files
- think: Think about the problem (does not affect the environment)
- finish: Signal that you have completed the task

When you need to complete a task:
1. First understand what needs to be done
2. Use the available tools to accomplish the task
3. When finished, use the finish tool to signal completion

Always be careful with file operations and bash commands.
"""

    def _get_system_prompt(self) -> str:
<<<<<<< HEAD
        # TODO: 这里需要改英文
=======
>>>>>>> origin/dev/1.0
        """获取系统提示词，动态添加工作目录信息"""
        working_dir = self.session.config.workspace_path
        working_dir_info = f"\n\n重要提示：当前工作目录是 {working_dir}。你必须在这个目录下进行所有操作，不能切换工作目录。所有文件操作、命令执行都必须在工作目录 {working_dir} 下进行。"
        return self._system_prompt + working_dir_info

    def _get_user_prompt(self, task: TaskInstance) -> str:
        return f"""Please complete the following task:

Task ID: {task.task_id}
Task Type: {task.task_type}
Description: {task.description}

Additional Information:
{task.input_data}
"""

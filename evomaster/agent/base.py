"""EvoMaster Agent 基类

提供 Agent 的基础抽象，支持工具调用、对话管理、轨迹记录等功能。
"""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from typing import TYPE_CHECKING, Any

from pydantic import BaseModel, Field

from .context import ContextConfig, ContextManager
from .types import (
    AssistantMessage,
    Dialog,
    StepRecord,
    SystemMessage,
    TaskInstance,
    ToolCall,
    ToolMessage,
    ToolSpec,
    Trajectory,
    UserMessage,
)

if TYPE_CHECKING:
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
    - _query_model(dialog): 调用 LLM 获取响应
    """

    VERSION: str = "1.0"

    def __init__(
        self,
        session: BaseSession,
        tools: ToolRegistry,
        config: AgentConfig | None = None,
    ):
        """初始化 Agent
        
        Args:
            session: 环境会话，用于执行工具
            tools: 工具注册中心
            config: Agent 配置
        """
        self.session = session
        self.tools = tools
        self.config = config or AgentConfig()
        
        # 上下文管理器
        self.context_manager = ContextManager(self.config.context_config)
        
        # 当前对话
        self.current_dialog: Dialog | None = None
        
        # 执行轨迹
        self.trajectory: Trajectory | None = None
        
        # 日志
        self.logger = logging.getLogger(self.__class__.__name__)
        
        # 当前步骤计数
        self._step_count = 0

    def run(self, task: TaskInstance) -> Trajectory:
        """执行任务
        
        Args:
            task: 任务实例
            
        Returns:
            执行轨迹
        """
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
        
        # 查询模型
        assistant_message = self._query_model(dialog_for_query)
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

    def _execute_tool(self, tool_call: ToolCall) -> tuple[str, dict[str, Any]]:
        """执行工具调用
        
        Args:
            tool_call: 工具调用
            
        Returns:
            (observation, info) 元组
        """
        tool_name = tool_call.function.name
        tool_args = tool_call.function.arguments
        
        # 获取工具并执行
        tool = self.tools.get_tool(tool_name)
        if tool is None:
            return f"Unknown tool: {tool_name}", {"error": "tool_not_found"}
        
        try:
            return tool.execute(self.session, tool_args)
        except Exception as e:
            self.logger.error(f"Tool execution failed: {e}")
            return f"Tool execution error: {str(e)}", {"error": str(e)}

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

    def _get_tool_specs(self) -> list[ToolSpec]:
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

    @abstractmethod
    def _query_model(self, dialog: Dialog) -> AssistantMessage:
        """查询 LLM 模型
        
        子类必须实现此方法。
        
        Args:
            dialog: 当前对话
            
        Returns:
            助手响应消息
        """
        pass


class SimpleAgent(BaseAgent):
    """简单的 Agent 实现
    
    用于演示和测试，使用固定的提示词模板。
    需要注入 model_fn 来实际调用 LLM。
    """

    def __init__(
        self,
        session: BaseSession,
        tools: ToolRegistry,
        model_fn: callable,
        system_prompt: str | None = None,
        config: AgentConfig | None = None,
    ):
        """初始化简单 Agent
        
        Args:
            session: 环境会话
            tools: 工具注册中心
            model_fn: LLM 调用函数，签名为 (dialog: Dialog) -> AssistantMessage
            system_prompt: 自定义系统提示词
            config: Agent 配置
        """
        super().__init__(session, tools, config)
        self._model_fn = model_fn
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
        return self._system_prompt

    def _get_user_prompt(self, task: TaskInstance) -> str:
        return f"""Please complete the following task:

Task ID: {task.task_id}
Task Type: {task.task_type}
Description: {task.description}

Additional Information:
{task.input_data}
"""

    def _query_model(self, dialog: Dialog) -> AssistantMessage:
        """调用注入的 model function"""
        return self._model_fn(dialog)

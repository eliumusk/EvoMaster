"""EvoMaster Agent 基础实现

提供 Agent 的基础抽象，支持工具调用、对话管理、轨迹记录等功能。
"""

from __future__ import annotations

import logging
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from abc import ABC, abstractmethod
from pathlib import Path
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
    from evomaster.skills import SkillRegistry


class AgentConfig(BaseModel):
    """Agent 配置"""
    max_turns: int = Field(default=100, description="最大执行轮数")
    context_config: ContextConfig = Field(
        default_factory=ContextConfig,
        description="上下文管理配置"
    )
    parallel_mcp_tools: bool = Field(
        default=False,
        description="是否并发执行 MCP 工具调用"
    )
    max_parallel_mcp_tools: int = Field(
        default=4,
        description="MCP 工具并发上限（parallel_mcp_tools=True 时生效）"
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
        skill_registry: SkillRegistry | None = None,
        output_config: dict[str, Any] | None = None,
        config_dir: Path | str | None = None,
    ):
        """初始化 Agent

        Args:
            llm: LLM 实例
            session: 环境会话，用于执行工具
            tools: 工具注册中心
            config: Agent 配置
            skill_registry: Skills 注册中心（可选）
            output_config: 输出显示配置
            config_dir: 配置目录路径，用于加载提示词文件
        """
        self.llm = llm
        self.session = session
        self.tools = tools
        self.config = config or AgentConfig()
        self.skill_registry = skill_registry

        # 输出配置
        self.output_config = output_config or {}
        self.show_in_console = self.output_config.get("show_in_console", False)
        self.log_to_file = self.output_config.get("log_to_file", False)

        # 配置目录（用于加载提示词文件）
        self.config_dir = Path(config_dir) if config_dir else None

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

        # 存储初始系统提示词和用户提示词（用于重置）
        self._initial_system_prompt: str | None = None
        self._initial_user_prompt: str | None = None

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

        # 获取初始提示词
        system_prompt = self._get_system_prompt()
        user_prompt = self._get_user_prompt(task)

        # 保存初始提示词（用于重置）
        self._initial_system_prompt = system_prompt
        self._initial_user_prompt = user_prompt

        # 创建对话
        self.current_dialog = Dialog(
            messages=[
                SystemMessage(content=system_prompt),
                UserMessage(content=user_prompt),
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

        # 如果没有工具调用
        if not assistant_message.tool_calls:
            # 检查Agent是否启用了工具调用
            # 如果没有启用工具（enable_tools=False），则直接结束
            # 因为这种Agent只需要给出回答，不需要工具调用
            if hasattr(self, 'enable_tools') and not self.enable_tools:
                self.trajectory.add_step(step_record)
                return True  # 直接结束
            
            # 如果启用了工具但没有工具调用，提示继续
            self._handle_no_tool_call()
            self.trajectory.add_step(step_record)
            return False

        # 处理工具调用
        should_finish = False
        tool_results: dict[str, tuple[str, dict[str, Any]]] = {}
        mcp_calls: list[tuple[int, Any]] = []
        serial_calls: list[tuple[int, Any]] = []

        for idx, tool_call in enumerate(assistant_message.tool_calls):
            self.logger.debug(f"Processing tool call: {tool_call.function.name}")

            if tool_call.function.name == "finish":
                should_finish = True
                break

            tool = self.tools.get_tool(tool_call.function.name) if self.tools else None
            is_mcp_tool = bool(tool and getattr(tool, "_is_mcp_tool", False))
            if is_mcp_tool:
                mcp_calls.append((idx, tool_call))
            else:
                serial_calls.append((idx, tool_call))

        # 先执行非 MCP 工具（保持原有串行行为）
        for idx, tool_call in serial_calls:
            observation, info = self._execute_tool(tool_call)
            tool_results[str(idx)] = (observation, info)

        # 并发执行 MCP 工具（可配置）
        if mcp_calls:
            if self.config.parallel_mcp_tools:
                max_workers = max(1, min(self.config.max_parallel_mcp_tools, len(mcp_calls)))
                with ThreadPoolExecutor(max_workers=max_workers) as executor:
                    futures = {
                        executor.submit(self._execute_tool, tool_call): idx
                        for idx, tool_call in mcp_calls
                    }
                    for future in as_completed(futures):
                        idx = futures[future]
                        try:
                            observation, info = future.result()
                        except Exception as e:
                            observation, info = f"Tool execution error: {str(e)}", {"error": str(e)}
                        tool_results[str(idx)] = (observation, info)
            else:
                for idx, tool_call in mcp_calls:
                    observation, info = self._execute_tool(tool_call)
                    tool_results[str(idx)] = (observation, info)

        # 按原顺序写回 ToolMessage
        for idx, tool_call in enumerate(assistant_message.tool_calls):
            if tool_call.function.name == "finish":
                break
            result = tool_results.get(str(idx))
            if result is None:
                continue
            observation, info = result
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
        # 截断过长的输出：超过5000字符时，保留前2500和最后2500
        obs_display = observation
        if len(obs_display) > 5000:
            obs_display = obs_display[:2500] + "\n... [truncated] ...\n" + obs_display[-2500:]
        
        if self.log_to_file:
            self.logger.info("=" * 80)
            self.logger.info(f"Tool Call End: {tool_name}")
            self.logger.info(f"Output: {obs_display}")
            if info:
                self.logger.info(f"Info: {info}")
            self.logger.info("=" * 80)
        
        if self.show_in_console:
            print(f"\n[Tool Output] {tool_name}")
            print("-" * 60)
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


    def _get_tool_specs(self) -> list:
        """获取工具规格列表"""
        return self.tools.get_tool_specs()

    def load_prompt_from_file(
        self,
        prompt_file: str | Path,
        format_kwargs: dict[str, Any] | None = None,
    ) -> str:
        """从文件加载提示词

        支持相对路径（相对于config_dir）和绝对路径。
        支持使用format_kwargs进行字符串格式化（{}占位符）。

        Args:
            prompt_file: 提示词文件路径（相对或绝对）
            format_kwargs: 用于格式化提示词的参数字典（可选）

        Returns:
            提示词内容（已格式化）

        Examples:
            >>> agent.load_prompt_from_file("prompts/system_prompt.txt")
            >>> agent.load_prompt_from_file("prompts/user_prompt.txt", {"task": "完成代码任务"})
        """
        # 解析文件路径
        prompt_path = Path(prompt_file)
        if not prompt_path.is_absolute():
            if self.config_dir is None:
                raise ValueError(
                    "config_dir not set. Cannot resolve relative path. "
                    "Please provide config_dir in __init__ or use absolute path."
                )
            prompt_path = self.config_dir / prompt_file

        # 读取文件内容
        if not prompt_path.exists():
            raise FileNotFoundError(
                f"Prompt file not found: {prompt_path}\n"
                f"Please create the file or check the path."
            )

        try:
            with open(prompt_path, 'r', encoding='utf-8') as f:
                prompt_content = f.read()

            # 如果提供了format_kwargs，进行格式化
            if format_kwargs:
                try:
                    prompt_content = prompt_content.format(**format_kwargs)
                except KeyError as e:
                    self.logger.warning(
                        f"Format key {e} not found in format_kwargs. "
                        f"Available keys: {list(format_kwargs.keys())}"
                    )
                    raise

            self.logger.debug(f"Loaded prompt from: {prompt_path}")
            return prompt_content
        except Exception as e:
            raise RuntimeError(f"Failed to load prompt from {prompt_path}: {e}")

    def reset_context(self) -> None:
        """重置Agent的上下文到初始状态

        将对话重置为只包含初始的系统提示词和用户提示词。
        需要先调用initialize或手动设置_initial_system_prompt和_initial_user_prompt。
        """
        if self._initial_system_prompt is None:
            raise ValueError(
                "Cannot reset context: initial prompts not set. "
                "Please initialize the agent first or set _initial_system_prompt manually."
            )

        # 重新创建对话
        messages = [SystemMessage(content=self._initial_system_prompt)]
        if self._initial_user_prompt:
            messages.append(UserMessage(content=self._initial_user_prompt))

        self.current_dialog = Dialog(
            messages=messages,
            tools=self._get_tool_specs(),
        )

        # 重置步骤计数
        self._step_count = 0

        self.logger.info("Context reset to initial state")

    def add_user_message(self, content: str) -> None:
        """添加用户消息到当前对话

        Args:
            content: 用户消息内容
        """
        if self.current_dialog is None:
            raise ValueError(
                "No active dialog. Please initialize the agent first."
            )

        user_message = UserMessage(content=content)
        self.current_dialog.add_message(user_message)
        self.logger.debug(f"Added user message: {content[:50]}...")

    def add_assistant_message(self, content: str, tool_calls: list | None = None) -> None:
        """添加助手消息到当前对话

        Args:
            content: 助手消息内容
            tool_calls: 工具调用列表（可选）
        """
        if self.current_dialog is None:
            raise ValueError(
                "No active dialog. Please initialize the agent first."
            )

        assistant_message = AssistantMessage(content=content, tool_calls=tool_calls or [])
        self.current_dialog.add_message(assistant_message)
        content_preview = content[:50] if content else "(empty)"
        self.logger.debug(f"Added assistant message: {content_preview}...")

    def add_tool_message(
        self,
        content: str,
        tool_call_id: str,
        name: str,
        meta: dict[str, Any] | None = None,
    ) -> None:
        """添加工具消息到当前对话

        Args:
            content: 工具执行结果
            tool_call_id: 工具调用ID
            name: 工具名称
            meta: 元数据（可选）
        """
        if self.current_dialog is None:
            raise ValueError(
                "No active dialog. Please initialize the agent first."
            )

        tool_message = ToolMessage(
            content=content,
            tool_call_id=tool_call_id,
            name=name,
            meta=meta or {},
        )
        self.current_dialog.add_message(tool_message)
        self.logger.debug(f"Added tool message: {name}")

    def set_next_user_request(self, content: str) -> None:
        """设置下一次对话的用户请求

        这会添加一条用户消息到当前对话。

        Args:
            content: 用户请求内容
        """
        self.add_user_message(content)

    def get_current_dialog(self) -> Dialog | None:
        """获取当前对话

        Returns:
            当前对话对象，如果未初始化则返回None
        """
        return self.current_dialog

    def get_conversation_history(self) -> list:
        """获取对话历史

        Returns:
            消息列表
        """
        if self.current_dialog is None:
            return []
        return self.current_dialog.messages.copy()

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
    支持从配置文件加载提示词。
    """

    def __init__(
        self,
        llm: BaseLLM,
        session: BaseSession,
        tools: ToolRegistry,
        system_prompt_file: str | Path | None = None,
        user_prompt_file: str | Path | None = None,
        prompt_format_kwargs: dict[str, Any] | None = None,
        config: AgentConfig | None = None,
        skill_registry: SkillRegistry | None = None,
        output_config: dict[str, Any] | None = None,
        config_dir: Path | str | None = None,
        enable_tools: bool = True,
    ):
        """初始化 Agent

        Args:
            llm: LLM 实例
            session: 环境会话
            tools: 工具注册中心
            system_prompt_file: 系统提示词文件路径（相对于config_dir或绝对路径）
            user_prompt_file: 用户提示词文件路径（相对于config_dir或绝对路径）
            prompt_format_kwargs: 用于格式化提示词的参数字典（{}占位符）
            config: Agent 配置
            skill_registry: Skills 注册中心（可选）
            output_config: 输出显示配置
            config_dir: 配置目录路径，用于加载提示词文件
            enable_tools: 是否启用工具调用（如果False，则tools可以为None或空）
        """
        super().__init__(llm, session, tools, config, skill_registry, output_config, config_dir=config_dir)
        

        # 存储提示词
        self._system_prompt: str | None = None
        self._user_prompt: str | None = None
        self._prompt_format_kwargs = prompt_format_kwargs or {}
        
        # 加载系统提示词（优先级：system_prompt_file > 默认）
        if system_prompt_file:
            self._system_prompt = self.load_prompt_from_file(
                system_prompt_file,
                format_kwargs=self._prompt_format_kwargs
            )
        else:
            self._system_prompt = self._default_system_prompt()
        
        # 加载用户提示词（可选）
        if user_prompt_file:
            self._user_prompt = self.load_prompt_from_file(
                user_prompt_file,
                format_kwargs=self._prompt_format_kwargs
            )
        
        # 工具调用支持
        self.enable_tools = enable_tools

    def _default_system_prompt(self) -> str:
        """默认系统提示词"""
        prompt = """You are a helpful AI assistant that can execute tasks using tools.

You have access to the following tools:
- execute_bash: Execute bash commands in a terminal
- str_replace_editor: View, create, and edit files
- think: Think about the problem (does not affect the environment)
- finish: Signal that you have completed the task
"""

        # 如果有 skill_registry，添加 skills 信息
        if self.skill_registry is not None:
            skills_info = self.skill_registry.get_meta_info_context()
            if skills_info:
                prompt += f"\n{skills_info}\n"
                prompt += """
You can use the 'use_skill' tool to:
1. Get detailed information about a skill: action='get_info'
2. Get reference documentation: action='get_reference'
3. Run scripts from Operator skills: action='run_script'
"""

        prompt += """
When you need to complete a task:
1. First understand what needs to be done
2. Check if any available skills can help you
3. Use the available tools to accomplish the task
4. When finished, use the finish tool to signal completion

Always be careful with file operations and bash commands.
"""
        return prompt

    def _get_system_prompt(self) -> str:
        """获取系统提示词，动态添加工作目录信息"""
        working_dir = self.session.config.workspace_path
        # 将相对路径转换为绝对路径
        working_dir_abs = str(Path(working_dir).absolute())
        working_dir_info = f"\n\n重要提示：当前工作目录是 {working_dir_abs}。你必须在这个目录下进行所有操作，不能切换工作目录。所有文件操作、命令执行都必须在工作目录 {working_dir_abs} 下进行。"
        return self._system_prompt + working_dir_info

    def _get_user_prompt(self, task: TaskInstance) -> str:
        """获取用户提示词"""
        # 如果设置了用户提示词，使用它（可以包含{}占位符）
        if self._user_prompt:
            try:
                return self._user_prompt.format(
                    task_id=task.task_id,
                    task_type=task.task_type,
                    description=task.description,
                    input_data=task.input_data,
                    **self._prompt_format_kwargs
                )
            except KeyError:
                # 如果格式化失败，直接返回（可能没有占位符）
                return self._user_prompt
        
        # 默认用户提示词
        return f"""Please complete the following task:

Task ID: {task.task_id}
Task Type: {task.task_type}
Description: {task.description}

Additional Information:
{task.input_data}
"""

    def _get_tool_specs(self) -> list:
        """获取工具规格列表"""
        if not self.enable_tools or self.tools is None:
            return []
        return self.tools.get_tool_specs()

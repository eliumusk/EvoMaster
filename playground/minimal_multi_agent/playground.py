"""多智能体 Playground

展示如何使用多个Agent协作完成任务。
包含Planning Agent和Coding Agent的工作流。
"""

import logging
import sys
from pathlib import Path
from typing import Any

# 确保可以导入evomaster模块
project_root = Path(__file__).parent.parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from evomaster.core import BasePlayground
from evomaster.agent import Agent, AgentConfig
from evomaster.agent.context import ContextConfig
from evomaster.utils.types import TaskInstance


class MultiAgentPlayground(BasePlayground):
    """多智能体 Playground

    实现Planning Agent和Coding Agent的协作工作流：
    1. Planning Agent分析任务并制定计划
    2. Coding Agent根据计划执行代码任务
    """

    def __init__(self, config_dir: str | Path | None = None):
        """初始化多智能体 Playground

        Args:
            config_dir: 配置目录路径
        """
        super().__init__(config_dir=config_dir)
        self.logger = logging.getLogger(self.__class__.__name__)
        
        # 存储多个Agent
        self.planning_agent: Agent | None = None
        self.coding_agent: Agent | None = None
        
        # 初始化mcp_manager（BasePlayground.cleanup需要）
        self.mcp_manager = None

    def setup(self) -> None:
        """初始化所有组件

        覆盖基类方法，创建多个Agent。
        每个Agent使用独立的LLM实例，确保日志记录独立。
        """
        self.logger.info("Setting up multi-agent playground...")

        # 1. 准备 LLM 配置（每个Agent会创建独立的LLM实例）
        llm_config_dict = self.config_manager.get_llm_config()
        self._llm_config_dict = llm_config_dict  # 保存配置供后续使用

        # 2. 创建 Session（所有Agent共享）
        if self.session is None:
            from evomaster.agent.session import LocalSession, LocalSessionConfig, DockerSession, DockerSessionConfig
            
            session_type = self.config.session.get("type", "local")
            if session_type == "docker":
                session_config_dict = self.config.session.get("docker", {}).copy()
                if "working_dir" in session_config_dict and "workspace_path" not in session_config_dict:
                    session_config_dict["workspace_path"] = session_config_dict["working_dir"]
                elif "workspace_path" in session_config_dict and "working_dir" not in session_config_dict:
                    session_config_dict["working_dir"] = session_config_dict["workspace_path"]
                elif "workspace_path" not in session_config_dict and "working_dir" not in session_config_dict:
                    session_config_dict["workspace_path"] = "/workspace"
                    session_config_dict["working_dir"] = "/workspace"
                session_config = DockerSessionConfig(**session_config_dict)
                self.session = DockerSession(session_config)
                self.logger.info(f"Using Docker session with image: {session_config.image}")
            else:
                session_config_dict = self.config.session.get("local", {}).copy()
                if "working_dir" in session_config_dict and "workspace_path" not in session_config_dict:
                    session_config_dict["workspace_path"] = session_config_dict["working_dir"]
                elif "workspace_path" in session_config_dict and "working_dir" not in session_config_dict:
                    session_config_dict["working_dir"] = session_config_dict["workspace_path"]
                session_config = LocalSessionConfig(**session_config_dict)
                self.session = LocalSession(session_config)
                self.logger.info("Using Local session")
        
        if not self.session.is_open:
            self.session.open()
        else:
            self.logger.debug("Session already open, reusing existing session")

        # 3. 创建工具注册表（Coding Agent使用）
        from evomaster.agent import create_default_registry
        self.tools = create_default_registry()

        # 3.5. 初始化 MCP 工具（如果配置了）
        self.mcp_manager = None
        if hasattr(self.config, 'mcp') or hasattr(self.config, 'mcp_servers'):
            self.mcp_manager = self._setup_mcp_tools()

        # 4. 创建多个Agent（每个Agent使用独立的LLM实例）
        agents_config = getattr(self.config, 'agents', {})
        if not agents_config:
            raise ValueError(
                "No agents configuration found. "
                "Please add 'agents' section to config.yaml"
            )

        # 创建Planning Agent（使用独立的LLM实例）
        if 'planning' in agents_config:
            planning_config = agents_config['planning']
            self.planning_agent = self._create_agent(
                name="planning",
                agent_config=planning_config,
                enable_tools=planning_config.get('enable_tools', False),
            )
            self.logger.info("Planning Agent created")

        # 创建Coding Agent（使用独立的LLM实例）
        if 'coding' in agents_config:
            coding_config = agents_config['coding']
            self.coding_agent = self._create_agent(
                name="coding",
                agent_config=coding_config,
                enable_tools=coding_config.get('enable_tools', True),
            )
            self.logger.info("Coding Agent created")

        self.logger.info("Multi-agent playground setup complete")

    def _create_agent(
        self,
        name: str,
        agent_config: dict[str, Any],
        enable_tools: bool = True,
    ) -> Agent:
        """创建Agent实例

        每个Agent使用独立的LLM实例，确保日志记录独立。

        Args:
            name: Agent名称
            agent_config: Agent配置字典
            enable_tools: 是否启用工具调用

        Returns:
            Agent实例
        """
        # 提取Agent配置
        max_turns = agent_config.get('max_turns', 20)
        context_config_dict = agent_config.get('context', {})
        context_config = ContextConfig(**context_config_dict)
        agent_cfg = AgentConfig(max_turns=max_turns, context_config=context_config)

        # 获取输出配置
        llm_output_config = self.config.llm_output if hasattr(self.config, 'llm_output') else {}
        if isinstance(llm_output_config, dict):
            output_config = llm_output_config
        else:
            output_config = {}

        # 为每个Agent创建独立的LLM实例
        # 这样可以确保每个Agent的日志记录（特别是system和user prompt）都是独立的
        from evomaster.utils import LLMConfig, create_llm
        llm = create_llm(LLMConfig(**self._llm_config_dict), output_config=output_config)
        self.logger.debug(f"Created independent LLM instance for {name} agent")

        # 获取提示词文件路径
        system_prompt_file = agent_config.get('system_prompt_file')
        user_prompt_file = agent_config.get('user_prompt_file')

        # 获取提示词格式化参数（如果有）
        prompt_format_kwargs = agent_config.get('prompt_format_kwargs', {})

        # 创建Agent
        agent = Agent(
            llm=llm,
            session=self.session,
            tools=self.tools if enable_tools else None,
            system_prompt_file=system_prompt_file,
            user_prompt_file=user_prompt_file,
            prompt_format_kwargs=prompt_format_kwargs,
            config=agent_cfg,
            output_config=output_config,
            config_dir=self.config_dir,
            enable_tools=enable_tools,
        )

        return agent

    def run_multi_agent_task(self, task_description: str) -> dict[str, Any]:
        """运行多智能体任务

        工作流：
        1. Planning Agent分析任务并制定计划
        2. Coding Agent根据计划执行代码任务

        Args:
            task_description: 任务描述

        Returns:
            执行结果字典
        """
        self.logger.info("Starting multi-agent task execution")
        self.logger.info(f"Task: {task_description}")

        results = {
            'task_description': task_description,
            'planning_result': None,
            'coding_result': None,
            'status': 'running',
        }

        try:
            # Step 1: Planning Agent制定计划
            if self.planning_agent:
                self.logger.info("=" * 60)
                self.logger.info("Step 1: Planning Agent analyzing task...")
                self.logger.info("=" * 60)

                planning_task = TaskInstance(
                    task_id="planning_task",
                    task_type="planning",
                    description=task_description,
                    input_data={},
                )

                planning_trajectory = self.planning_agent.run(planning_task)
                
                # 提取Planning Agent的回答
                planning_result = self._extract_agent_response(planning_trajectory)
                results['planning_result'] = planning_result
                
                self.logger.info("Planning completed")
                self.logger.info(f"Planning result: {planning_result[:200]}...")

            # Step 2: Coding Agent执行任务
            if self.coding_agent:
                self.logger.info("=" * 60)
                self.logger.info("Step 2: Coding Agent executing task...")
                self.logger.info("=" * 60)

                # 准备Coding Agent的用户提示词格式化参数
                # 使用prompt_format_kwargs来传递planning_result
                original_format_kwargs = self.coding_agent._prompt_format_kwargs.copy()
                self.coding_agent._prompt_format_kwargs.update({
                    'planning_result': results.get('planning_result', '')
                })

                # 创建任务实例
                coding_task = TaskInstance(
                    task_id="coding_task",
                    task_type="coding",
                    description=task_description,
                    input_data={},
                )

                coding_trajectory = self.coding_agent.run(coding_task)
                
                # 恢复原始格式化参数
                self.coding_agent._prompt_format_kwargs = original_format_kwargs

                # 提取Coding Agent的结果
                coding_result = self._extract_agent_response(coding_trajectory)
                results['coding_result'] = coding_result
                results['coding_trajectory'] = coding_trajectory

                self.logger.info("Coding completed")
                self.logger.info(f"Coding status: {coding_trajectory.status}")

            results['status'] = 'completed'
            self.logger.info("Multi-agent task execution completed")

        except Exception as e:
            self.logger.error(f"Multi-agent task execution failed: {e}", exc_info=True)
            results['status'] = 'failed'
            results['error'] = str(e)

        return results

    def _extract_agent_response(self, trajectory: Any) -> str:
        """从轨迹中提取Agent的最终回答

        Args:
            trajectory: 执行轨迹

        Returns:
            Agent的回答文本
        """
        if not trajectory or not trajectory.dialogs:
            return ""

        # 获取最后一个对话
        last_dialog = trajectory.dialogs[-1]
        
        # 查找最后一个助手消息
        for message in reversed(last_dialog.messages):
            if hasattr(message, 'role') and message.role.value == 'assistant':
                if hasattr(message, 'content') and message.content:
                    return message.content
        
        return ""


    def run(self, task_description: str, output_file: str | None = None) -> dict:
        """运行工作流（覆盖基类方法）

        Args:
            task_description: 任务描述
            output_file: 结果保存文件（可选）

        Returns:
            运行结果
        """
        try:
            self.setup()
            result = self.run_multi_agent_task(task_description)

            # 保存结果
            if output_file:
                import json
                output_path = Path(output_file)
                output_path.parent.mkdir(parents=True, exist_ok=True)
                with open(output_path, 'w', encoding='utf-8') as f:
                    # 将trajectory转换为可序列化的格式
                    serializable_result = {
                        'task_description': result.get('task_description'),
                        'planning_result': result.get('planning_result'),
                        'coding_result': result.get('coding_result'),
                        'status': result.get('status'),
                        'error': result.get('error'),
                    }
                    json.dump(serializable_result, f, ensure_ascii=False, indent=2)

            return result

        finally:
            self.cleanup()


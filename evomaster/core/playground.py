"""EvoMaster Playground 基类

定义工作流的通用执行逻辑。
"""

import logging
from pathlib import Path

from evomaster.config import ConfigManager
from evomaster.utils import LLMConfig, create_llm
from evomaster.agent import create_default_registry
from evomaster.agent.session import LocalSession, LocalSessionConfig

from .exp import BaseExp


class BasePlayground:
    """Playground 基类

    定义工作流的通用生命周期管理：
    1. 加载配置
    2. 初始化所有组件
    3. 创建并运行实验
    4. 清理资源

    具体 playground 可以：
    - 继承此类
    - 覆盖 _create_exp() 以使用自定义 Exp 类
    - 覆盖 setup() 以添加额外初始化逻辑
    """

    def __init__(self, config_dir: str | Path | None = None):
        """初始化 Playground

        Args:
            config_dir: 配置目录（默认为 configs/）
        """
        if config_dir is None:
            config_dir = Path(__file__).parent.parent.parent / "configs"

        self.config_dir = Path(config_dir)
        self.config_manager = ConfigManager(config_dir=self.config_dir)
        self.config = self.config_manager.load()
        self.logger = logging.getLogger(self.__class__.__name__)

        # 组件存储
        self.session = None
        self.agent = None
        self.tools = None

    def setup(self) -> None:
        """初始化所有组件

        具体实现包括：
        1. 创建 LLM
        2. 创建 Session
        3. 加载 Skills（如果启用）
        4. 创建工具
        5. 创建 Agent

        子类可以覆盖此方法添加额外逻辑。
        """
        self.logger.info("Setting up playground...")

        # 1. 创建 LLM
        llm_config_dict = self.config_manager.get_llm_config()
        llm = create_llm(LLMConfig(**llm_config_dict))

        # 2. 创建本地 Session
        session_config_dict = self.config.session.get("local", {})
        session_config = LocalSessionConfig(**session_config_dict)
        self.session = LocalSession(session_config)
        self.session.open()

        # 3. 加载 Skills（如果启用）
        skill_registry = None
        # 将 config 转为字典以支持额外字段访问
        config_dict = self.config.model_dump()
        skills_config = config_dict.get("skills", {})
        if skills_config.get("enabled", False):
            self.logger.info("Skills enabled, loading skill registry...")
            from pathlib import Path
            from evomaster.skills import SkillRegistry

            skills_root = Path(skills_config.get("skills_root", "evomaster/skills"))
            skill_registry = SkillRegistry(skills_root)
            self.logger.info(f"Loaded {len(skill_registry.get_all_skills())} skills")

        # 4. 创建工具注册表（传入 skill_registry）
        self.tools = create_default_registry(skill_registry)

        # 5. 创建 Agent
        from evomaster.agent import Agent, AgentConfig

        agent_config_dict = self.config.agent.copy()
        # 从 config_dict 中获取 system_prompt（如果有的话）
        system_prompt = agent_config_dict.pop("system_prompt", config_dict.get("system_prompt", None))

        agent_cfg = AgentConfig(**agent_config_dict)

        self.agent = Agent(
            llm=llm,
            session=self.session,
            tools=self.tools,
            system_prompt=system_prompt,
            config=agent_cfg,
            skill_registry=skill_registry,  # 传入 skill_registry
        )

        self.logger.info("Playground setup complete")

    def _create_exp(self):
        """创建 Exp 实例

        子类可以覆盖此方法使用自定义 Exp 类。
        """
        return BaseExp(self.agent, self.config)

    def run(self, task_description: str, output_file: str | None = None) -> dict:
        """运行工作流

        Args:
            task_description: 任务描述
            output_file: 结果保存文件（可选）

        Returns:
            运行结果
        """
        try:
            self.setup()

            # 创建并运行实验
            exp = self._create_exp()

            self.logger.info("Running experiment...")
            result = exp.run(task_description)

            # 保存结果
            if output_file:
                exp.save_results(output_file)

            return result

        finally:
            self.cleanup()

    def cleanup(self) -> None:
        """清理资源"""
        if self.session:
            try:
                self.session.close()
                self.logger.debug("Session closed")
            except Exception as e:
                self.logger.warning(f"Error closing session: {e}")

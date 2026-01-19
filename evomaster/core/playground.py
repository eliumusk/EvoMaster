"""EvoMaster Playground 基类

定义工作流的通用执行逻辑。
"""

import logging
import sys
from pathlib import Path

from evomaster.config import ConfigManager
from evomaster.utils import LLMConfig, create_llm
from evomaster.agent import create_default_registry
from evomaster.agent.session import LocalSession, LocalSessionConfig, DockerSession, DockerSessionConfig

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

        # 设置日志文件路径（如果配置了）
        self._setup_logging()

        # 组件存储
        self.session = None
        self.agent = None
        self.tools = None

    def _setup_logging(self) -> None:
        """设置日志文件路径
        
        优化：使用覆盖模式（mode='w'）避免日志累积。
        如果需要保留历史日志，可以在配置中使用带时间戳的文件名。
        """
        log_path = getattr(self.config.logging, 'log_path', None)
        if log_path:
            # 确保日志目录存在
            log_file = Path(log_path)
            log_file.parent.mkdir(parents=True, exist_ok=True)
            
            # 创建文件处理器（覆盖模式，避免日志累积）
            file_handler = logging.FileHandler(log_file, mode='w', encoding='utf-8')
            file_handler.setLevel(getattr(logging, self.config.logging.level))
            file_handler.setFormatter(logging.Formatter(self.config.logging.format))
            
            # 添加到根logger（这样所有logger都会记录到文件）
            root_logger = logging.getLogger()
            root_logger.addHandler(file_handler)
            
            self.log_path = log_path
            self.logger.info(f"Logging to file: {log_path} (overwrite mode)")
        else:
            self.log_path = None

    def setup(self) -> None:
        """初始化所有组件

        具体实现包括：
        1. 创建 LLM
        2. 创建 Session（如果尚未创建）
        3. 创建工具
        4. 创建 Agent

        子类可以覆盖此方法添加额外逻辑。
        """
        self.logger.info("Setting up playground...")

        # 1. 创建 LLM
        llm_config_dict = self.config_manager.get_llm_config()
        
        # 获取 LLM 输出配置
        llm_output_config = self.config.llm_output if hasattr(self.config, 'llm_output') else {}
        if isinstance(llm_output_config, dict):
            output_config = llm_output_config
        else:
            output_config = {}
        
        llm = create_llm(LLMConfig(**llm_config_dict), output_config=output_config)

        # 2. 创建 Session（根据配置选择类型，如果尚未创建）
        if self.session is None:
            session_type = self.config.session.get("type", "local")  # 默认使用 local
            if session_type == "docker":
                session_config_dict = self.config.session.get("docker", {}).copy()
                # 同步 working_dir 和 workspace_path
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
                # 同步 working_dir 和 workspace_path
                if "working_dir" in session_config_dict and "workspace_path" not in session_config_dict:
                    session_config_dict["workspace_path"] = session_config_dict["working_dir"]
                elif "workspace_path" in session_config_dict and "working_dir" not in session_config_dict:
                    session_config_dict["working_dir"] = session_config_dict["workspace_path"]
                session_config = LocalSessionConfig(**session_config_dict)
                self.session = LocalSession(session_config)
                self.logger.info("Using Local session")
        
        # 打开 Session（如果尚未打开）
        if not self.session.is_open:
            self.session.open()
        else:
            self.logger.debug("Session already open, reusing existing session")

        # 3. 创建工具注册表
        self.tools = create_default_registry()

        # 4. 创建 Agent
        from evomaster.agent import Agent, AgentConfig

        agent_config_dict = self.config.agent.copy()
        system_prompt = agent_config_dict.pop("system_prompt", self.config.system_prompt)

        agent_cfg = AgentConfig(**agent_config_dict)

        # 获取输出配置
        llm_output_config = self.config.llm_output if hasattr(self.config, 'llm_output') else {}
        if isinstance(llm_output_config, dict):
            output_config = llm_output_config
        else:
            output_config = {}

        self.agent = Agent(
            llm=llm,
            session=self.session,
            tools=self.tools,
            system_prompt=system_prompt,
            config=agent_cfg,
            output_config=output_config,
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
        """清理资源
        
        对于 DockerSession，如果 auto_remove=False，则保留容器不关闭 session，
        以便在后续运行中复用同一个容器。
        """
        if self.session:
            # 检查是否是 DockerSession 且配置了保留容器
            should_keep_session = False
            if isinstance(self.session, DockerSession):
                if not self.session.config.auto_remove:
                    should_keep_session = True
                    self.logger.info("Keeping Docker session and container for reuse (auto_remove=False)")
            
            if not should_keep_session:
                try:
                    self.session.close()
                    self.logger.debug("Session closed")
                except Exception as e:
                    self.logger.warning(f"Error closing session: {e}")
            else:
                # 只标记关闭状态，但不实际关闭 session（容器继续运行）
                self.logger.debug("Session marked as closed but container kept running")

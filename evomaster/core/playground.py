"""EvoMaster Playground 基类

定义工作流的通用执行逻辑。
"""
import threading
import asyncio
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
        self._mcp_loop = None
        self._mcp_thread = None


        # 设置日志文件路径（如果配置了）
        self._setup_logging()

        # 组件存储
        self.session = None
        self.agent = None
        self.tools = None
    
    def _start_loop_in_thread(self) -> threading.Thread:

        def _runner():
            asyncio.set_event_loop(self._mcp_loop)
            self._mcp_loop.run_forever()

        t = threading.Thread(target=_runner, daemon=True)
        t.start()
        return t
    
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

        # 3.5. 初始化 MCP 工具（如果配置了）
        self.mcp_manager = None
        if hasattr(self.config, 'mcp') or hasattr(self.config, 'mcp_servers'):
            self.mcp_manager = self._setup_mcp_tools()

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

    def _setup_mcp_tools(self):
        """初始化 MCP 工具

        从 MCP 配置文件（JSON 格式）读取服务器列表，初始化连接并注册工具。

        Returns:
            MCPToolManager 实例，如果配置无效则返回 None
        """
        from evomaster.agent.tools import MCPToolManager
        import asyncio
        import json
        from pathlib import Path

        # 1. 检查 MCP 配置
        mcp_config = getattr(self.config, 'mcp', None)
        if not mcp_config:
            self.logger.debug("MCP not configured, skipping")
            return None

        # 2. 检查配置格式
        if not isinstance(mcp_config, dict):
            self.logger.error("Invalid MCP config format, expected dict")
            return None

        # 3. 检查是否启用
        if not mcp_config.get('enabled', True):
            self.logger.info("MCP is disabled in config")
            return None

        # 4. 获取配置文件路径
        config_file = mcp_config.get('config_file', 'mcp_config.json')

        # 5. 解析配置文件路径
        config_path = Path(config_file)
        if not config_path.is_absolute():
            config_path = self.config_manager.config_dir / config_path

        if not config_path.exists():
            self.logger.warning(f"MCP config file not found: {config_path}")
            return None

        # 5. 加载 MCP 配置
        self.logger.info(f"Loading MCP config from: {config_path}")
        try:
            with open(config_path, 'r', encoding='utf-8') as f:
                mcp_servers_config = json.load(f)
        except Exception as e:
            self.logger.error(f"Failed to load MCP config: {e}")
            return None

        # 6. 解析服务器配置
        servers = self._parse_mcp_servers(mcp_servers_config)
        if not servers:
            self.logger.warning("No valid MCP servers found in config")
            return None

        # 7. 初始化 MCP 管理器
        self.logger.info("Setting up MCP tools...")
        manager = MCPToolManager()

        # 8. 异步初始化 MCP 服务器
        async def init_mcp_servers():
            for server_config in servers:
                try:
                    await manager.add_server(**server_config)
                except Exception as e:
                    self.logger.error(f"Failed to add MCP server {server_config.get('name')}: {e}")

        # 创建并保存一个“长期存在”的 loop，专门给 MCP 用
        if self._mcp_loop is None or self._mcp_loop.is_closed():
            self._mcp_loop = asyncio.new_event_loop()
            self._mcp_thread = self._start_loop_in_thread()

        manager.loop = self._mcp_loop

        # ✅ 往 mcp_loop 提交协程
        future = asyncio.run_coroutine_threadsafe(init_mcp_servers(), self._mcp_loop)
        future.result()  # 阻塞等待初始化完成（同步代码里只能这么等）

        # 9. 注册 MCP 工具到主工具注册表
        manager.register_tools(self.tools)

        tool_count = len(manager.get_tool_names())
        server_count = len(manager.get_server_names())
        self.logger.info(f"MCP tools setup complete: {tool_count} tools from {server_count} servers")

        return manager

    def _parse_mcp_servers(self, mcp_config: dict) -> list[dict]:
        """解析 MCP 服务器配置

        支持标准 MCP 格式和扩展格式。

        Args:
            mcp_config: MCP 配置字典

        Returns:
            服务器配置列表
        """
        servers = []
        mcp_servers = mcp_config.get('mcpServers', {})

        for name, config in mcp_servers.items():
            if 'command' in config:
                # 标准格式（stdio）
                servers.append({
                    'name': name,
                    'transport': 'stdio',
                    'command': config['command'],
                    'args': config.get('args', []),
                    'env': config.get('env', {})
                })
            elif 'transport' in config:
                # 扩展格式（http/sse）
                transport = config['transport'].lower()
                if transport in ['http', 'sse', 'streamable_http', 'streamable-http']:
                    servers.append({
                        'name': name,
                        'transport': transport,
                        'url': config['url'],
                        'headers': config.get('headers', {})
                    })
                else:
                    self.logger.warning(f"Unsupported transport for server {name}: {transport}")
            else:
                self.logger.warning(f"Invalid config for server {name}: missing 'command' or 'transport'")

        return servers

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
        if self.mcp_manager:
            try:
                loop = self._mcp_loop
                t = self._mcp_thread

                if loop is not None and not loop.is_closed():
                    # 1) 先在 MCP loop 里执行异步 cleanup
                    fut = asyncio.run_coroutine_threadsafe(self.mcp_manager.cleanup(), loop)
                    fut.result()

                    # 2) 停 loop
                    if loop.is_running():
                        loop.call_soon_threadsafe(loop.stop)

                    # 3) 等线程退出 run_forever
                    if t is not None and t.is_alive():
                        t.join(timeout=5)

                    # 4) 确认 loop 不跑了再 close
                    if not loop.is_closed():
                        loop.close()

                self._mcp_loop = None
                self._mcp_thread = None

            except Exception as e:
                self.logger.warning(f"Error cleaning up MCP: {e}")


        # # 清理 MCP 连接
        # if self.mcp_manager:
        #     try:
        #         import asyncio
        #         asyncio.run(self.mcp_manager.cleanup())
        #         self.logger.debug("MCP connections cleaned up")
        #     except Exception as e:
        #         self.logger.warning(f"Error cleaning up MCP: {e}")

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

"""EvoMaster Playground 基类

定义工作流的通用执行逻辑。
"""

import logging
import sys
import shutil
from pathlib import Path
from datetime import datetime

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

    def __init__(self, config_dir: str | Path | None = None, config_path: str | Path | None = None):
        """初始化 Playground

        Args:
            config_dir: 配置目录（默认为 configs/）
            config_path: 配置文件完整路径（如果提供，会覆盖 config_dir）
        """
        # 如果提供了 config_path，从中提取 config_dir 和 config_file
        if config_path is not None:
            config_path = Path(config_path)
            self.config_dir = config_path.parent
            config_file = config_path.name
        else:
            # 否则使用 config_dir 和默认的 config.yaml
            if config_dir is None:
                config_dir = Path(__file__).parent.parent.parent / "configs"
            self.config_dir = Path(config_dir)
            config_file = None  # 使用 ConfigManager 的默认值 config.yaml

        self.config_manager = ConfigManager(config_dir=self.config_dir, config_file=config_file)
        self.config = self.config_manager.load()
        self.config_path = self.config_dir / self.config_manager.config_file  # 保存实际使用的配置文件路径
        self.logger = logging.getLogger(self.__class__.__name__)

        # Run 目录管理
        self.run_dir = None
        self.log_file_handler = None

        # 组件存储
        self.session = None
        self.agent = None
        self.tools = None

    def set_run_dir(self, run_dir: str | Path, task_id: str | None = None) -> None:
        """设置 run 目录并创建目录结构

        创建以下目录结构：
        - run_dir/config.yaml (配置文件副本)
        - run_dir/logs/ (日志文件)
        - run_dir/trajectories/ (对话轨迹)
        - run_dir/workspace/ 或 run_dir/workspaces/{task_id}/ (工作空间)

        Args:
            run_dir: Run 目录路径
            task_id: 任务 ID（可选）。如果提供，workspace 会创建在 workspaces/{task_id} 下，
                    用于批量任务场景
        """
        self.run_dir = Path(run_dir)
        self.task_id = task_id
        self.run_dir.mkdir(parents=True, exist_ok=True)

        # 创建子目录
        (self.run_dir / "logs").mkdir(exist_ok=True)
        (self.run_dir / "trajectories").mkdir(exist_ok=True)

        # 复制配置文件到 run_dir（只在第一个 task 时复制，避免并发冲突）
        config_copy = self.run_dir / "config.yaml"
        if self.config_path.exists() and not config_copy.exists():
            shutil.copy2(self.config_path, config_copy)
            self.logger.info(f"Copied config to: {config_copy}")

        # 创建 workspace 目录
        if task_id:
            # 批量任务模式：workspaces/{task_id}/
            (self.run_dir / "workspaces").mkdir(exist_ok=True)
            workspace_path = self.run_dir / "workspaces" / task_id
            workspace_path.mkdir(exist_ok=True)
        else:
            # 单任务模式：workspace/
            workspace_path = self.run_dir / "workspace"
            workspace_path.mkdir(exist_ok=True)

        # 动态更新配置中的 workspace_path
        self._update_workspace_path(workspace_path)

        # 设置日志文件到 run_dir/logs/
        self._setup_logging()

        self.logger.info(f"Run directory: {self.run_dir}")
        if task_id:
            self.logger.info(f"Task ID: {task_id}")
            self.logger.info(f"Workspace: {workspace_path}")

    def _update_workspace_path(self, workspace_path: Path) -> None:
        """动态更新配置中的 workspace_path

        在 Session 创建之前调用，确保 Session 使用 run_dir 下的 workspace。

        Args:
            workspace_path: 新的 workspace 路径（通常是 run_dir/workspace 或 run_dir/workspaces/{task_id}）
        """
        workspace_path_str = str(workspace_path.absolute())

        # 更新 session 配置中的 workspace_path 和 working_dir
        if hasattr(self.config, 'session'):
            session_config = self.config.session

            # 对于 dict 类型的配置
            if isinstance(session_config, dict):
                session_type = session_config.get('type', 'local')

                # 更新 Local Session
                if session_type == 'local' and 'local' in session_config:
                    session_config['local']['workspace_path'] = workspace_path_str
                    session_config['local']['working_dir'] = workspace_path_str
                    self.logger.debug(f"Updated local workspace path to: {workspace_path_str}")

                # 更新 Docker Session
                elif session_type == 'docker' and 'docker' in session_config:
                    docker_config = session_config['docker']
                    container_workspace = docker_config.get('working_dir', '/workspace')

                    # 更新 volumes 挂载
                    if 'volumes' not in docker_config:
                        docker_config['volumes'] = {}
                    docker_config['volumes'][workspace_path_str] = container_workspace

                    # 更新 workspace_path
                    docker_config['workspace_path'] = container_workspace
                    docker_config['working_dir'] = container_workspace

                    self.logger.debug(f"Updated Docker volume: {workspace_path_str} -> {container_workspace}")

            # 对于 Pydantic 模型（如果已加载）
            elif hasattr(session_config, 'local') and hasattr(session_config.local, 'workspace_path'):
                session_config.local.workspace_path = workspace_path_str
                session_config.local.working_dir = workspace_path_str
            elif hasattr(session_config, 'docker') and hasattr(session_config.docker, 'workspace_path'):
                session_config.docker.workspace_path = workspace_path_str
                session_config.docker.working_dir = workspace_path_str

        self.logger.info(f"Updated workspace path to: {workspace_path_str}")


    def _setup_logging(self) -> None:
        """设置日志文件路径

        优先级：
        1. 如果设置了 run_dir，则使用 run_dir/logs/{task_id}.log 或 run_dir/logs/evomaster.log
        2. 否则使用配置文件中的 log_path
        3. 如果都没有，则不记录到文件
        """
        # 移除旧的文件处理器（如果存在）
        if self.log_file_handler:
            root_logger = logging.getLogger()
            root_logger.removeHandler(self.log_file_handler)
            self.log_file_handler.close()
            self.log_file_handler = None

        # 确定日志文件路径
        log_file = None
        if self.run_dir:
            # 优先使用 run_dir
            if hasattr(self, 'task_id') and self.task_id:
                # 批量任务模式：使用 task_id.log
                log_file = self.run_dir / "logs" / f"{self.task_id}.log"
            else:
                # 单任务模式：使用 evomaster.log
                log_file = self.run_dir / "logs" / "evomaster.log"
        else:
            # 使用配置文件中的路径
            log_path = getattr(self.config.logging, 'log_path', None)
            if log_path:
                log_file = Path(log_path)

        if log_file:
            # 确保日志目录存在
            log_file.parent.mkdir(parents=True, exist_ok=True)

            # 创建文件处理器（覆盖模式）
            self.log_file_handler = logging.FileHandler(log_file, mode='w', encoding='utf-8')
            self.log_file_handler.setLevel(getattr(logging, self.config.logging.level))
            self.log_file_handler.setFormatter(logging.Formatter(self.config.logging.format))

            # 添加到根logger
            root_logger = logging.getLogger()
            root_logger.addHandler(self.log_file_handler)

            self.log_path = str(log_file)
            self.logger.info(f"Logging to file: {log_file}")
        else:
            self.log_path = None

    def _load_system_prompt_from_file(self) -> None:
        """从文件加载 system prompt

        必须在配置中指定 system_prompt_file，prompt 只能从文件加载。
        这种设计方便 multi-agent 扩展，每个 agent 可以有独立的 prompt 文件。

        配置示例：
        system_prompt_file: "prompts/system_prompt.txt"  # 相对于 config_dir
        或
        system_prompt_file: "/absolute/path/to/prompt.txt"  # 绝对路径
        """
        # 检查是否配置了 system_prompt_file
        prompt_file = getattr(self.config, 'system_prompt_file', None)

        if not prompt_file:
            raise ValueError(
                "system_prompt_file not configured in config.yaml\n"
                "Please add: system_prompt_file: 'prompts/system_prompt.txt'"
            )

        # 解析文件路径（支持相对路径和绝对路径）
        prompt_path = Path(prompt_file)
        if not prompt_path.is_absolute():
            prompt_path = self.config_dir / prompt_file

        # 读取文件内容
        if not prompt_path.exists():
            raise FileNotFoundError(
                f"System prompt file not found: {prompt_path}\n"
                f"Please create the file or update system_prompt_file in config.yaml"
            )

        try:
            with open(prompt_path, 'r', encoding='utf-8') as f:
                system_prompt = f.read()

            # 设置到配置对象
            self.config.system_prompt = system_prompt
            self.logger.info(f"Loaded system prompt from: {prompt_path}")
        except Exception as e:
            raise RuntimeError(f"Failed to load system prompt from {prompt_path}: {e}")

    def setup(self) -> None:
        """初始化所有组件

        具体实现包括：
        1. 加载 system prompt（如果配置了 system_prompt_file）
        2. 创建 LLM
        3. 创建 Session（如果尚未创建）
        4. 创建工具
        5. 创建 Agent

        子类可以覆盖此方法添加额外逻辑。
        """
        self.logger.info("Setting up playground...")

        # 0. 加载 system prompt 文件（如果配置了）
        self._load_system_prompt_from_file()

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

        asyncio.run(init_mcp_servers())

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
        exp = BaseExp(self.agent, self.config)
        # 传递 run_dir 给 Exp
        if self.run_dir:
            exp.set_run_dir(self.run_dir)
        return exp

    def run(self, task_description: str, output_file: str | None = None) -> dict:
        """运行工作流

        Args:
            task_description: 任务描述
            output_file: 结果保存文件（可选，如果设置了 run_dir 则自动保存到 trajectories/）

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
                # 如果指定了 output_file，则使用指定路径
                exp.save_results(output_file)
            elif self.run_dir:
                # 如果设置了 run_dir，则自动保存到 trajectories/
                if hasattr(self, 'task_id') and self.task_id:
                    # 批量任务模式：保存到 trajectories/{task_id}/trajectory.json
                    trajectory_dir = self.run_dir / "trajectories" / self.task_id
                    trajectory_dir.mkdir(parents=True, exist_ok=True)
                    trajectory_file = trajectory_dir / "trajectory.json"
                else:
                    # 单任务模式：保存到 trajectories/trajectory.json
                    trajectory_file = self.run_dir / "trajectories" / "trajectory.json"
                exp.save_results(str(trajectory_file))

            return result

        finally:
            self.cleanup()

    def cleanup(self) -> None:
        """清理资源

        对于 DockerSession，如果 auto_remove=False，则保留容器不关闭 session，
        以便在后续运行中复用同一个容器。
        """
        # 清理 MCP 连接
        if self.mcp_manager:
            try:
                import asyncio
                asyncio.run(self.mcp_manager.cleanup())
                self.logger.debug("MCP connections cleaned up")
            except Exception as e:
                self.logger.warning(f"Error cleaning up MCP: {e}")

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

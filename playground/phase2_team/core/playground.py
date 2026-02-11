"""Phase2 Team Playground (parallel research + lead).

Workflow: (sequence, cell, delivery, verification in parallel) -> lead.
Each agent gets a filtered ToolRegistry by MCP server.
"""

import logging
import sys
from pathlib import Path
from typing import TYPE_CHECKING

# Ensure project root on sys.path
project_root = Path(__file__).parent.parent.parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from evomaster.core import BasePlayground, register_playground
from evomaster.agent.tools.base import ToolRegistry
from evomaster.agent.tools.builtin import BashTool, EditorTool, ThinkTool, FinishTool
from evomaster.utils import LLMConfig, create_llm
from evomaster.agent import Agent, AgentConfig
from evomaster.agent.context import ContextConfig

from .exp import Phase2Exp

if TYPE_CHECKING:
    from evomaster.agent import Agent as AgentType


@register_playground("phase2_team")
class Phase2Playground(BasePlayground):
    """Parallel multi-agent playground for Phase2."""

    def __init__(self, config_dir: Path | None = None, config_path: Path | None = None):
        if config_path is None and config_dir is None:
            config_dir = Path(__file__).parent.parent.parent.parent / "configs" / "agent" / "phase2_team"
        super().__init__(config_dir=config_dir, config_path=config_path)
        self.logger = logging.getLogger(self.__class__.__name__)
        self.sequence_agent = None
        self.cell_agent = None
        self.delivery_agent = None
        self.verification_agent = None
        self.lead_agent = None
        self.mcp_manager = None

    def _build_tools_for_agent(self, mcp_servers: list[str]) -> ToolRegistry:
        registry = ToolRegistry()
        # Built-in tools for all agents
        registry.register_many([BashTool(), EditorTool(), ThinkTool(), FinishTool()])
        # MCP tools filtered by server
        for server in mcp_servers:
            for tool in self.tools.get_tools_by_server(server):
                registry.register(tool)
        return registry

    def _create_agent_with_tools(
        self,
        name: str,
        agent_config: dict,
        tools: ToolRegistry,
        llm_config_dict: dict,
    ) -> Agent:
        max_turns = agent_config.get("max_turns", 20)
        parallel_mcp_tools = agent_config.get("parallel_mcp_tools", False)
        max_parallel_mcp_tools = agent_config.get("max_parallel_mcp_tools", 4)
        context_config_dict = agent_config.get("context", {})
        context_config = ContextConfig(**context_config_dict)
        agent_cfg = AgentConfig(
            max_turns=max_turns,
            context_config=context_config,
            parallel_mcp_tools=parallel_mcp_tools,
            max_parallel_mcp_tools=max_parallel_mcp_tools,
        )

        output_config = self._get_output_config()
        llm = create_llm(LLMConfig(**llm_config_dict), output_config=output_config)

        system_prompt_file = agent_config.get("system_prompt_file")
        user_prompt_file = agent_config.get("user_prompt_file")

        playground_base = Path(str(self.config_dir).replace("configs/agent", "playground"))
        if system_prompt_file:
            prompt_path = Path(system_prompt_file)
            if not prompt_path.is_absolute():
                system_prompt_file = str((playground_base / prompt_path).resolve())
        if user_prompt_file:
            prompt_path = Path(user_prompt_file)
            if not prompt_path.is_absolute():
                user_prompt_file = str((playground_base / prompt_path).resolve())

        prompt_format_kwargs = agent_config.get("prompt_format_kwargs", {})

        agent = Agent(
            llm=llm,
            session=self.session,
            tools=tools,
            system_prompt_file=system_prompt_file,
            user_prompt_file=user_prompt_file,
            prompt_format_kwargs=prompt_format_kwargs,
            config=agent_cfg,
            output_config=output_config,
            config_dir=self.config_dir,
            enable_tools=agent_config.get("enable_tools", True),
        )
        return agent

    def setup(self) -> None:
        self.logger.info("Setting up phase2_team playground...")

        llm_config_dict = self._setup_llm_config()
        self._llm_config_dict = llm_config_dict

        self._setup_session()
        self._setup_tools()

        agents_config = getattr(self.config, "agents", {})
        if not agents_config:
            raise ValueError("No agents configuration found. Please add 'agents' section to config.yaml")

        if "sequence" in agents_config:
            seq_cfg = agents_config["sequence"]
            seq_tools = self._build_tools_for_agent(["biomni"])
            self.sequence_agent = self._create_agent_with_tools(
                name="sequence",
                agent_config=seq_cfg,
                tools=seq_tools,
                llm_config_dict=llm_config_dict,
            )
            self.logger.info("Sequence Agent created")

        if "cell" in agents_config:
            cell_cfg = agents_config["cell"]
            cell_tools = self._build_tools_for_agent([])
            self.cell_agent = self._create_agent_with_tools(
                name="cell",
                agent_config=cell_cfg,
                tools=cell_tools,
                llm_config_dict=llm_config_dict,
            )
            self.logger.info("Cell Preparation Agent created")

        if "delivery" in agents_config:
            delivery_cfg = agents_config["delivery"]
            delivery_tools = self._build_tools_for_agent([])
            self.delivery_agent = self._create_agent_with_tools(
                name="delivery",
                agent_config=delivery_cfg,
                tools=delivery_tools,
                llm_config_dict=llm_config_dict,
            )
            self.logger.info("Delivery Agent created")

        if "verification" in agents_config:
            verification_cfg = agents_config["verification"]
            verification_tools = self._build_tools_for_agent(["biomni"])
            self.verification_agent = self._create_agent_with_tools(
                name="verification",
                agent_config=verification_cfg,
                tools=verification_tools,
                llm_config_dict=llm_config_dict,
            )
            self.logger.info("Verification Agent created")

        if "lead" in agents_config:
            lead_cfg = agents_config["lead"]
            lead_tools = self._build_tools_for_agent([
                "cas_offinder",
                "base_editor_design_tool",
                "pegfinder",
                "jina",
            ])
            self.lead_agent = self._create_agent_with_tools(
                name="lead",
                agent_config=lead_cfg,
                tools=lead_tools,
                llm_config_dict=llm_config_dict,
            )
            self.logger.info("Lead Agent created")

        self.logger.info("phase2_team playground setup complete")

    def _create_exp(self):
        exp = Phase2Exp(
            sequence_agent=self.sequence_agent,
            cell_agent=self.cell_agent,
            delivery_agent=self.delivery_agent,
            verification_agent=self.verification_agent,
            lead_agent=self.lead_agent,
            config=self.config,
        )
        if self.run_dir:
            exp.set_run_dir(self.run_dir)
        return exp

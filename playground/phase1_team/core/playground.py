"""Phase1 Team Playground (planner + parallel research).

Workflow: planner -> (web, paper, biomni in parallel) -> lead.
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
from evomaster.agent.tools.base import ToolRegistry, create_default_registry
from evomaster.utils import LLMConfig, create_llm
from evomaster.agent import Agent, AgentConfig
from evomaster.agent.context import ContextConfig

from .exp import Phase1Exp

if TYPE_CHECKING:
    from evomaster.agent import Agent as AgentType


@register_playground("phase1_team")
class Phase1Playground(BasePlayground):
    """Serial multi-agent playground for phase1."""

    def __init__(self, config_dir: Path | None = None, config_path: Path | None = None):
        if config_path is None and config_dir is None:
            config_dir = Path(__file__).parent.parent.parent.parent / "configs" / "phase1_team"
        super().__init__(config_dir=config_dir, config_path=config_path)
        self.logger = logging.getLogger(self.__class__.__name__)
        self.planner_agent = None
        self.web_agent = None
        self.paper_agent = None
        self.biomni_agent = None
        self.lead_agent = None
        self.mcp_manager = None
        self.skill_registry = None

    def _build_tools_for_agent(self, mcp_servers: list[str], skill_registry=None) -> ToolRegistry:
        registry = create_default_registry(skill_registry)
        # MCP tools filtered by server
        for server in mcp_servers:
            for tool in self.tools.get_tools_by_server(server):
                registry.register(tool)
        return registry

    def _get_all_skill_names(self) -> set[str]:
        """获取全量可用 skill 名称集合。"""
        if self.skill_registry is None:
            return set()
        return {skill.meta_info.name for skill in self.skill_registry.get_all_skills()}

    def _build_agent_skill_registry(self, agent_name: str, agent_cfg: dict):
        """为指定 agent 构建过滤后的 skill registry。"""
        if self.skill_registry is None:
            return None

        if not agent_cfg.get("enable_skills", False):
            return None

        all_skill_names = self._get_all_skill_names()
        include_raw = agent_cfg.get("skills_include")
        exclude_raw = agent_cfg.get("skills_exclude")

        # None 表示不过滤；空列表 [] 表示显式不包含任何 skill
        include = None if include_raw is None else set(include_raw)
        exclude = set(exclude_raw) if exclude_raw else set()

        invalid_names = set()
        if include:
            invalid_names |= include - all_skill_names
        if exclude:
            invalid_names |= exclude - all_skill_names

        if invalid_names:
            available = ", ".join(sorted(all_skill_names))
            invalid = ", ".join(sorted(invalid_names))
            raise ValueError(
                f"Invalid skill name(s) for agent '{agent_name}': [{invalid}]. "
                f"Available skills: [{available}]"
            )

        return self.skill_registry.create_filtered(include=include, exclude=exclude)

    def _create_agent_with_tools(
        self,
        name: str,
        agent_config: dict,
        tools: ToolRegistry,
        llm_config_dict: dict,
        skill_registry=None,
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

        config_str = str(self.config_dir)
        if "/configs/" in config_str:
            playground_base = Path(config_str.replace("/configs/", "/playground/"))
        else:
            playground_base = Path(config_str).parent / "playground"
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
            skill_registry=skill_registry,
        )
        return agent

    def setup(self) -> None:
        self.logger.info("Setting up phase1_team playground...")

        llm_config_dict = self._setup_llm_config()
        self._llm_config_dict = llm_config_dict

        self._setup_session()
        self._setup_tools()

        config_dict = self.config.model_dump()
        skills_config = config_dict.get("skills", {})
        if skills_config.get("enabled", False):
            from evomaster.skills import SkillRegistry

            skills_root = Path(skills_config.get("skills_root", "evomaster/skills"))
            self.skill_registry = SkillRegistry(skills_root)
            self.logger.info(f"Loaded {len(self.skill_registry.get_all_skills())} skills")
        else:
            self.skill_registry = None

        agents_config = getattr(self.config, "agents", {})
        if not agents_config:
            raise ValueError("No agents configuration found. Please add 'agents' section to config.yaml")

        if "planner" in agents_config:
            planner_cfg = agents_config["planner"]
            planner_skill_registry = self._build_agent_skill_registry("planner", planner_cfg)
            planner_tools = self._build_tools_for_agent(["jina"], skill_registry=planner_skill_registry)
            self.planner_agent = self._create_agent_with_tools(
                name="planner",
                agent_config=planner_cfg,
                tools=planner_tools,
                llm_config_dict=llm_config_dict,
                skill_registry=planner_skill_registry,
            )
            self.logger.info("Planner Agent created")

        if "web" in agents_config:
            web_cfg = agents_config["web"]
            web_skill_registry = self._build_agent_skill_registry("web", web_cfg)
            web_tools = self._build_tools_for_agent(["jina"], skill_registry=web_skill_registry)
            self.web_agent = self._create_agent_with_tools(
                name="web",
                agent_config=web_cfg,
                tools=web_tools,
                llm_config_dict=llm_config_dict,
                skill_registry=web_skill_registry,
            )
            self.logger.info("Web Agent created")

        if "paper" in agents_config:
            paper_cfg = agents_config["paper"]
            paper_skill_registry = self._build_agent_skill_registry("paper", paper_cfg)
            paper_tools = self._build_tools_for_agent(["jina"], skill_registry=paper_skill_registry)
            self.paper_agent = self._create_agent_with_tools(
                name="paper",
                agent_config=paper_cfg,
                tools=paper_tools,
                llm_config_dict=llm_config_dict,
                skill_registry=paper_skill_registry,
            )
            self.logger.info("Paper Agent created")

        if "biomni" in agents_config:
            biomni_cfg = agents_config["biomni"]
            biomni_skill_registry = self._build_agent_skill_registry("biomni", biomni_cfg)
            biomni_tools = self._build_tools_for_agent(["biomni"], skill_registry=biomni_skill_registry)
            self.biomni_agent = self._create_agent_with_tools(
                name="biomni",
                agent_config=biomni_cfg,
                tools=biomni_tools,
                llm_config_dict=llm_config_dict,
                skill_registry=biomni_skill_registry,
            )
            self.logger.info("BioMNI Agent created")

        if "lead" in agents_config:
            lead_cfg = agents_config["lead"]
            lead_skill_registry = self._build_agent_skill_registry("lead", lead_cfg)
            lead_tools = self._build_tools_for_agent([], skill_registry=lead_skill_registry)
            self.lead_agent = self._create_agent_with_tools(
                name="lead",
                agent_config=lead_cfg,
                tools=lead_tools,
                llm_config_dict=llm_config_dict,
                skill_registry=lead_skill_registry,
            )
            self.logger.info("Lead Agent created")

        self.logger.info("Phase1_team playground setup complete")

    def _create_exp(self):
        exp = Phase1Exp(
            planner_agent=self.planner_agent,
            web_agent=self.web_agent,
            paper_agent=self.paper_agent,
            biomni_agent=self.biomni_agent,
            lead_agent=self.lead_agent,
            config=self.config,
        )
        if self.run_dir:
            exp.set_run_dir(self.run_dir)
        return exp

"""Phase1 Team Playground (planner + parallel research).

Workflow: planner -> (web, paper, biomni in parallel) -> lead.
"""

import logging
import sys
from pathlib import Path

# Ensure project root on sys.path
project_root = Path(__file__).parent.parent.parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from evomaster.core import BasePlayground, register_playground

from .exp import Phase1Exp


@register_playground("phase1_team")
class Phase1Playground(BasePlayground):
    """Serial multi-agent playground for phase1."""

    def __init__(self, config_dir: Path | None = None, config_path: Path | None = None):
        if config_path is None and config_dir is None:
            config_dir = Path(__file__).parent.parent.parent.parent / "configs" / "phase1_team"
        super().__init__(config_dir=config_dir, config_path=config_path)
        self.logger = logging.getLogger(self.__class__.__name__)
        self.agents.declare("planner_agent", "web_agent", "paper_agent", "biomni_agent", "lead_agent")
        self.mcp_manager = None

    def setup(self) -> None:
        self.logger.info("Setting up phase1_team playground...")
        self._setup_session()
        self._setup_agents()
        self.logger.info("Phase1_team playground setup complete")

    def _create_exp(self):
        exp = Phase1Exp(
            planner_agent=self.agents.planner_agent,
            web_agent=self.agents.web_agent,
            paper_agent=self.agents.paper_agent,
            biomni_agent=self.agents.biomni_agent,
            lead_agent=self.agents.lead_agent,
            config=self.config,
        )
        if self.run_dir:
            exp.set_run_dir(self.run_dir)
        return exp

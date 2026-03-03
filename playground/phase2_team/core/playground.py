"""Phase2 Team Playground (strategy designer + reviewer).

Workflow: strategy_designer -> reviewer.
"""

import logging
import sys
from pathlib import Path

# Ensure project root on sys.path
project_root = Path(__file__).parent.parent.parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from evomaster.core import BasePlayground, register_playground

from .exp import Phase2Exp


@register_playground("phase2_team")
class Phase2Playground(BasePlayground):
    """Serial multi-agent playground for phase2 (strategy design + review)."""

    def __init__(self, config_dir: Path | None = None, config_path: Path | None = None):
        if config_path is None and config_dir is None:
            config_dir = Path(__file__).parent.parent.parent.parent / "configs" / "phase2_team"
        super().__init__(config_dir=config_dir, config_path=config_path)
        self.logger = logging.getLogger(self.__class__.__name__)
        self.agents.declare("strategy_agent", "reviewer_agent")
        self.mcp_manager = None

    def setup(self) -> None:
        self.logger.info("Setting up phase2_team playground...")
        self._setup_session()
        self._setup_agents()
        self.logger.info("Phase2_team playground setup complete")

    def _create_exp(self):
        exp = Phase2Exp(
            strategy_agent=self.agents.strategy_agent,
            review_agent=self.agents.reviewer_agent,
            config=self.config,
        )
        if self.run_dir:
            exp.set_run_dir(self.run_dir)
        return exp

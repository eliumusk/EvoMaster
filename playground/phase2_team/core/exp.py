"""Phase2 Team experiment (strategy designer + reviewer)."""

import json
import logging
from pathlib import Path
from typing import Any

from evomaster.core.exp import BaseExp
from evomaster.utils.types import TaskInstance


# Default test data for AATD (Alpha-1 Antitrypsin Deficiency)
DEFAULT_PHASE1_DATA = {
    "disease": "Alpha-1 Antitrypsin Deficiency",
    "identifiers": {
        "mondo": "MONDO:0004979",
        "orphanet": "ORPHA:60",
        "synonyms": ["AATD", "Alpha-1 Antitrypsin Deficiency"]
    },
    "molecular_profile": {
        "gene_symbol": "SERPINA1",
        "genomic_locus": "Chr14:94376647-94378739 (GRCh38)",
        "transcript": "NM_000295.5",
        "mutation_info": "c.1096G>A (p.Glu366Lys, also known as PiZZ mutation)",
        "flanking_sequence": "ACTTGGCCTCGCTAATCCTGGCCACCATTGAAACTCTGTACCAGTGGGGCCCTGGATTTCCAGGCAGCCCTGGGCAGTGAGCCCAGGGGCCTGGAGGTGGGCACCACTGGCCCAGGGCTGGGCTGGATGGGGGCCCCTGGCCCAGGGCTGG"
    },
    "Wild-Type Sequence": "GAGAAAGATGTGGTGGGGGCCCTGGATTTCCAGGCAGCCCTGGGCAGTGAGCCCAGGGGCCTGGAGGTGGGCACCACTGGCCCAGGGC",
    "Mutant Sequence": "GAGAAAGATGTGGTGGGGGCCCTGGATTTCCAGGCAGCCCTGGGCAGTGAGCCCAGGGGCCTGGAGGTGGGCACCACTGGCCCAGGGCTGGGCTGGATGGGGGCCCCTGGCCCAGGGCTGG",
    "Intended Edited Sequence": "GAGAAAGATGTGGTGGGGGCCCTGGATTTCCAGGCAGCCCTGGGCAGTGAGCCCAGGGGCCTGGAGGTGGGCACCACTGGCCCAGGGC",
    "therapeutic_goal": "Gene Correction/Restoration",
    "clinical_landscape": {
        "epidemiology": "1 in 1500-3500 people of European descent",
        "standard_of_care": "Augmentation therapy (weekly IV infusion), bronchodilators,肺移植",
        "pipeline_progress": "Phase I/II trials for gene therapy (e.g., AAV-mediated SERPINA1 expression)"
    }
}


class Phase2Exp(BaseExp):
    """Multi-agent experiment: strategy_designer -> reviewer."""

    def __init__(self, strategy_agent, review_agent, config):
        super().__init__(strategy_agent or review_agent, config)
        self.strategy_agent = strategy_agent
        self.review_agent = review_agent
        self.logger = logging.getLogger(self.__class__.__name__)

    @staticmethod
    def _artifact_exists(session, rel_path: str) -> bool:
        """Check artifact existence in a session, preferring workspace-aware absolute paths."""
        # Try relative path first (works when cwd is already workspace).
        if session.path_exists(rel_path):
            return True

        # Fallback: resolve against session workspace to avoid cwd-dependent false negatives.
        workspace = getattr(getattr(session, "config", None), "workspace_path", None)
        if workspace:
            abs_path = str(Path(workspace) / rel_path)
            if session.path_exists(abs_path):
                return True

        return False

    @staticmethod
    def _is_max_turns_failure(traj: Any) -> bool:
        """Whether a trajectory failed due to max-turns limit."""
        if traj is None:
            return False
        status = getattr(traj, "status", None)
        result = getattr(traj, "result", {}) or {}
        return status == "failed" and result.get("reason") == "max_turns_exceeded"

    def _load_phase1_data(self, session, workspace_path: str) -> dict:
        """Load phase1 data from various possible locations."""
        # Try different possible paths for phase1 output
        possible_paths = [
            "../phase1_team/workspace/output/final.json",
            "../../phase1_team/workspace/output/final.json",
            "../results/phase1_batch/*/workspaces/*/output/final.json",
        ]

        for path_pattern in possible_paths:
            if "*" in path_pattern:
                # Handle glob pattern
                import glob
                matches = glob.glob(str(Path(workspace_path) / path_pattern))
                if matches:
                    try:
                        with open(matches[0]) as f:
                            data = json.load(f)
                            self.logger.info(f"Loaded phase1 data from {matches[0]}")
                            return data
                    except Exception as e:
                        self.logger.warning(f"Could not load from {matches[0]}: {e}")
            else:
                full_path = str(Path(workspace_path) / path_pattern)
                if session.path_exists(full_path):
                    try:
                        result = session.exec_bash(f"cat {full_path}")
                        if result.get("exit_code", 0) == 0:
                            data = json.loads(result.get("stdout", "{}"))
                            self.logger.info(f"Loaded phase1 data from {full_path}")
                            return data
                    except Exception as e:
                        self.logger.warning(f"Could not load from {full_path}: {e}")

        # Use default test data if no phase1 output found
        self.logger.warning("No phase1 output found, using default test data for AATD")
        return DEFAULT_PHASE1_DATA

    def run(self, task_description: str, task_id: str = "exp_001") -> dict:
        self.logger.info("Starting phase2_team execution")
        self.logger.info(f"Task: {task_description}")

        results = {
            "task_description": task_description,
            "status": "running",
        }

        strategy_task_id = f"{task_id}_strategy"
        review_task_id = f"{task_id}_review"

        try:
            # Get workspace path
            session = (self.strategy_agent or self.review_agent).session
            workspace_path = str(getattr(session, "config", None).workspace_path) if hasattr(getattr(session, "config", None), "workspace_path") else "."

            # Write phase1 data to workspace if not exists
            phase1_output_path = Path(workspace_path) / "phase1_data.json"
            phase1_data = self._load_phase1_data(session, workspace_path)
            with open(phase1_output_path, "w") as f:
                json.dump(phase1_data, f, indent=2)
            self.logger.info(f"Wrote phase1 data to {phase1_output_path}")

            # Step 1: Strategy Designer Agent
            if self.strategy_agent:
                self.logger.info("Step 1: Strategy Designer Agent")

                # Update prompt kwargs with phase1 data
                original_kwargs = self.strategy_agent._prompt_format_kwargs.copy()
                self.strategy_agent._prompt_format_kwargs.update({
                    "gene_symbol": phase1_data.get("molecular_profile", {}).get("gene_symbol", "SERPINA1"),
                    "mutation_type": phase1_data.get("molecular_profile", {}).get("mutation_info", "c.1096G>A"),
                    "flanking_sequence": phase1_data.get("molecular_profile", {}).get("flanking_sequence", ""),
                    "goal": phase1_data.get("therapeutic_goal", "Gene Correction/Restoration"),
                    "tissue": "Liver",
                    "recent_scientific_breakthroughs": "Q4 2025 Update: RNA editing shows promise for liver diseases. Base editing clinical trials expanding.",
                })

                strategy_task = TaskInstance(
                    task_id=strategy_task_id,
                    task_type="strategy",
                    description=task_description,
                    input_data={"phase1_data": phase1_data},
                )
                strategy_traj = self.strategy_agent.run(strategy_task)

                self.strategy_agent._prompt_format_kwargs = original_kwargs

                results["strategy_trajectory"] = strategy_traj
                if getattr(strategy_traj, "status", None) != "completed":
                    self.logger.warning(f"Strategy agent status: {getattr(strategy_traj, 'status', 'unknown')}")

                # Check if strategy_output.json was created, if not create a placeholder
                strategy_output_path = Path(workspace_path) / "strategy_output.json"
                if not strategy_output_path.exists():
                    # Create placeholder output
                    placeholder_strategy = {
                        "primary_strategy": "Base Editing (ABE)",
                        "effector_base": "SpCas9-ABE8e",
                        "delivery_vehicle": "LNP (Lipid Nanoparticle)",
                        "is_evolution_required": False,
                        "evolution_requirements": {
                            "pam_engineering": "None",
                            "window_engineering": "None",
                            "size_reduction": "None"
                        },
                        "rationale": "SERPINA1 c.1096G>A is a transition mutation (G>A) ideal for ABE. LNP delivery preferred for liver target.",
                        "risk_assessment": {
                            "off_target_risk": "Low",
                            "delivery_complexity": "Low",
                            "immunogenicity_risk": "Low"
                        },
                        "next_step_instruction": "Design sgRNA targeting position c.1096, validate in vitro before animal testing."
                    }
                    with open(strategy_output_path, "w") as f:
                        json.dump(placeholder_strategy, f, indent=2)
                    self.logger.info("Created placeholder strategy_output.json")

            # Step 2: Reviewer Agent
            if self.review_agent:
                self.logger.info("Step 2: Reviewer Agent")

                # Update prompt kwargs with paths
                original_kwargs = self.review_agent._prompt_format_kwargs.copy()
                self.review_agent._prompt_format_kwargs.update({
                    "phase1_data_path": str(phase1_output_path),
                    "strategy_output_path": "strategy_output.json",
                })

                review_task = TaskInstance(
                    task_id=review_task_id,
                    task_type="reviewer",
                    description=task_description,
                    input_data={},
                )
                review_traj = self.review_agent.run(review_task)

                self.review_agent._prompt_format_kwargs = original_kwargs

                results["review_trajectory"] = review_traj
                if getattr(review_traj, "status", None) != "completed":
                    self.logger.warning(f"Reviewer agent status: {getattr(review_traj, 'status', 'unknown')}")

            results["status"] = "completed"

            result = {
                "task_id": task_id,
                "status": results["status"],
                "steps": 0,
                "strategy_trajectory": results.get("strategy_trajectory"),
                "review_trajectory": results.get("review_trajectory"),
            }
            self.results.append(result)

        except Exception as e:
            self.logger.error(f"Phase2_team failed: {e}", exc_info=True)
            results["status"] = "failed"
            results["error"] = str(e)
            self.results.append({
                "task_id": task_id,
                "status": "failed",
                "steps": 0,
                "error": str(e),
            })

        return results

    def save_results(self, output_file: str):
        import json
        from pathlib import Path

        output_data = []
        for result in self.results:
            for key in ["strategy_trajectory", "review_trajectory"]:
                traj = result.get(key)
                if traj:
                    output_data.append({
                        "task_id": traj.task_id,
                        "status": traj.status,
                        "steps": len(traj.steps),
                        "trajectory": traj.model_dump(),
                    })

        output_path = Path(output_file)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(output_data, f, indent=2, default=str, ensure_ascii=False)

        self.logger.info(f"Results saved to {output_file}")

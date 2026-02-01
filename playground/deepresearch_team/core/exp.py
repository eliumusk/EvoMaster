"""DeepResearch Team experiment (serial workflow)."""

import logging
from typing import Any

from evomaster.core.exp import BaseExp
from evomaster.utils.types import TaskInstance


class DeepResearchExp(BaseExp):
    """Serial multi-agent experiment: web -> paper -> biomni -> lead."""

    def __init__(self, web_agent, paper_agent, biomni_agent, lead_agent, config):
        super().__init__(web_agent, config)
        self.web_agent = web_agent
        self.paper_agent = paper_agent
        self.biomni_agent = biomni_agent
        self.lead_agent = lead_agent
        self.logger = logging.getLogger(self.__class__.__name__)

    def run(self, task_description: str, task_id: str = "exp_001") -> dict:
        self.logger.info("Starting deepresearch_team execution")
        self.logger.info(f"Task: {task_description}")

        results = {
            "task_description": task_description,
            "status": "running",
        }

        web_task_id = f"{task_id}_web"
        paper_task_id = f"{task_id}_paper"
        biomni_task_id = f"{task_id}_biomni"
        lead_task_id = f"{task_id}_lead"

        try:
            if self.web_agent:
                self.logger.info("Step 1: Web Agent")
                web_task = TaskInstance(
                    task_id=web_task_id,
                    task_type="web",
                    description=task_description,
                    input_data={},
                )
                web_traj = self.web_agent.run(web_task)
                results["web_trajectory"] = web_traj

            if self.paper_agent:
                self.logger.info("Step 2: Paper Agent")
                paper_task = TaskInstance(
                    task_id=paper_task_id,
                    task_type="paper",
                    description=task_description,
                    input_data={},
                )
                paper_traj = self.paper_agent.run(paper_task)
                results["paper_trajectory"] = paper_traj

            if self.biomni_agent:
                self.logger.info("Step 3: BioMNI Agent")
                biomni_task = TaskInstance(
                    task_id=biomni_task_id,
                    task_type="biomni",
                    description=task_description,
                    input_data={},
                )
                biomni_traj = self.biomni_agent.run(biomni_task)
                results["biomni_trajectory"] = biomni_traj

            if self.lead_agent:
                self.logger.info("Step 4: Lead Agent")

                original_kwargs = self.lead_agent._prompt_format_kwargs.copy()
                self.lead_agent._prompt_format_kwargs.update({
                    "web_task_id": web_task_id,
                    "paper_task_id": paper_task_id,
                    "biomni_task_id": biomni_task_id,
                })

                lead_task = TaskInstance(
                    task_id=lead_task_id,
                    task_type="lead",
                    description=task_description,
                    input_data={},
                )
                lead_traj = self.lead_agent.run(lead_task)

                self.lead_agent._prompt_format_kwargs = original_kwargs

                results["lead_trajectory"] = lead_traj

            results["status"] = "completed"

            result = {
                "task_id": task_id,
                "status": results["status"],
                "steps": 0,
                "web_trajectory": results.get("web_trajectory"),
                "paper_trajectory": results.get("paper_trajectory"),
                "biomni_trajectory": results.get("biomni_trajectory"),
                "lead_trajectory": results.get("lead_trajectory"),
            }
            self.results.append(result)

        except Exception as e:
            self.logger.error(f"Deepresearch_team failed: {e}", exc_info=True)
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
            for key in ["web_trajectory", "paper_trajectory", "biomni_trajectory", "lead_trajectory"]:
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

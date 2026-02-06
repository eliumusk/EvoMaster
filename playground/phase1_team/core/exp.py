"""Phase1 Team experiment (planner + parallel research + lead)."""

import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

from evomaster.core.exp import BaseExp
from evomaster.utils.types import TaskInstance


class Phase1Exp(BaseExp):
    """Multi-agent experiment: planner -> (web, paper, biomni in parallel) -> lead."""

    def __init__(self, planner_agent, web_agent, paper_agent, biomni_agent, lead_agent, config):
        super().__init__(planner_agent or web_agent, config)
        self.planner_agent = planner_agent
        self.web_agent = web_agent
        self.paper_agent = paper_agent
        self.biomni_agent = biomni_agent
        self.lead_agent = lead_agent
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

    def run(self, task_description: str, task_id: str = "exp_001") -> dict:
        self.logger.info("Starting phase1_team execution")
        self.logger.info(f"Task: {task_description}")

        results = {
            "task_description": task_description,
            "status": "running",
        }

        planner_task_id = f"{task_id}_planner"
        web_task_id = f"{task_id}_web"
        paper_task_id = f"{task_id}_paper"
        biomni_task_id = f"{task_id}_biomni"
        lead_task_id = f"{task_id}_lead"

        try:
            if self.planner_agent:
                self.logger.info("Step 1: Planner Agent")
                planner_task = TaskInstance(
                    task_id=planner_task_id,
                    task_type="planner",
                    description=task_description,
                    input_data={},
                )
                planner_traj = self.planner_agent.run(planner_task)
                results["planner_trajectory"] = planner_traj
                if getattr(planner_traj, "status", None) != "completed":
                    raise RuntimeError(f"Planner agent status is {getattr(planner_traj, 'status', 'unknown')}")
                if not self._artifact_exists(self.planner_agent.session, "plan.jsonl"):
                    raise FileNotFoundError("Required artifact missing: plan.jsonl")

            parallel_futures = {}
            failed_roles: list[str] = []
            with ThreadPoolExecutor(max_workers=3) as executor:
                if self.web_agent:
                    self.logger.info("Step 2a: Web Agent (parallel)")
                    web_task = TaskInstance(
                        task_id=web_task_id,
                        task_type="web",
                        description=task_description,
                        input_data={},
                    )
                    parallel_futures[executor.submit(self.web_agent.run, web_task)] = "web"

                if self.paper_agent:
                    self.logger.info("Step 2b: Paper Agent (parallel)")
                    paper_task = TaskInstance(
                        task_id=paper_task_id,
                        task_type="paper",
                        description=task_description,
                        input_data={},
                    )
                    parallel_futures[executor.submit(self.paper_agent.run, paper_task)] = "paper"

                if self.biomni_agent:
                    self.logger.info("Step 2c: BioMNI Agent (parallel)")
                    biomni_task = TaskInstance(
                        task_id=biomni_task_id,
                        task_type="biomni",
                        description=task_description,
                        input_data={},
                    )
                    parallel_futures[executor.submit(self.biomni_agent.run, biomni_task)] = "biomni"

                for future in as_completed(parallel_futures):
                    role = parallel_futures[future]
                    try:
                        traj = future.result()
                        results[f"{role}_trajectory"] = traj
                        if getattr(traj, "status", None) != "completed":
                            failed_roles.append(role)
                            results[f"{role}_error"] = f"status={getattr(traj, 'status', 'unknown')}"
                    except Exception as e:
                        self.logger.error(f"{role.capitalize()} Agent failed: {e}", exc_info=True)
                        results[f"{role}_error"] = str(e)
                        failed_roles.append(role)

            if failed_roles:
                raise RuntimeError(f"Sub-agents failed or incomplete: {', '.join(sorted(set(failed_roles)))}")

            session = (self.lead_agent or self.planner_agent or self.web_agent or self.paper_agent or self.biomni_agent).session
            required_artifacts = ["plan.jsonl", "web.jsonl", "paper.jsonl", "biomni.jsonl"]
            missing_artifacts = [p for p in required_artifacts if not self._artifact_exists(session, p)]
            if missing_artifacts:
                raise FileNotFoundError(f"Required artifacts missing before lead: {', '.join(missing_artifacts)}")

            if self.lead_agent:
                self.logger.info("Step 3: Lead Agent")

                original_kwargs = self.lead_agent._prompt_format_kwargs.copy()
                self.lead_agent._prompt_format_kwargs.update({
                    "planner_task_id": planner_task_id,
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
                if getattr(lead_traj, "status", None) != "completed":
                    raise RuntimeError(f"Lead agent status is {getattr(lead_traj, 'status', 'unknown')}")
                if not self._artifact_exists(self.lead_agent.session, "output/final.json"):
                    raise FileNotFoundError("Required artifact missing: output/final.json")

            results["status"] = "completed"

            result = {
                "task_id": task_id,
                "status": results["status"],
                "steps": 0,
                "planner_trajectory": results.get("planner_trajectory"),
                "web_trajectory": results.get("web_trajectory"),
                "paper_trajectory": results.get("paper_trajectory"),
                "biomni_trajectory": results.get("biomni_trajectory"),
                "lead_trajectory": results.get("lead_trajectory"),
            }
            self.results.append(result)

        except Exception as e:
            self.logger.error(f"Phase1_team failed: {e}", exc_info=True)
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
            for key in ["planner_trajectory", "web_trajectory", "paper_trajectory", "biomni_trajectory", "lead_trajectory"]:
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

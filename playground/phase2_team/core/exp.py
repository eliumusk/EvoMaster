"""Phase2 Team experiment (parallel workflow)."""

import logging
from concurrent.futures import ThreadPoolExecutor, as_completed

from evomaster.core.exp import BaseExp
from evomaster.utils.types import TaskInstance


class Phase2Exp(BaseExp):
    """Parallel multi-agent experiment: sequence/cell/delivery/verification -> lead."""

    def __init__(self, sequence_agent, cell_agent, delivery_agent, verification_agent, lead_agent, config):
        super().__init__(sequence_agent or lead_agent, config)
        self.sequence_agent = sequence_agent
        self.cell_agent = cell_agent
        self.delivery_agent = delivery_agent
        self.verification_agent = verification_agent
        self.lead_agent = lead_agent
        self.logger = logging.getLogger(self.__class__.__name__)

    def run(self, task_description: str, task_id: str = "exp_001") -> dict:
        self.logger.info("Starting phase2_team execution")
        self.logger.info(f"Task: {task_description}")

        results = {
            "task_description": task_description,
            "status": "running",
        }

        sequence_task_id = f"{task_id}_sequence"
        cell_task_id = f"{task_id}_cell"
        delivery_task_id = f"{task_id}_delivery"
        verification_task_id = f"{task_id}_verification"
        lead_task_id = f"{task_id}_lead"

        try:
            parallel_futures = {}
            with ThreadPoolExecutor(max_workers=4) as executor:
                if self.sequence_agent:
                    self.logger.info("Step 1a: Sequence Agent (parallel)")
                    sequence_task = TaskInstance(
                        task_id=sequence_task_id,
                        task_type="sequence",
                        description=task_description,
                        input_data={},
                    )
                    parallel_futures[executor.submit(self.sequence_agent.run, sequence_task)] = "sequence"

                if self.cell_agent:
                    self.logger.info("Step 1b: Cell Agent (parallel)")
                    cell_task = TaskInstance(
                        task_id=cell_task_id,
                        task_type="cell",
                        description=task_description,
                        input_data={},
                    )
                    parallel_futures[executor.submit(self.cell_agent.run, cell_task)] = "cell"

                if self.delivery_agent:
                    self.logger.info("Step 1c: Delivery Agent (parallel)")
                    delivery_task = TaskInstance(
                        task_id=delivery_task_id,
                        task_type="delivery",
                        description=task_description,
                        input_data={},
                    )
                    parallel_futures[executor.submit(self.delivery_agent.run, delivery_task)] = "delivery"

                if self.verification_agent:
                    self.logger.info("Step 1d: Verification Agent (parallel)")
                    verification_task = TaskInstance(
                        task_id=verification_task_id,
                        task_type="verification",
                        description=task_description,
                        input_data={},
                    )
                    parallel_futures[executor.submit(self.verification_agent.run, verification_task)] = "verification"

                for future in as_completed(parallel_futures):
                    role = parallel_futures[future]
                    try:
                        traj = future.result()
                        results[f"{role}_trajectory"] = traj
                    except Exception as e:
                        self.logger.error(f"{role.capitalize()} Agent failed: {e}", exc_info=True)
                        results[f"{role}_error"] = str(e)

            if self.lead_agent:
                self.logger.info("Step 2: Lead Agent")

                original_kwargs = self.lead_agent._prompt_format_kwargs.copy()
                self.lead_agent._prompt_format_kwargs.update({
                    "sequence_task_id": sequence_task_id,
                    "cell_task_id": cell_task_id,
                    "delivery_task_id": delivery_task_id,
                    "verification_task_id": verification_task_id,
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
                "sequence_trajectory": results.get("sequence_trajectory"),
                "cell_trajectory": results.get("cell_trajectory"),
                "delivery_trajectory": results.get("delivery_trajectory"),
                "verification_trajectory": results.get("verification_trajectory"),
                "lead_trajectory": results.get("lead_trajectory"),
            }
            self.results.append(result)

        except Exception as e:
            self.logger.error(f"phase2_team failed: {e}", exc_info=True)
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
            for key in [
                "sequence_trajectory",
                "cell_trajectory",
                "delivery_trajectory",
                "verification_trajectory",
                "lead_trajectory",
            ]:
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

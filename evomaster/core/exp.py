"""EvoMaster Core - 基础类和通用流程

提供 Exp 和 Playground 的基础实现，供具体的 playground 继承使用。
"""

import json
import logging
from pathlib import Path
from evomaster.utils.types import TaskInstance


class BaseExp:
    """实验基类

    定义单次实验的通用执行逻辑。
    具体 playground 可以继承并覆盖相关方法。
    """

    def __init__(self, agent, config):
        """初始化实验

        Args:
            agent: Agent 实例
            config: EvoMasterConfig 实例
        """
        self.agent = agent
        self.config = config
        self.results = []
        self.logger = logging.getLogger(self.__class__.__name__)
        self.run_dir = None

    def set_run_dir(self, run_dir: str | Path) -> None:
        """设置 run 目录

        Args:
            run_dir: Run 目录路径
        """
        self.run_dir = Path(run_dir)

    def run(self, task_description: str, task_id: str = "exp_001") -> dict:
        """运行一次实验

        Args:
            task_description: 任务描述
            task_id: 任务 ID

        Returns:
            运行结果字典
        """
        # 创建任务实例
        task = TaskInstance(
            task_id=task_id,
            task_type="discovery",
            description=task_description,
        )

        # 运行 Agent
        self.logger.debug(f"Running task: {task_id}")
        trajectory = self.agent.run(task)

        # 保存结果
        result = {
            "task_id": task_id,
            "status": trajectory.status,
            "steps": len(trajectory.steps),
            "trajectory": trajectory,
        }
        self.results.append(result)

        return {
            "trajectory": trajectory,
            "status": trajectory.status,
            "steps": len(trajectory.steps),
        }

    def save_results(self, output_file: str):
        """保存实验结果

        Args:
            output_file: 输出文件路径
        """
        output_data = []
        for result in self.results:
            output_data.append({
                "task_id": result["task_id"],
                "status": result["status"],
                "steps": result["steps"],
                "trajectory": result["trajectory"].model_dump(),
            })

        with open(output_file, "w") as f:
            json.dump(output_data, f, indent=2, default=str, ensure_ascii=False)

        self.logger.info(f"Results saved to {output_file}")

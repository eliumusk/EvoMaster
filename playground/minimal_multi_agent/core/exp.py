"""多智能体实验实现

定义多智能体协作的实验执行逻辑。
"""

import logging
from typing import Any
from evomaster.core.exp import BaseExp
from evomaster.utils.types import TaskInstance


class MultiAgentExp(BaseExp):
    """多智能体实验类

    实现Planning Agent和Coding Agent的协作工作流：
    1. Planning Agent分析任务并制定计划
    2. Coding Agent根据计划执行代码任务
    """

    def __init__(self, planning_agent, coding_agent, config):
        """初始化多智能体实验

        Args:
            planning_agent: Planning Agent 实例
            coding_agent: Coding Agent 实例
            config: EvoMasterConfig 实例
        """
        # 为了兼容基类，传入第一个agent（planning_agent）
        # 但实际使用时会使用多个agent
        super().__init__(planning_agent, config)
        self.planning_agent = planning_agent
        self.coding_agent = coding_agent
        self.logger = logging.getLogger(self.__class__.__name__)

    def run(self, task_description: str, task_id: str = "exp_001") -> dict:
        """运行多智能体实验

        工作流：
        1. Planning Agent分析任务并制定计划
        2. Coding Agent根据计划执行代码任务

        Args:
            task_description: 任务描述
            task_id: 任务 ID

        Returns:
            执行结果字典
        """
        self.logger.info("Starting multi-agent task execution")
        self.logger.info(f"Task: {task_description}")

        results = {
            'task_description': task_description,
            'planning_result': None,
            'coding_result': None,
            'status': 'running',
        }

        try:
            # Step 1: Planning Agent制定计划
            if self.planning_agent:
                self.logger.info("=" * 60)
                self.logger.info("Step 1: Planning Agent analyzing task...")
                self.logger.info("=" * 60)

                planning_task = TaskInstance(
                    task_id=f"{task_id}_planning",
                    task_type="planning",
                    description=task_description,
                    input_data={},
                )

                planning_trajectory = self.planning_agent.run(planning_task)
                results['planning_trajectory'] = planning_trajectory
                
                # 提取Planning Agent的回答
                planning_result = self._extract_agent_response(planning_trajectory)
                results['planning_result'] = planning_result
                
                self.logger.info("Planning completed")
                self.logger.info(f"Planning result: {planning_result[:200]}...")

            # Step 2: Coding Agent执行任务
            if self.coding_agent:
                self.logger.info("=" * 60)
                self.logger.info("Step 2: Coding Agent executing task...")
                self.logger.info("=" * 60)

                # 准备Coding Agent的用户提示词格式化参数
                # 使用prompt_format_kwargs来传递planning_result
                original_format_kwargs = self.coding_agent._prompt_format_kwargs.copy()
                self.coding_agent._prompt_format_kwargs.update({
                    'planning_result': results.get('planning_result', '')
                })

                # 创建任务实例
                coding_task = TaskInstance(
                    task_id=f"{task_id}_coding",
                    task_type="coding",
                    description=task_description,
                    input_data={},
                )

                coding_trajectory = self.coding_agent.run(coding_task)
                
                # 恢复原始格式化参数
                self.coding_agent._prompt_format_kwargs = original_format_kwargs

                # 提取Coding Agent的结果
                coding_result = self._extract_agent_response(coding_trajectory)
                results['coding_result'] = coding_result
                results['coding_trajectory'] = coding_trajectory

                self.logger.info("Coding completed")
                self.logger.info(f"Coding status: {coding_trajectory.status}")

            results['status'] = 'completed'
            self.logger.info("Multi-agent task execution completed")

            # 保存结果到 self.results（用于 save_results）
            result = {
                "task_id": task_id,
                "status": results['status'],
                "steps": 0,  # 多agent场景下steps计算方式不同
                "planning_trajectory": results.get('planning_trajectory'),
                "coding_trajectory": results.get('coding_trajectory'),
                "planning_result": results.get('planning_result'),
                "coding_result": results.get('coding_result'),
            }
            self.results.append(result)

        except Exception as e:
            self.logger.error(f"Multi-agent task execution failed: {e}", exc_info=True)
            results['status'] = 'failed'
            results['error'] = str(e)
            
            # 保存失败结果
            result = {
                "task_id": task_id,
                "status": "failed",
                "steps": 0,
                "error": str(e),
            }
            self.results.append(result)

        return results

    def _extract_agent_response(self, trajectory: Any) -> str:
        """从轨迹中提取Agent的最终回答

        Args:
            trajectory: 执行轨迹

        Returns:
            Agent的回答文本
        """
        if not trajectory or not trajectory.dialogs:
            return ""

        # 获取最后一个对话
        last_dialog = trajectory.dialogs[-1]
        
        # 查找最后一个助手消息
        for message in reversed(last_dialog.messages):
            if hasattr(message, 'role') and message.role.value == 'assistant':
                if hasattr(message, 'content') and message.content:
                    return message.content
        
        return ""

    def save_results(self, output_file: str):
        """保存实验结果

        覆盖基类方法，支持多agent轨迹的保存格式。
        将 planning 和 coding 轨迹分别保存为独立的条目，格式与基类兼容。

        Args:
            output_file: 输出文件路径
        """
        import json
        from pathlib import Path

        output_data = []
        for result in self.results:
            # 添加 planning 轨迹（如果存在）
            if 'planning_trajectory' in result and result['planning_trajectory']:
                planning_traj = result['planning_trajectory']
                output_data.append({
                    "task_id": planning_traj.task_id,
                    "status": planning_traj.status,
                    "steps": len(planning_traj.steps),
                    "trajectory": planning_traj.model_dump(),
                })
            
            # 添加 coding 轨迹（如果存在）
            if 'coding_trajectory' in result and result['coding_trajectory']:
                coding_traj = result['coding_trajectory']
                output_data.append({
                    "task_id": coding_traj.task_id,
                    "status": coding_traj.status,
                    "steps": len(coding_traj.steps),
                    "trajectory": coding_traj.model_dump(),
                })
            
            # 如果没有轨迹，创建一个汇总记录
            if 'planning_trajectory' not in result and 'coding_trajectory' not in result:
                output_data.append({
                    "task_id": result["task_id"],
                    "status": result.get("status", "unknown"),
                    "steps": result.get("steps", 0),
                    "trajectory": {
                        "task_id": result["task_id"],
                        "dialogs": [],
                        "steps": [],
                        "start_time": None,
                        "end_time": None,
                        "status": result.get("status", "unknown"),
                        "result": {
                            "planning_result": result.get("planning_result"),
                            "coding_result": result.get("coding_result"),
                        },
                        "meta": {
                            "agent_version": "1.0",
                            "task_type": "multi_agent"
                        }
                    },
                })

        output_path = Path(output_file)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        
        with open(output_path, "w", encoding='utf-8') as f:
            json.dump(output_data, f, indent=2, default=str, ensure_ascii=False)

        self.logger.info(f"Results saved to {output_file}")


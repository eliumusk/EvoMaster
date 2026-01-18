"""本地环境实现

使用本地 Session 在本地执行命令。
"""

from __future__ import annotations

import time
import uuid
from typing import Any

from pydantic import Field

from evomaster.agent.session import LocalSession, LocalSessionConfig

from .base import BaseEnv, EnvConfig


class LocalEnvConfig(EnvConfig):
    """本地环境配置"""
    session_config: LocalSessionConfig = Field(
        default_factory=LocalSessionConfig,
        description="LocalSession 配置"
    )


class LocalEnv(BaseEnv):
    """本地环境实现

    在本地直接执行命令，无需 Docker 或集群。
    使用 LocalSession 提供命令执行能力。
    适合开发和测试阶段。
    """

    def __init__(self, config: LocalEnvConfig | None = None):
        """初始化本地环境

        Args:
            config: 本地环境配置
        """
        super().__init__(config or LocalEnvConfig())
        self.config: LocalEnvConfig = config or LocalEnvConfig()
        self._session: LocalSession | None = None
        self._jobs: dict[str, dict[str, Any]] = {}

    def setup(self) -> None:
        """初始化本地环境"""
        if self._is_ready:
            self.logger.warning("Environment already setup")
            return

        self.logger.info("Setting up local environment")

        # 创建本地 Session
        self._session = LocalSession(self.config.session_config)
        self._session.open()

        self._is_ready = True
        self.logger.info("Local environment setup complete")

    def teardown(self) -> None:
        """清理本地环境"""
        if not self._is_ready:
            return

        self.logger.info("Tearing down local environment")

        if self._session:
            self._session.close()
            self._session = None

        self._is_ready = False
        self.logger.info("Local environment teardown complete")

    def get_session(self) -> LocalSession:
        """获取 Session

        Returns:
            LocalSession 实例
        """
        if not self._is_ready:
            raise RuntimeError("Environment not ready. Call setup() first")

        return self._session

    def submit_job(
        self,
        command: str,
        job_type: str = "debug",
        **kwargs: Any,
    ) -> str:
        """提交作业

        Args:
            command: 要执行的命令
            job_type: 作业类型（"debug" 或 "train"）
            **kwargs: 额外参数

        Returns:
            作业 ID
        """
        if not self._is_ready:
            raise RuntimeError("Environment not ready")

        job_id = str(uuid.uuid4())[:8]

        # 记录作业信息
        self._jobs[job_id] = {
            "command": command,
            "type": job_type,
            "status": "submitted",
            "submit_time": time.time(),
            "result": None,
        }

        self.logger.info(f"Job {job_id} submitted: {command}")

        # 立即执行命令（本地环境同步执行）
        try:
            result = self._session.exec_bash(command)
            self._jobs[job_id]["status"] = "completed"
            self._jobs[job_id]["result"] = result
            self.logger.info(f"Job {job_id} completed with exit_code {result.get('exit_code')}")
        except Exception as e:
            self._jobs[job_id]["status"] = "failed"
            self._jobs[job_id]["result"] = {"error": str(e)}
            self.logger.error(f"Job {job_id} failed: {e}")

        return job_id

    def get_job_status(self, job_id: str) -> dict[str, Any]:
        """查询作业状态

        Args:
            job_id: 作业 ID

        Returns:
            状态信息字典
        """
        if job_id not in self._jobs:
            return {
                "status": "unknown",
                "error": f"Job {job_id} not found",
            }

        job = self._jobs[job_id]
        return {
            "job_id": job_id,
            "command": job["command"],
            "type": job["type"],
            "status": job["status"],
            "submit_time": job["submit_time"],
            "result": job["result"],
        }

    def cancel_job(self, job_id: str) -> None:
        """取消作业

        Args:
            job_id: 作业 ID
        """
        if job_id in self._jobs:
            job = self._jobs[job_id]
            if job["status"] == "running":
                job["status"] = "cancelled"
                self.logger.info(f"Job {job_id} cancelled")
            else:
                self.logger.warning(f"Job {job_id} is not running, cannot cancel")

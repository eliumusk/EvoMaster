"""EvoMaster 本地 Session 实现

在本地直接执行命令，无需容器。
"""

from __future__ import annotations

import os
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from pydantic import Field

from .base import BaseSession, SessionConfig


class LocalSessionConfig(SessionConfig):
    """本地 Session 配置"""
    encoding: str = Field(default="utf-8", description="文件编码")
    symlinks: dict[str, str] = Field(
        default_factory=dict,
        description="软链接配置，格式：{源目录路径: 工作空间内的目标路径}"
    )


class LocalSession(BaseSession):
    """本地 Session 实现

    在本地直接执行 bash 命令，无需容器。
    提供与 DockerSession 相同的接口。
    """

    def __init__(self, config: LocalSessionConfig | None = None):
        super().__init__(config or LocalSessionConfig())
        self.config: LocalSessionConfig = config or LocalSessionConfig()

    def open(self) -> None:
        """打开本地会话"""
        if self._is_open:
            self.logger.warning("Session already open")
            return

        self.logger.info("Opening local session")
        
        # 确保工作目录存在
        workspace = Path(self.config.workspace_path)
        workspace.mkdir(parents=True, exist_ok=True)
        
        # 创建软链接
        if self.config.symlinks:
            self._create_symlinks(workspace)
        
        self._is_open = True
    
    def _create_symlinks(self, workspace: Path) -> None:
        """创建软链接
        
        Args:
            workspace: 工作空间路径
        """
        for source_dir, target_rel_path in self.config.symlinks.items():
            source_path = Path(source_dir)
            
            if not source_path.exists():
                self.logger.warning(f"源目录不存在，跳过软链接: {source_dir}")
                continue
            
            if not source_path.is_dir():
                self.logger.warning(f"源路径不是目录，跳过软链接: {source_dir}")
                continue
            
            # 目标路径是相对于工作空间的
            target_path = workspace / target_rel_path
            
            # 如果目标路径已存在，先删除（可能是之前的软链接或文件）
            if target_path.exists() or target_path.is_symlink():
                if target_path.is_symlink():
                    target_path.unlink()
                    self.logger.debug(f"删除已存在的软链接: {target_path}")
                else:
                    # 如果是目录，需要递归删除
                    import shutil
                    shutil.rmtree(target_path)
                    self.logger.debug(f"删除已存在的目录: {target_path}")
            
            # 确保目标路径的父目录存在
            target_path.parent.mkdir(parents=True, exist_ok=True)
            
            # 创建目标目录（如果不存在）
            target_path.mkdir(parents=True, exist_ok=True)
            
            # 将源目录下的所有内容链接到目标目录
            self._link_directory_contents(source_path, target_path)
            self.logger.info(f"创建软链接: {source_dir} 下的内容 -> {target_path}")
    
    def _link_directory_contents(self, source_dir: Path, target_dir: Path) -> None:
        """将源目录下的所有内容链接到目标目录
        
        Args:
            source_dir: 源目录路径
            target_dir: 目标目录路径
        """
        for item in source_dir.iterdir():
            source_item = source_dir / item.name
            target_item = target_dir / item.name
            
            # 如果目标已存在，跳过
            if target_item.exists() or target_item.is_symlink():
                self.logger.debug(f"目标已存在，跳过: {target_item}")
                continue
            
            try:
                os.symlink(source_item, target_item)
                self.logger.debug(f"创建软链接: {source_item} -> {target_item}")
            except OSError as e:
                self.logger.warning(f"创建软链接失败: {source_item} -> {target_item}, 错误: {e}")

    def close(self) -> None:
        """关闭本地会话"""
        if not self._is_open:
            return

        self.logger.info("Closing local session")
        self._is_open = False

    def exec_bash(
        self,
        command: str,
        timeout: int | None = None,
        is_input: bool = False,
    ) -> dict[str, Any]:
        """执行 bash 命令

        Args:
            command: 要执行的命令
            timeout: 超时时间（秒）
            is_input: 是否是输入（本地不支持，暂忽略）

        Returns:
            执行结果字典，包含：
            - stdout: 标准输出
            - stderr: 标准错误
            - exit_code: 退出码
            - working_dir: 工作目录
            - output: stdout + stderr 的组合
        """
        if not self._is_open:
            raise RuntimeError("Session not open")

        timeout = timeout or self.config.timeout

        # 检查工作目录是否存在
        workspace = Path(self.config.workspace_path)
        cwd = self.config.workspace_path if workspace.exists() else None

        try:
            result = subprocess.run(
                command,
                shell=True,
                capture_output=True,
                text=True,
                timeout=timeout,
                cwd=cwd,
            )

            return {
                "stdout": result.stdout,
                "stderr": result.stderr,
                "exit_code": result.returncode,
                "working_dir": cwd or self.config.workspace_path,
                "output": result.stdout + result.stderr,
            }
        except subprocess.TimeoutExpired:
            return {
                "stdout": "",
                "stderr": f"Command timed out after {timeout}s",
                "exit_code": -1,
                "working_dir": cwd or self.config.workspace_path,
                "output": f"Command timed out after {timeout}s",
            }
        except Exception as e:
            return {
                "stdout": "",
                "stderr": str(e),
                "exit_code": -1,
                "working_dir": cwd or self.config.workspace_path,
                "output": str(e),
            }

    def upload(self, local_path: str, remote_path: str) -> None:
        """上传文件（本地直接复制）

        Args:
            local_path: 本地文件路径
            remote_path: 远程文件路径
        """
        import shutil

        local_file = Path(local_path)
        remote_file = Path(remote_path)

        if not local_file.exists():
            raise FileNotFoundError(f"Local file not found: {local_path}")

        # 创建远程目录
        remote_file.parent.mkdir(parents=True, exist_ok=True)

        if local_file.is_file():
            shutil.copy2(local_file, remote_file)
            self.logger.debug(f"Uploaded file {local_path} to {remote_path}")
        elif local_file.is_dir():
            shutil.copytree(local_file, remote_file, dirs_exist_ok=True)
            self.logger.debug(f"Uploaded directory {local_path} to {remote_path}")

    def download(self, remote_path: str, timeout: int | None = None) -> bytes:
        """下载文件（本地直接读取）

        Args:
            remote_path: 远程文件路径
            timeout: 超时时间（本地不使用）

        Returns:
            文件内容（字节）
        """
        remote_file = Path(remote_path)

        if not remote_file.exists():
            raise FileNotFoundError(f"Remote file not found: {remote_path}")

        if not remote_file.is_file():
            raise IsADirectoryError(f"Remote path is not a file: {remote_path}")

        with open(remote_file, "rb") as f:
            return f.read()

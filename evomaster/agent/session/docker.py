"""EvoMaster Docker Session 实现

基于 Docker 容器的 Session 实现，提供隔离的执行环境。
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any, Literal

from pydantic import Field

from .base import BaseSession, SessionConfig


class DockerSessionConfig(SessionConfig):
    """Docker Session 配置"""
    image: str = Field(default="python:3.11-slim", description="Docker 镜像")
    container_name: str | None = Field(default=None, description="容器名称，None 自动生成")
    working_dir: str = Field(default="/workspace", description="工作目录")
    memory_limit: str = Field(default="4g", description="内存限制")
    cpu_limit: float = Field(default=2.0, description="CPU 限制")
    gpu_devices: str | list[str] | None = Field(default=None, description="GPU 设备，如 'all' 或 ['0', '1']，None 表示不使用 GPU")
    network_mode: str = Field(default="bridge", description="网络模式")
    volumes: dict[str, str] = Field(default_factory=dict, description="挂载卷 {host_path: container_path}")
    env_vars: dict[str, str] = Field(default_factory=dict, description="环境变量")
    auto_remove: bool = Field(default=True, description="容器结束后自动删除")
    use_existing_container: str | None = Field(default=None, description="使用已存在的容器名称，如果设置则不会创建新容器")


# PS1 Prompt 配置，用于解析 bash 输出
PS1_BEGIN = "\n===PS1JSONBEGIN===\n"
PS1_END = "\n===PS1JSONEND===\n"
PS1_PATTERN = re.compile(
    f"{PS1_BEGIN.strip()}(.*?){PS1_END.strip()}",
    re.DOTALL | re.MULTILINE,
)


class BashMetadata:
    """Bash 执行元数据"""
    
    def __init__(
        self,
        exit_code: int = -1,
        working_dir: str = "",
        pid: int = -1,
    ):
        self.exit_code = exit_code
        self.working_dir = working_dir
        self.pid = pid

    @classmethod
    def to_ps1_prompt(cls) -> str:
        """生成 PS1 提示符配置"""
        prompt = "===PS1JSONBEGIN==="
        json_str = json.dumps({
            "pid": "$!",
            "exit_code": "$?",
            "working_dir": r"$(pwd)",
        }, indent=2)
        prompt += json_str.replace('"', r'\"')
        prompt += "===PS1JSONEND===\n"
        return prompt

    @classmethod
    def from_json(cls, json_str: str) -> BashMetadata:
        """从 JSON 解析元数据"""
        try:
            data = json.loads(json_str)
            return cls(
                exit_code=int(data.get("exit_code", -1)),
                working_dir=data.get("working_dir", ""),
                pid=int(data.get("pid", -1)) if data.get("pid") else -1,
            )
        except (json.JSONDecodeError, ValueError):
            return cls()


class DockerSession(BaseSession):
    """Docker Session 实现
    
    使用 Docker 容器提供隔离的执行环境。
    内部使用 docker exec 来执行命令。
    """

    def __init__(self, config: DockerSessionConfig | None = None):
        super().__init__(config)
        self.config: DockerSessionConfig = config or DockerSessionConfig()
        self._container_id: str | None = None
        self._tmux_session: str | None = None
        self._tmux_log_path: str | None = None
        self._last_ps1_count: int = 0
        self._prev_command_status: Literal["completed", "timeout"] = "completed"
        self._prev_command_output: str = ""
    
    def _is_mounted_path(self, container_path: str) -> tuple[bool, str | None]:
        """检查路径是否在挂载的卷中
        
        Args:
            container_path: 容器内的路径（应该是绝对路径）
            
        Returns:
            (is_mounted, host_path): 是否在挂载卷中，以及对应的宿主机路径（如果存在）
        """
        if not self.config.volumes:
            return False, None
        
        # 规范化容器路径（确保是绝对路径，去除末尾的斜杠）
        container_path = str(Path(container_path).as_posix())
        if not container_path.startswith("/"):
            # 如果不是绝对路径，可能需要先解析，但这里我们假设已经是绝对路径
            # 如果不是，返回 False
            return False, None
        
        # 检查每个挂载卷
        for host_path, mount_point in self.config.volumes.items():
            # 规范化挂载点路径
            mount_point_norm = str(Path(mount_point).as_posix())
            
            # 检查容器路径是否以挂载点开头
            # 需要确保是精确匹配（避免 /workspace 匹配 /workspace2）
            if container_path == mount_point_norm:
                # 完全匹配挂载点本身
                return True, str(Path(host_path))
            elif container_path.startswith(mount_point_norm + "/"):
                # 是挂载点的子路径
                # 计算相对路径
                relative_path = container_path[len(mount_point_norm):].lstrip("/")
                # 构建宿主机路径
                host_path_obj = Path(host_path) / relative_path
                return True, str(host_path_obj)
        
        return False, None
        
    def open(self) -> None:
        """启动 Docker 容器"""
        if self._is_open:
            self.logger.warning("Session already open")
            return
        
        # 如果容器 ID 已存在（之前打开过但关闭了），检查容器状态
        if self._container_id:
            # 检查容器是否还在运行
            result = subprocess.run(
                ["docker", "ps", "--filter", f"id={self._container_id}", "--format", "{{.ID}}"],
                capture_output=True,
                text=True,
                timeout=10,
            )
            if result.returncode == 0 and result.stdout.strip():
                # 容器正在运行，直接复用
                self.logger.info(f"Reusing existing running container: {self._container_id[:12]}")
                # 重新初始化 tmux（如果容器重启了，tmux 可能需要重新设置）
                try:
                    self._setup_tmux()
                except Exception as e:
                    self.logger.warning(f"Failed to setup tmux, will retry: {e}")
                    # 如果 tmux 设置失败，尝试重新创建
                    self._setup_tmux()
                self._is_open = True
                return
            else:
                # 容器已停止，尝试启动
                self.logger.info(f"Starting existing stopped container: {self._container_id[:12]}")
                try:
                    result = subprocess.run(
                        ["docker", "start", self._container_id],
                        capture_output=True,
                        text=True,
                        timeout=30,
                    )
                    if result.returncode == 0:
                        # 等待容器完全启动
                        time.sleep(1)
                        self._setup_tmux()
                        self._is_open = True
                        return
                    else:
                        self.logger.warning(f"Failed to start container: {result.stderr}")
                        # 继续创建新容器
                        self._container_id = None
                except Exception as e:
                    self.logger.warning(f"Error starting container: {e}")
                    # 继续创建新容器
                    self._container_id = None
        
        # 如果指定使用已存在的容器
        if self.config.use_existing_container:
            self.logger.info(f"Using existing container: {self.config.use_existing_container}")
            # 检查容器是否存在且运行中
            result = subprocess.run(
                ["docker", "ps", "--filter", f"name={self.config.use_existing_container}", "--format", "{{.ID}}"],
                capture_output=True,
                text=True,
                timeout=10,
            )
            if result.returncode == 0 and result.stdout.strip():
                self._container_id = result.stdout.strip()
                self.logger.info(f"Found running container: {self._container_id[:12]}")
            else:
                # 尝试查找停止的容器
                result = subprocess.run(
                    ["docker", "ps", "-a", "--filter", f"name={self.config.use_existing_container}", "--format", "{{.ID}}"],
                    capture_output=True,
                    text=True,
                    timeout=10,
                )
                if result.returncode == 0 and result.stdout.strip():
                    container_id = result.stdout.strip()
                    # 启动容器
                    subprocess.run(
                        ["docker", "start", container_id],
                        capture_output=True,
                        timeout=30,
                    )
                    self._container_id = container_id
                    self.logger.info(f"Started existing container: {self._container_id[:12]}")
                else:
                    raise RuntimeError(f"Container '{self.config.use_existing_container}' not found")
            
            # 初始化 tmux 会话（用于持久化 bash 环境）
            self._setup_tmux()
            self._is_open = True
            return
        
        self.logger.info(f"Starting Docker container with image: {self.config.image}")
        
        # 容器名
        container_name = self.config.container_name or f"evomaster-{os.getpid()}-{int(time.time())}"
        
        # 如果指定了容器名，检查容器是否已存在
        if self.config.container_name:
            result = subprocess.run(
                ["docker", "ps", "-a", "--filter", f"name={container_name}", "--format", "{{.ID}}"],
                capture_output=True,
                text=True,
                timeout=10,
            )
            if result.returncode == 0 and result.stdout.strip():
                container_id = result.stdout.strip()
                # 容器已存在，检查是否运行中
                result_running = subprocess.run(
                    ["docker", "ps", "--filter", f"id={container_id}", "--format", "{{.ID}}"],
                    capture_output=True,
                    text=True,
                    timeout=10,
                )
                if result_running.returncode == 0 and result_running.stdout.strip():
                    # 容器正在运行，直接复用
                    self.logger.info(f"Reusing existing running container: {container_id[:12]}")
                    self._container_id = container_id
                    self._setup_tmux()
                    self._is_open = True
                    return
                else:
                    # 容器已停止，启动它
                    self.logger.info(f"Starting existing stopped container: {container_id[:12]}")
                    subprocess.run(
                        ["docker", "start", container_id],
                        capture_output=True,
                        timeout=30,
                    )
                    time.sleep(1)
                    self._container_id = container_id
                    self._setup_tmux()
                    self._is_open = True
                    return
        
        # 构建 docker run 命令
        cmd = ["docker", "run", "-d"]
        cmd.extend(["--name", container_name])
        
        # 资源限制
        cmd.extend(["--memory", self.config.memory_limit])
        cmd.extend(["--cpus", str(self.config.cpu_limit)])
        
        # GPU 设备
        if self.config.gpu_devices is not None:
            if isinstance(self.config.gpu_devices, str):
                if self.config.gpu_devices.lower() == "all":
                    cmd.extend(["--gpus", "all"])
                else:
                    cmd.extend(["--gpus", f"device={self.config.gpu_devices}"])
            elif isinstance(self.config.gpu_devices, list):
                devices_str = ",".join(self.config.gpu_devices)
                cmd.extend(["--gpus", f"device={devices_str}"])
        
        # 网络
        cmd.extend(["--network", self.config.network_mode])
        
        # 工作目录
        cmd.extend(["-w", self.config.working_dir])
        
        # 挂载卷
        for host_path, container_path in self.config.volumes.items():
            cmd.extend(["-v", f"{host_path}:{container_path}"])
        
        # 环境变量
        for key, value in self.config.env_vars.items():
            cmd.extend(["-e", f"{key}={value}"])
        
        # 自动删除
        if self.config.auto_remove:
            cmd.append("--rm")
        
        # 镜像和命令（使用 tail -f 保持容器运行）
        cmd.extend([self.config.image, "tail", "-f", "/dev/null"])
        
        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=60,
            )
            
            if result.returncode != 0:
                raise RuntimeError(f"Failed to start container: {result.stderr}")
            
            self._container_id = result.stdout.strip()
            self.logger.info(f"Container started: {self._container_id[:12]}")
            
            # 初始化工作目录权限，确保可以写入文件
            try:
                self._docker_exec(f"mkdir -p {self.config.working_dir} && chmod 777 {self.config.working_dir}")
            except Exception as e:
                self.logger.warning(f"Failed to initialize workspace directory: {e}")
            
            # 初始化 tmux 会话（用于持久化 bash 环境）
            self._setup_tmux()
            
            self._is_open = True
            
        except subprocess.TimeoutExpired:
            raise RuntimeError("Timeout starting Docker container")
        except Exception as e:
            self.logger.error(f"Failed to start Docker container: {e}")
            raise

    def close(self) -> None:
        """关闭会话
        
        如果 auto_remove=True，会停止并删除容器。
        如果 auto_remove=False，只标记会话为关闭状态，容器继续运行以便复用。
        """
        if not self._is_open:
            return
        
        if self._container_id:
            if self.config.auto_remove:
                # 自动删除模式：停止并删除容器
                self.logger.info(f"Stopping and removing container: {self._container_id[:12]}")
                try:
                    subprocess.run(
                        ["docker", "stop", self._container_id],
                        capture_output=True,
                        timeout=30,
                    )
                    subprocess.run(
                        ["docker", "rm", "-f", self._container_id],
                        capture_output=True,
                        timeout=30,
                    )
                except Exception as e:
                    self.logger.warning(f"Error stopping/removing container: {e}")
                self._container_id = None
            else:
                # 保留容器模式：只标记关闭，容器继续运行
                self.logger.info(f"Session closed (container {self._container_id[:12]} kept running for reuse)")
        
        self._is_open = False
        self.logger.info("Session closed")

    def _setup_tmux(self) -> None:
        """设置 tmux 会话"""
        session_name = f"evo-{self._container_id[:8]}"
        log_path = f"/tmp/evo-{self._container_id[:8]}.log"
        
        self._tmux_session = session_name
        self._tmux_log_path = log_path
        
        # 安装 tmux（如果需要）
        self._docker_exec("apt-get update && apt-get install -y tmux || true", timeout=120)
        
        # 创建 tmux 会话
        self._docker_exec(f"tmux new-session -d -s {session_name} 'bash -i'")
        
        # 设置管道日志
        self._docker_exec(f"tmux pipe-pane -o -t {session_name} 'cat >> {log_path}'")
        
        # 设置 PS1 提示符
        ps1 = BashMetadata.to_ps1_prompt()
        init_cmd = f"PROMPT_COMMAND='PS1=\"{ps1}\"'"
        self._tmux_send_keys(init_cmd, enter=True)
        
        # 触发第一个提示符
        self._tmux_send_keys("", enter=True)
        time.sleep(0.5)
        
        # 获取初始 PS1 计数
        logs = self._get_tmux_logs()
        matches = list(PS1_PATTERN.finditer(logs))
        self._last_ps1_count = len(matches)
        
        self.logger.debug(f"Tmux session {session_name} initialized with {self._last_ps1_count} PS1 markers")

    def _docker_exec(
        self,
        command: str,
        timeout: int | None = None,
        workdir: str | None = None,
    ) -> dict[str, Any]:
        """在容器中执行命令（直接执行，非 tmux）"""
        if not self._container_id:
            raise RuntimeError("Container not started")
        
        timeout = timeout or self.config.timeout
        
        cmd = ["docker", "exec"]
        if workdir:
            cmd.extend(["-w", workdir])
        cmd.extend([self._container_id, "bash", "-c", command])
        
        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=timeout,
            )
            return {
                "stdout": result.stdout,
                "stderr": result.stderr,
                "exit_code": result.returncode,
                "output": result.stdout + result.stderr,
            }
        except subprocess.TimeoutExpired:
            return {
                "stdout": "",
                "stderr": f"Command timed out after {timeout}s",
                "exit_code": -1,
                "output": f"Command timed out after {timeout}s",
            }

    def _tmux_send_keys(self, keys: str, enter: bool = False) -> None:
        """向 tmux 发送按键"""
        if not self._tmux_session:
            raise RuntimeError("Tmux session not initialized")
        
        # 转义单引号
        escaped = keys.replace("'", "'\\''")
        cmd = f"tmux send-keys -t {self._tmux_session} '{escaped}'"
        if enter:
            cmd += " C-m"
        
        self._docker_exec(cmd)

    def _get_tmux_logs(self) -> str:
        """获取 tmux 日志"""
        if not self._tmux_log_path:
            return ""
        
        result = self._docker_exec(f"cat {self._tmux_log_path} 2>/dev/null || echo ''")
        return result.get("stdout", "")

    def exec_bash(
        self,
        command: str,
        timeout: int | None = None,
        is_input: bool = False,
    ) -> dict[str, Any]:
        """通过 tmux 执行 bash 命令
        
        提供持久化的 bash 环境，支持环境变量、工作目录等状态保持。
        """
        if not self._is_open:
            raise RuntimeError("Session not open")
        
        timeout = timeout or self.config.timeout
        command = command.strip()
        
        # 处理输入模式
        if is_input:
            if self._prev_command_status == "completed":
                if command == "":
                    return {
                        "stdout": "ERROR: No previous running command to retrieve logs from.",
                        "stderr": "",
                        "exit_code": 1,
                    }
                else:
                    return {
                        "stdout": "ERROR: No previous running command to interact with.",
                        "stderr": "",
                        "exit_code": 1,
                    }
            
            # 发送控制信号或输入
            if command.startswith("C-") and len(command) == 3:
                self._tmux_send_keys(command, enter=False)
            elif command == "":
                pass  # 只获取日志
            else:
                self._tmux_send_keys(command, enter=True)
        else:
            # 正常命令执行
            if self._prev_command_status != "completed" and command != "":
                return {
                    "stdout": f"[Previous command is still running. Use is_input=true to interact.]",
                    "stderr": "",
                    "exit_code": 1,
                }
            
            if command != "":
                self._tmux_send_keys(command, enter=True)
        
        # 等待命令完成
        start_time = time.time()
        poll_interval = 0.5
        self._prev_command_status = "timeout"
        
        while time.time() - start_time < timeout:
            logs = self._get_tmux_logs()
            matches = list(PS1_PATTERN.finditer(logs))
            ps1_count = len(matches)
            
            if ps1_count > self._last_ps1_count:
                # 命令完成
                self._prev_command_status = "completed"
                break
            
            time.sleep(poll_interval)
        
        # 解析输出
        logs = self._get_tmux_logs()
        matches = list(PS1_PATTERN.finditer(logs))
        ps1_count = len(matches)
        
        output = ""
        exit_code = -1
        working_dir = ""
        
        if ps1_count > self._last_ps1_count:
            # 提取最后一个命令的输出
            if self._last_ps1_count > 0:
                prev_match = matches[self._last_ps1_count - 1]
                curr_match = matches[ps1_count - 1]
                output = logs[prev_match.end():curr_match.start()]
            else:
                curr_match = matches[ps1_count - 1]
                output = logs[:curr_match.start()]
            
            # 解析元数据
            try:
                metadata = BashMetadata.from_json(matches[-1].group(1))
                exit_code = metadata.exit_code
                working_dir = metadata.working_dir
            except Exception:
                pass
            
            self._last_ps1_count = ps1_count
        else:
            # 超时，获取部分输出
            if self._last_ps1_count > 0 and matches:
                prev_match = matches[self._last_ps1_count - 1]
                output = logs[prev_match.end():]
        
        # 清理输出
        output = output.strip()
        if command and output.startswith(command):
            output = output[len(command):].strip()
        
        # 构建结果
        result = {
            "stdout": output,
            "stderr": "",
            "exit_code": exit_code,
            "working_dir": working_dir,
            "output": output,
        }
        
        if self._prev_command_status == "timeout":
            result["stdout"] += f"\n[Command timed out after {timeout}s]"
            result["exit_code"] = -1
        
        return result

    def upload(self, local_path: str, remote_path: str) -> None:
        """上传文件到容器
        
        如果目标路径在挂载的卷中，直接在宿主机复制文件。
        """
        if not self._container_id:
            raise RuntimeError("Container not started")
        
        # 检查是否在挂载卷中
        is_mounted, host_path = self._is_mounted_path(remote_path)
        
        if is_mounted and host_path:
            # 直接在宿主机复制文件
            try:
                import shutil
                
                # 确保目标目录存在
                host_path_obj = Path(host_path)
                host_path_obj.parent.mkdir(parents=True, exist_ok=True)
                
                # 复制文件
                shutil.copy2(local_path, host_path)
            except Exception as e:
                raise RuntimeError(f"Failed to upload file {local_path} to host path {host_path}: {e}")
            return
        
        # 不在挂载卷中，使用 docker cp
        # 确保远程目录存在并设置正确权限
        remote_dir = str(Path(remote_path).parent)
        # 创建目录并设置权限（777 确保所有用户都可以写入）
        self._docker_exec(f"mkdir -p {remote_dir} && chmod 777 {remote_dir}")
        
        cmd = ["docker", "cp", local_path, f"{self._container_id}:{remote_path}"]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        
        if result.returncode != 0:
            raise RuntimeError(f"Failed to upload file: {result.stderr}")
        
        # 上传后设置文件权限，确保可读写执行
        self._docker_exec(f"chmod 777 {remote_path}")

    def read_file(self, remote_path: str, encoding: str = "utf-8") -> str:
        """读取远程文件内容（文本）
        
        如果路径在挂载的卷中，直接在宿主机读取。
        """
        is_mounted, host_path = self._is_mounted_path(remote_path)
        
        if is_mounted and host_path:
            # 直接在宿主机读取
            try:
                with open(host_path, "r", encoding=encoding) as f:
                    return f.read()
            except FileNotFoundError:
                raise RuntimeError(f"File not found: {remote_path} (host path: {host_path})")
            except Exception as e:
                raise RuntimeError(f"Failed to read file {remote_path} from host: {e}")
        
        # 不在挂载卷中，使用基类方法（会调用 download）
        return super().read_file(remote_path, encoding)
    
    def write_file(self, remote_path: str, content: str, encoding: str = "utf-8") -> None:
        """写入内容到远程文件
        
        如果路径在挂载的卷中，直接在宿主机写入。
        """
        is_mounted, host_path = self._is_mounted_path(remote_path)
        
        if is_mounted and host_path:
            # 直接在宿主机写入
            try:
                # 确保目录存在
                host_path_obj = Path(host_path)
                host_path_obj.parent.mkdir(parents=True, exist_ok=True)
                
                # 写入文件
                with open(host_path, "w", encoding=encoding) as f:
                    f.write(content)
            except Exception as e:
                raise RuntimeError(f"Failed to write file {remote_path} to host: {e}")
            return
        
        # 不在挂载卷中，使用基类方法（会调用 upload）
        super().write_file(remote_path, content, encoding)
    
    def download(self, remote_path: str, timeout: int | None = None) -> bytes:
        """从容器下载文件
        
        如果路径在挂载的卷中，直接在宿主机读取。
        """
        if not self._container_id:
            raise RuntimeError("Container not started")
        
        # 检查是否在挂载卷中
        is_mounted, host_path = self._is_mounted_path(remote_path)
        
        if is_mounted and host_path:
            # 直接在宿主机读取
            try:
                # 检查是否是目录
                if os.path.isdir(host_path):
                    raise RuntimeError(f"Cannot download directory: {remote_path}. Use exec_bash to list directory contents instead.")
                
                with open(host_path, "rb") as f:
                    return f.read()
            except FileNotFoundError:
                raise RuntimeError(f"File not found: {remote_path} (host path: {host_path})")
            except Exception as e:
                raise RuntimeError(f"Failed to download file {remote_path} from host: {e}")
        
        # 不在挂载卷中，使用 docker cp
        # 检查路径是否是目录，docker cp 不能复制目录
        if self.is_directory(remote_path):
            raise RuntimeError(f"Cannot download directory: {remote_path}. Use exec_bash to list directory contents instead.")
        
        timeout = timeout or 60
        
        with tempfile.NamedTemporaryFile(delete=False) as f:
            temp_path = f.name
        
        try:
            cmd = ["docker", "cp", f"{self._container_id}:{remote_path}", temp_path]
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
            
            if result.returncode != 0:
                # 检查错误信息中是否包含目录相关的错误
                error_msg = result.stderr.strip()
                if "cannot copy directory" in error_msg.lower() or "is a directory" in error_msg.lower():
                    raise RuntimeError(f"Cannot download directory: {remote_path}. Use exec_bash to list directory contents instead.")
                raise RuntimeError(f"Failed to download file: {error_msg}")
            
            with open(temp_path, "rb") as f:
                return f.read()
        finally:
            if os.path.exists(temp_path):
                os.unlink(temp_path)
    
    def path_exists(self, remote_path: str) -> bool:
        """检查远程路径是否存在
        
        如果路径在挂载的卷中，直接在宿主机检查。
        """
        is_mounted, host_path = self._is_mounted_path(remote_path)
        
        if is_mounted and host_path:
            return os.path.exists(host_path)
        
        # 不在挂载卷中，使用基类方法
        return super().path_exists(remote_path)
    
    def is_file(self, remote_path: str) -> bool:
        """检查远程路径是否是文件
        
        如果路径在挂载的卷中，直接在宿主机检查。
        """
        is_mounted, host_path = self._is_mounted_path(remote_path)
        
        if is_mounted and host_path:
            return os.path.isfile(host_path)
        
        # 不在挂载卷中，使用基类方法
        return super().is_file(remote_path)
    
    def is_directory(self, remote_path: str) -> bool:
        """检查远程路径是否是目录
        
        如果路径在挂载的卷中，直接在宿主机检查。
        """
        is_mounted, host_path = self._is_mounted_path(remote_path)
        
        if is_mounted and host_path:
            return os.path.isdir(host_path)
        
        # 不在挂载卷中，使用基类方法
        return super().is_directory(remote_path)


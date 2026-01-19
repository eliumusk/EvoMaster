"""MCP 工具管理器

负责 MCP 连接的初始化、工具注册和生命周期管理。
"""

from __future__ import annotations

import asyncio
import logging
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from ..base import ToolRegistry
    from .mcp import MCPTool


class MCPToolManager:
    """MCP 工具管理器

    管理 MCP 服务器连接和工具注册。
    采用混合方案（方案C）：
    - 对外：注册到统一的 ToolRegistry
    - 对内：独立管理 MCP 连接和工具

    职责：
    1. 管理 MCP 服务器连接
    2. 创建 MCPTool 实例
    3. 按服务器组织工具
    4. 注册到 ToolRegistry
    5. 生命周期管理（添加/移除服务器）

    使用示例：
        manager = MCPToolManager()

        # 添加 MCP 服务器
        await manager.add_server(
            name="github",
            transport="stdio",
            command="python",
            args=["mcp_servers/github_server.py"]
        )

        # 注册到 ToolRegistry
        manager.register_tools(tool_registry)

        # 清理
        await manager.cleanup()
    """

    def __init__(self):
        """初始化 MCP 工具管理器"""
        # MCP 连接：{server_name: MCPConnection}
        self.connections: dict[str, Any] = {}

        # 按服务器组织的工具：{server_name: {tool_name: MCPTool}}
        self.tools_by_server: dict[str, dict[str, MCPTool]] = {}

        # 已注册到的 ToolRegistry（用于后续移除工具）
        self._registered_registry: ToolRegistry | None = None

        self.logger = logging.getLogger(self.__class__.__name__)

    async def add_server(
        self,
        name: str,
        transport: str,
        **connection_kwargs
    ) -> None:
        """添加 MCP 服务器

        Args:
            name: 服务器名称（用于标识和工具命名前缀）
            transport: 传输方式（stdio/sse/http）
            **connection_kwargs: 连接参数
                - stdio: command, args, env
                - sse/http: url, headers

        Raises:
            ValueError: 服务器名称已存在
            Exception: 连接失败或获取工具失败
        """
        if name in self.connections:
            raise ValueError(f"MCP server '{name}' already exists")

        self.logger.info(f"Adding MCP server: {name} ({transport})")

        try:
            # 1. 创建连接
            from .mcp_connection import create_connection

            connection = create_connection(
                transport=transport,
                **connection_kwargs
            )

            # 2. 初始化连接
            await connection.__aenter__()
            self.connections[name] = connection

            # 3. 获取工具列表
            tools_info = await connection.list_tools()
            self.logger.info(f"Found {len(tools_info)} tools from MCP server '{name}'")

            # 4. 创建 MCPTool 实例
            from .mcp import MCPTool

            server_tools = {}
            for tool_info in tools_info:
                original_name = tool_info["name"]
                # 添加服务器前缀避免命名冲突
                prefixed_name = f"{name}_{original_name}"

                mcp_tool = MCPTool(
                    mcp_connection=connection,
                    tool_name=prefixed_name,
                    tool_description=tool_info.get("description", ""),
                    input_schema=tool_info.get("input_schema", {}),
                )

                # 设置元数据
                mcp_tool._mcp_server = name

                server_tools[prefixed_name] = mcp_tool
                self.logger.debug(f"Created MCP tool: {prefixed_name}")

            # 5. 保存工具
            self.tools_by_server[name] = server_tools

            # 6. 如果已经注册到 ToolRegistry，立即注册新工具
            if self._registered_registry:
                for tool in server_tools.values():
                    self._registered_registry.register(tool)
                    self.logger.debug(f"Auto-registered MCP tool: {tool.name}")

            self.logger.info(f"Successfully added MCP server '{name}' with {len(server_tools)} tools")

        except Exception as e:
            self.logger.error(f"Failed to add MCP server '{name}': {e}")
            # 清理部分创建的资源
            if name in self.connections:
                try:
                    await self.connections[name].__aexit__(None, None, None)
                except:
                    pass
                del self.connections[name]
            raise

    def register_tools(self, tool_registry: ToolRegistry) -> None:
        """将所有 MCP 工具注册到 ToolRegistry

        Args:
            tool_registry: 目标工具注册表
        """
        self._registered_registry = tool_registry

        total_count = 0
        for server_name, tools in self.tools_by_server.items():
            for tool_name, tool in tools.items():
                tool_registry.register(tool)
                total_count += 1
                self.logger.debug(f"Registered MCP tool: {tool_name} (from {server_name})")

        self.logger.info(f"Registered {total_count} MCP tools to ToolRegistry")

    async def remove_server(self, server_name: str) -> None:
        """移除 MCP 服务器及其所有工具

        Args:
            server_name: 服务器名称

        Raises:
            ValueError: 服务器不存在
        """
        if server_name not in self.connections:
            raise ValueError(f"MCP server '{server_name}' not found")

        self.logger.info(f"Removing MCP server: {server_name}")

        try:
            # 1. 从 ToolRegistry 中移除工具
            if self._registered_registry and server_name in self.tools_by_server:
                for tool_name in self.tools_by_server[server_name]:
                    self._registered_registry.unregister(tool_name)
                    self.logger.debug(f"Unregistered MCP tool: {tool_name}")

            # 2. 关闭连接
            if server_name in self.connections:
                connection = self.connections[server_name]
                await connection.__aexit__(None, None, None)
                del self.connections[server_name]

            # 3. 清理工具记录
            if server_name in self.tools_by_server:
                tool_count = len(self.tools_by_server[server_name])
                del self.tools_by_server[server_name]
                self.logger.info(f"Removed {tool_count} tools from server '{server_name}'")

        except Exception as e:
            self.logger.error(f"Error removing MCP server '{server_name}': {e}")
            raise

    async def reload_server(self, server_name: str) -> None:
        """重新加载 MCP 服务器的工具

        用于工具热重载场景。

        Args:
            server_name: 服务器名称

        Raises:
            ValueError: 服务器不存在
        """
        if server_name not in self.connections:
            raise ValueError(f"MCP server '{server_name}' not found")

        self.logger.info(f"Reloading MCP server: {server_name}")

        # 保存连接配置（简化实现，实际可能需要保存完整配置）
        connection = self.connections[server_name]

        # 移除并重新添加
        # 注意：这里简化处理，实际应该保存原始配置
        await self.remove_server(server_name)

        # 重新获取工具
        tools_info = await connection.list_tools()

        # 重新创建工具（类似 add_server 的逻辑）
        from .mcp import MCPTool

        server_tools = {}
        for tool_info in tools_info:
            original_name = tool_info["name"]
            prefixed_name = f"{server_name}_{original_name}"

            mcp_tool = MCPTool(
                mcp_connection=connection,
                tool_name=prefixed_name,
                tool_description=tool_info.get("description", ""),
                input_schema=tool_info.get("input_schema", {}),
            )
            mcp_tool._mcp_server = server_name

            server_tools[prefixed_name] = mcp_tool

        self.tools_by_server[server_name] = server_tools
        self.connections[server_name] = connection

        # 重新注册
        if self._registered_registry:
            for tool in server_tools.values():
                self._registered_registry.register(tool)

        self.logger.info(f"Reloaded {len(server_tools)} tools from server '{server_name}'")

    async def cleanup(self) -> None:
        """清理所有 MCP 连接"""
        self.logger.info("Cleaning up MCP connections")

        for name in list(self.connections.keys()):
            try:
                await self.remove_server(name)
            except Exception as e:
                self.logger.warning(f"Error cleaning up MCP server '{name}': {e}")

        self.connections.clear()
        self.tools_by_server.clear()
        self._registered_registry = None

        self.logger.info("MCP cleanup complete")

    def get_tool_names(self) -> list[str]:
        """获取所有 MCP 工具名称

        Returns:
            工具名称列表
        """
        names = []
        for tools in self.tools_by_server.values():
            names.extend(tools.keys())
        return names

    def get_server_names(self) -> list[str]:
        """获取所有 MCP 服务器名称

        Returns:
            服务器名称列表
        """
        return list(self.connections.keys())

    def get_tools_by_server(self, server_name: str) -> list[MCPTool]:
        """获取特定服务器的所有工具

        Args:
            server_name: 服务器名称

        Returns:
            工具列表
        """
        return list(self.tools_by_server.get(server_name, {}).values())

    def get_stats(self) -> dict[str, Any]:
        """获取统计信息

        Returns:
            统计信息字典
        """
        stats = {
            "total_servers": len(self.connections),
            "total_tools": len(self.get_tool_names()),
            "servers": {}
        }

        for server_name, tools in self.tools_by_server.items():
            server_stats = {
                "tool_count": len(tools),
                "tools": {}
            }
            for tool_name, tool in tools.items():
                server_stats["tools"][tool_name] = tool.get_stats()
            stats["servers"][server_name] = server_stats

        return stats

# MCP Tools 集成示例

本示例展示如何在 EvoMaster 中使用 MCP (Model Context Protocol) 工具。

## 架构说明

采用**方案C（混合方案）**：
- **对外统一**：Agent 只看到一个 ToolRegistry
- **对内分离**：MCPToolManager 独立管理 MCP 连接和工具
- **元数据标记**：通过 `_is_mcp_tool` 和 `_mcp_server` 标记工具来源

## 目录结构

```
mcp-example/
├── configs/
│   ├── config.yaml         # 主配置文件
│   └── mcp_config.json     # MCP 服务器配置（标准格式）
├── main.py                 # 主程序
└── README.md               # 本文档
```

## 配置说明

### 1. 主配置文件（config.yaml）

```yaml
# MCP 配置
mcp:
  # MCP 配置文件路径（相对于 config_dir 或绝对路径）
  config_file: "mcp_config.json"

  # 是否启用 MCP（可选，默认 true）
  enabled: true
```

**说明**：
- `config_file`: 指向 MCP 配置文件的路径
  - 相对路径：相对于 `config_dir`（即 `configs/` 目录）
  - 绝对路径：如 `/path/to/mcp_config.json`
- `enabled`: 控制是否启用 MCP 功能

### 2. MCP 配置文件（mcp_config.json）

采用**标准 MCP JSON 格式**，与 Claude Desktop 等应用兼容：

```json
{
  "mcpServers": {
    "filesystem": {
      "command": "npx",
      "args": [
        "-y",
        "@modelcontextprotocol/server-filesystem",
        "/tmp/mcp_workspace"
      ],
      "env": {
        "DEBUG": "false"
      }
    },
    "github": {
      "command": "npx",
      "args": [
        "-y",
        "@modelcontextprotocol/server-github"
      ],
      "env": {
        "GITHUB_PERSONAL_ACCESS_TOKEN": "${GITHUB_TOKEN}"
      }
    }
  }
}
```

**标准格式说明**：
- `mcpServers`: 对象，key 是服务器名称
- 每个服务器包含：
  - `command`: 启动命令
  - `args`: 命令参数（数组）
  - `env`: 环境变量（可选）

### 3. 扩展格式（HTTP/SSE 传输）

如果需要使用 HTTP 或 SSE 传输，可以使用扩展格式：

```json
{
  "mcpServers": {
    "filesystem": {
      "command": "npx",
      "args": ["-y", "@modelcontextprotocol/server-filesystem"]
    },
    "remote_api": {
      "transport": "http",
      "url": "http://localhost:8000/mcp",
      "headers": {
        "Authorization": "Bearer ${API_TOKEN}"
      }
    },
    "sse_service": {
      "transport": "sse",
      "url": "http://localhost:8001/sse"
    }
  }
}
```

**扩展格式说明**：
- 明确指定 `transport`: `"http"` 或 `"sse"`
- 提供 `url` 和可选的 `headers`

## 使用方法

### 1. 准备 MCP 服务器

确保你有可用的 MCP 服务器。例如：

```bash
# 安装官方 filesystem 服务器
npm install -g @modelcontextprotocol/server-filesystem

# 测试运行
npx @modelcontextprotocol/server-filesystem /tmp
```

### 2. 配置服务器

编辑 `configs/mcp_config.json`，添加你的 MCP 服务器配置。

**提示**：可以直接复用 Claude Desktop 的配置文件！

### 3. 运行示例

```bash
cd playground/mcp-example
python main.py
```

## 工具命名规则

MCP 工具会自动添加服务器名称前缀，避免命名冲突：

- 原始工具名：`read_file`
- 注册后名称：`filesystem_read_file`

## 配置选项

### 禁用 MCP

如果暂时不需要 MCP 功能：

**方式 1**：设置 `enabled: false`
```yaml
mcp:
  enabled: false
```

**方式 2**：删除 `mcp` 配置
```yaml
# 不配置 mcp 字段
```

### 使用绝对路径

```yaml
mcp:
  config_file: "/absolute/path/to/mcp_config.json"
```

### 使用不同的配置文件

```yaml
mcp:
  config_file: "mcp_config.dev.json"  # 开发环境
  # config_file: "mcp_config.prod.json"  # 生产环境
```

## 查询 MCP 工具

```python
from evomaster.agent.tools import create_default_registry

# 创建工具注册表
registry = create_default_registry()

# 获取所有 MCP 工具
mcp_tools = registry.get_mcp_tools()
print(f"MCP 工具数量: {len(mcp_tools)}")

# 获取特定服务器的工具
fs_tools = registry.get_tools_by_server("filesystem")
print(f"Filesystem 工具: {[t.name for t in fs_tools]}")

# 获取所有 MCP 服务器名称
servers = registry.get_mcp_server_names()
print(f"MCP 服务器: {servers}")
```

## 兼容性

### 与 Claude Desktop 兼容

`mcp_config.json` 使用标准 MCP 格式，可以直接复用 Claude Desktop 的配置：

1. 找到 Claude Desktop 的配置文件：
   - macOS: `~/Library/Application Support/Claude/claude_desktop_config.json`
   - Windows: `%APPDATA%\Claude\claude_desktop_config.json`

2. 复制 `mcpServers` 部分到 `mcp_config.json`

### 传输方式支持

| 传输方式 | 标准格式 | 扩展格式 | 说明 |
|---------|---------|---------|------|
| stdio | ✅ | ✅ | 标准格式，与 Claude Desktop 兼容 |
| HTTP | ❌ | ✅ | 扩展格式，需要指定 `transport` |
| SSE | ❌ | ✅ | 扩展格式，需要指定 `transport` |

## 注意事项

1. **路径解析**：
   - 相对路径相对于 `config_dir`（即 `configs/` 目录）
   - 绝对路径直接使用

2. **环境变量**：
   - 支持 `${VAR_NAME}` 格式的环境变量替换
   - 例如：`"${GITHUB_TOKEN}"` 会被替换为环境变量的值

3. **错误处理**：
   - MCP 配置文件不存在：记录警告，跳过 MCP 初始化
   - 服务器连接失败：记录错误，继续初始化其他服务器
   - 不会中断整个 Playground 的初始化

4. **日志**：
   - 启用 `DEBUG` 级别日志可以看到详细的 MCP 初始化过程
   - 例如：`logging.basicConfig(level=logging.DEBUG)`

## 故障排除

### 问题 1：找不到配置文件

```
WARNING - MCP config file not found: /path/to/mcp_config.json
```

**解决方案**：
- 检查 `config_file` 路径是否正确
- 确认 `mcp_config.json` 文件存在

### 问题 2：服务器连接失败

```
ERROR - Failed to add MCP server filesystem: ...
```

**解决方案**：
- 检查 MCP 服务器是否已安装
- 验证 `command` 和 `args` 是否正确
- 查看服务器的日志输出（stderr）

### 问题 3：工具未注册

```
MCP tools setup complete: 0 tools from 1 servers
```

**解决方案**：
- 检查 MCP 服务器是否正确实现了 `list_tools` 方法
- 查看服务器日志，确认工具列表返回正常

## 扩展

### 添加新的 MCP 服务器

只需在 `mcp_config.json` 中添加配置即可：

```json
{
  "mcpServers": {
    "existing_server": { ... },
    "new_server": {
      "command": "python",
      "args": ["-m", "my_mcp_server"]
    }
  }
}
```

### 自定义 Playground

```python
from evomaster.core import BasePlayground

class CustomPlayground(BasePlayground):
    def _parse_mcp_servers(self, mcp_config: dict) -> list[dict]:
        # 自定义 MCP 服务器解析逻辑
        servers = super()._parse_mcp_servers(mcp_config)
        # 添加自定义处理
        return servers
```

## 相关文档

- [MCP 协议规范](https://modelcontextprotocol.io/)
- [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk)
- [MCP 官方服务器](https://github.com/modelcontextprotocol/servers)
- [EvoMaster Agent 文档](../../evomaster/agent/README.md)

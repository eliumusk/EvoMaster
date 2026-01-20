# 多智能体系统示例

这个示例展示了如何使用EvoMaster框架实现多智能体系统，通过Planning Agent和Coding Agent协作完成代码任务。

## 功能特性

1. **Agent继承与实例化**：在config.yaml中配置所有Agent的参数（系统提示词、用户提示词、是否支持工具调用等）
2. **提示词format操作**：支持在提示词中使用`{}`占位符，运行时动态填充
3. **Agent上下文管理**：提供重置上下文、添加历史对话、设置用户请求等方法
4. **工具调用**：多个Agent共享同一个执行环境（Session）
5. **灵活的工作流**：用户可以在playground类中自定义Agent实例化和工作流调度

## 文件结构

```
playground/minimal-multi-agent/
├── __init__.py
├── main.py                    # 主入口文件
├── playground.py              # 多智能体Playground实现
├── configs/
│   ├── config.yaml            # 配置文件（包含多个Agent配置）
│   └── prompts/
│       ├── planning_system_prompt.txt    # Planning Agent系统提示词
│       ├── planning_user_prompt.txt      # Planning Agent用户提示词
│       ├── coding_system_prompt.txt      # Coding Agent系统提示词
│       └── coding_user_prompt.txt        # Coding Agent用户提示词
└── workspace/                 # 工作目录
```

## 配置说明

### config.yaml中的多智能体配置

```yaml
agents:
  planning:
    llm: "openai"
    max_turns: 10
    enable_tools: false  # Planning Agent不需要工具调用
    system_prompt_file: "prompts/planning_system_prompt.txt"
    user_prompt_file: "prompts/planning_user_prompt.txt"
  
  coding:
    llm: "openai"
    max_turns: 50
    enable_tools: true  # Coding Agent需要工具调用
    system_prompt_file: "prompts/coding_system_prompt.txt"
    user_prompt_file: "prompts/coding_user_prompt.txt"
```

## 使用方法

### 1. 运行示例

```bash
cd playground/minimal-multi-agent
python main.py
```

### 2. 自定义多智能体系统

#### 步骤1：创建自定义Playground类

继承`BasePlayground`或`MultiAgentPlayground`，实现自己的Agent工作流：

```python
from evomaster.core import BasePlayground
from evomaster.agent import Agent, AgentConfig
from evomaster.agent.context import ContextConfig

class MyMultiAgentPlayground(BasePlayground):
    def setup(self):
        # 创建LLM、Session、Tools（参考playground.py）
        # 创建多个Agent
        self.agent1 = Agent(...)
        self.agent2 = Agent(...)
    
    def run_custom_workflow(self, task):
        # 实现自定义工作流
        result1 = self.agent1.run(task1)
        result2 = self.agent2.run(task2)
        return result
```

#### 步骤2：配置Agent提示词

在`configs/prompts/`目录下创建提示词文件，支持`{}`占位符：

```txt
# my_agent_system_prompt.txt
你是一个{agent_role}智能体。

你的职责是：{responsibilities}
```

#### 步骤3：在config.yaml中配置Agent

```yaml
agents:
  my_agent:
    llm: "openai"
    max_turns: 20
    enable_tools: true
    system_prompt_file: "prompts/my_agent_system_prompt.txt"
    user_prompt_file: "prompts/my_agent_user_prompt.txt"
    prompt_format_kwargs:
      agent_role: "分析"
      responsibilities: "分析数据并生成报告"
```

## Agent基类API

### 加载提示词

```python
# 从文件加载提示词（支持format）
prompt = agent.load_prompt_from_file(
    "prompts/my_prompt.txt",
    format_kwargs={"key": "value"}
)
```

### 上下文管理

```python
# 重置上下文到初始状态
agent.reset_context()

# 添加用户消息
agent.add_user_message("请执行任务X")

# 添加助手消息
agent.add_assistant_message("我已经完成了任务X")

# 添加工具消息
agent.add_tool_message(
    content="工具执行结果",
    tool_call_id="call_123",
    name="execute_bash"
)

# 设置下一次用户请求
agent.set_next_user_request("请继续")

# 获取当前对话
dialog = agent.get_current_dialog()

# 获取对话历史
history = agent.get_conversation_history()
```

## 工作流示例

当前实现的工作流：

1. **Planning Agent**分析任务并制定详细计划
2. **Coding Agent**根据计划执行代码任务

你可以根据需要修改`playground.py`中的`run_multi_agent_task`方法来实现不同的工作流。

## 注意事项

1. 所有Agent共享同一个Session（执行环境），无论是Local模式还是Docker模式
2. 提示词文件路径可以是相对路径（相对于config_dir）或绝对路径
3. 提示词中的`{}`占位符会在加载时或运行时通过`prompt_format_kwargs`填充
4. 如果Agent不需要工具调用，设置`enable_tools: false`

## 扩展建议

- 添加更多类型的Agent（如Review Agent、Test Agent等）
- 实现Agent之间的消息传递机制
- 添加Agent执行结果的验证和反馈机制
- 实现动态Agent调度策略


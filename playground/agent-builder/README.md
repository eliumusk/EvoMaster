# Agent Builder

EvoMaster 元智能体 - 通过学习现有实现自动生成新的领域智能体

## 简介

agent-builder 是一个特殊的 playground，它本身就是一个智能体，能够通过**学习现有 playground 的代码**来自动生成新的 playground 实现。

**核心思想**: "Learn, Don't Template" - 学习而非套用模板

## 核心特性

- 🧠 **智能学习**：读取现有 playground 代码，理解模式
- 🎯 **场景适配**：根据用户需求定制实现
- 🚫 **无硬编码模板**：完全基于代码理解生成
- 📝 **自动定制**：生成针对性的配置和文档
- 🔍 **灵活选择**：自动选择或手动指定参考 playground

## 工作原理

### 传统模板方式 ❌
```
用户输入 → 选择模板 → 替换占位符 → 生成代码
```
**问题**: 模板固定，难以适应变化，维护成本高

### Agent-Builder 方式 ✅
```
用户输入 → 探索现有 playground → 学习代码模式 → 理解并适配 → 生成定制代码
```
**优势**: 灵活智能，自动跟随最佳实践，易于维护

## 目录结构

```
agent-builder/
├── main.py (154 行)           # 主入口（流程编排）
├── cli/                        # CLI 交互模块
│   ├── __init__.py            #   模块导出
│   ├── args.py (62 行)        #   命令行参数解析
│   ├── interactive.py (72)    #   交互式模式
│   └── utils.py (60 行)       #   辅助函数（验证、列表等）
├── core/                       # 核心业务逻辑（符合 EvoMaster 设计模式）
│   ├── __init__.py            #   模块导出
│   ├── playground.py (37)     #   AgentBuilderPlayground（继承 BasePlayground）
│   ├── exp.py (52)            #   自定义 Exp 逻辑（架构示例）
│   └── task.py (117)          #   任务描述构建
├── configs/
│   └── config.yaml            # agent-builder 配置（学习型 system_prompt）
├── workspace/                 # Agent 工作目录
├── logs/                      # 日志目录
├── scenario.yaml.example      # 示例配置文件
└── README.md                  # 本文件
```

**设计理念**：
- **main.py**: 入口简洁，只负责流程编排
- **cli/**: 所有 CLI 交互逻辑，模块化清晰
- **core/**: 符合 EvoMaster 架构模式
  - `playground.py`: 极简实现，继承 BasePlayground（仅 37 行）
  - `exp.py`: 展示何时需要自定义 Exp 逻辑（当前使用 BaseExp）
  - `task.py`: 辅助函数，构建任务描述（在 main.py 调用）

**核心原则**：
- ✅ 直接使用 `BasePlayground.run()`，不添加多余抽象
- ✅ 业务逻辑（构建任务）在调用层处理
- ✅ 子类保持简洁，只在需要时覆盖方法

## 使用方法

### 前置要求

1. 确保已安装 EvoMaster 依赖
2. LLM 配置已在 `configs/config.yaml` 中设置好（默认使用项目配置）
3. 进入 agent-builder 目录：`cd playground/agent-builder`

### 方式 1: 交互式模式（推荐）

最简单的使用方式，通过问答式交互收集信息。

```bash
python main.py --interactive
```

交互示例：
```
🤖 EvoMaster Agent Builder
============================================================

Playground 名称（如 'sentiment-analysis'）: sentiment-analysis
简短描述: 情感分析智能体

详细场景描述（可多行，输入空行结束）:
分析用户评论的情感倾向，包括：
1. 读取评论数据
2. 使用 NLP 模型分析情感
3. 生成可视化报告

高级选项（可选，直接回车使用默认值）:
Session 类型 (local/docker) [local]: local
最大轮数 [50]: 30
参考 playground（可选）: minimal

🚀 开始生成 playground: sentiment-analysis
...
```

### 方式 2: 命令行参数

适合自动化脚本或快速生成。

```bash
# 基础用法
python main.py \
  --name sentiment-analysis \
  --description "情感分析智能体" \
  --scenario "分析用户评论的情感倾向" \
  --session-type local \
  --max-turns 30

# 从文件读取场景描述
python main.py \
  --name data-pipeline \
  --scenario-file scenarios/data_pipeline.txt

# 学习现有 playground
python main.py \
  --name my-agent \
  --scenario "我的自定义任务" \
  --reference minimal
```

**参数说明**:
- `--name`: Playground 名称（必需，使用连字符，如 'sentiment-analysis'）
- `--description`: 简短描述（可选）
- `--scenario`: 场景描述（与 --scenario-file 二选一）
- `--scenario-file`: 场景描述文件路径
- `--session-type`: Session 类型，local 或 docker（默认：local）
- `--max-turns`: 最大轮数（默认：50）
- `--reference`: 参考的 playground 名称（可选）
- `--output-dir`: 输出目录（默认：playground/）

### 方式 3: 配置文件驱动

适合复杂场景或需要版本管理的情况。

创建 `scenario.yaml`：
```yaml
name: "sentiment-analysis"
description: "情感分析智能体"
scenario: |
  分析用户评论的情感倾向，包括：
  1. 读取评论数据
  2. 使用 NLP 模型分析情感
  3. 生成可视化报告

  要求：
  - 支持多种数据格式（CSV, JSON）
  - 提供情感得分和分类
  - 生成可视化图表

session_type: "local"
max_turns: 50
reference: null  # 可选：参考的 playground
```

运行：
```bash
python main.py
```

## 生成的 Playground 结构

agent-builder 会生成以下文件：

```
playground/{name}/
├── __init__.py              # Python 包初始化
├── main.py                  # 主入口文件
├── configs/
│   └── config.yaml          # 配置文件
├── workspace/               # 工作目录
├── logs/                    # 日志目录
└── README.md                # 使用说明
```

### 两种生成模式

#### 1. Minimal 模式（简单场景）

使用 `BasePlayground` 直接运行任务，适合：
- 简单、直接的任务
- 不需要自定义逻辑
- 标准工作流

生成的 `main.py` 结构：
```python
from evomaster.core import BasePlayground

def main():
    task = """..."""
    playground = BasePlayground(config_dir=config_dir)
    result = playground.run(task_description=task)
```

#### 2. Custom 模式（复杂场景）

生成自定义的 `Exp` 和 `Playground` 类，适合：
- 多步骤工作流
- 需要自定义初始化
- 需要特殊的实验逻辑

生成的 `main.py` 结构：
```python
from evomaster.core import BasePlayground, BaseExp

class CustomExp(BaseExp):
    def run(self, task_description, task_id="exp_001"):
        # 自定义实验逻辑
        ...

class CustomPlayground(BasePlayground):
    def _create_exp(self):
        return CustomExp(self.agent, self.config)

def main():
    playground = CustomPlayground(config_dir=config_dir)
    result = playground.run(task_description=task)
```

## 智能学习流程

agent-builder 内部的 Agent 会执行以下步骤：

### Step 1: 探索现有 Playground
- 列出 playground/ 目录下的所有实现
- 了解有哪些可参考的例子

### Step 2: 分析场景并选择参考
- 判断场景复杂度（简单/复杂）
- **简单场景** → 学习 playground/minimal/（直接使用 BasePlayground）
- **复杂场景** → 学习 playground/micro/（自定义 Exp/Playground 类）
- **用户指定** → 学习用户指定的 playground

### Step 3: 学习参考实现
- 读取参考 playground 的 main.py - 理解代码结构
- 读取参考 playground 的 config.yaml - 理解配置格式
- 读取参考 playground 的其他文件 - 理解完整实现
- 使用 think 工具分析和总结学习到的模式

### Step 4: 生成定制化代码
- 基于学习到的模式，**从头编写**新代码
- 根据用户场景定制 system_prompt
- 生成符合规范的配置文件
- 创建详细的 README 文档

### Step 5: 验证和报告
- 检查生成的文件是否完整
- 报告生成结果和使用方法

## 参考 Playground 指南

agent-builder 会从这些现有实现学习：

### playground/minimal/
**适用场景**: 简单、单一任务
**学习要点**:
- 直接使用 BasePlayground
- 简单的任务描述
- 最小化配置
- 适合：数据分析、代码生成、简单自动化

### playground/micro/
**适用场景**: 复杂、多步骤工作流
**学习要点**:
- 自定义 Exp 类
- 自定义 Playground 类
- 多实验编排
- 适合：多 Agent 系统、迭代优化、复杂流程

### playground/skill-creator/
**适用场景**: 工具/技能创建
**学习要点**:
- 专门化的实现
- 结构化输出
- 适合：生成结构化内容、工具创建

## 使用场景示例

### 场景 1: 数据分析

```bash
python main.py \
  --name data-analyzer \
  --scenario "分析 CSV 数据并生成统计报告"
```

生成的 playground 能够：
- 读取 CSV 文件
- 执行数据分析
- 生成统计报告

### 场景 2: 代码重构

```bash
python main.py \
  --name code-refactor \
  --scenario "重构 Python 代码，提高可读性和性能"
```

生成的 playground 能够：
- 分析代码结构
- 提出重构建议
- 执行代码重构

### 场景 3: 多 Agent 协作

```bash
python main.py \
  --name multi-agent-debate \
  --scenario "多个 Agent 辩论技术方案并达成共识" \
  --reference minimal
```

生成的 playground（custom 模式）能够：
- 创建多个 Agent 实例
- 组织辩论流程
- 汇总结论

## 高级用法

### 学习现有 Playground

使用 `--reference` 参数让 agent-builder 学习现有实现：

```bash
python main.py \
  --name my-new-agent \
  --scenario "..." \
  --reference minimal
```

agent-builder 会：
1. 读取 `playground/minimal/` 的代码
2. 分析其结构和模式
3. 在生成新 playground 时借鉴这些模式

### 自定义输出目录

```bash
python main.py \
  --name test-agent \
  --scenario "..." \
  --output-dir experiments/
```

### 使用 Docker Session

```bash
python main.py \
  --name gpu-training \
  --scenario "训练深度学习模型" \
  --session-type docker
```

生成的配置会使用 Docker 环境，适合需要 GPU 或特殊环境的任务。

## 配置说明

### agent-builder 自身配置

位于 `configs/config.yaml`，包含：

- **LLM 配置**: OpenAI (gpt-5) 和 Anthropic (claude-haiku) 配置
- **Agent 配置**: max_turns=50, 上下文管理策略
- **MCP 配置**: 已禁用 (enabled: false)
- **Session 配置**: 本地执行，支持 Docker
- **System Prompt**: 详细的学习型生成指令

### 生成的 Playground 配置

agent-builder 会根据场景自动定制生成的 playground 的配置：

- 选择合适的 max_turns
- 配置合适的 session 类型
- 生成任务特定的 system_prompt

## 常见问题

### Q: agent-builder 如何决定生成简单还是复杂的实现？

A: Agent 会分析场景描述，判断是否需要自定义逻辑：
- **简单场景** → 学习 minimal，直接使用 BasePlayground
- **复杂场景** → 学习 micro，生成自定义 Exp/Playground 类
- **用户可以通过 --reference 手动指定**

### Q: 没有模板，如何保证代码质量？

A: agent-builder 通过以下方式保证质量：
1. **学习最佳实践**：从现有 playground 学习经过验证的代码模式
2. **详细的 system_prompt**：明确的代码规范和生成指导
3. **Think 工具**：Agent 先分析再生成
4. **自适应**：随 EvoMaster 更新自动跟随最佳实践

### Q: 生成的代码可以直接运行吗？

A: 是的，生成的 playground 应该可以直接运行。但可能需要：
1. 安装特定依赖（如特殊的 Python 包）
2. 准备数据文件（如 CSV、JSON）
3. 调整任务描述以匹配实际需求

### Q: 如何修改生成的 playground？

A: 生成后可以直接编辑：
- `main.py`: 修改任务逻辑和实现
- `configs/config.yaml`: 调整 LLM、Agent、Session 配置
- `README.md`: 更新使用文档

### Q: 可以重新生成吗？

A: 可以，但会覆盖现有文件。建议：
1. 先备份现有修改：`cp -r playground/my-agent playground/my-agent.backup`
2. 使用不同的名称生成新版本
3. 手动合并修改

### Q: agent-builder 本身如何工作？

A: agent-builder 是一个 playground，通过 BasePlayground + 学习型 system_prompt 工作：
- **探索**：使用 execute_bash 列出现有 playground
- **学习**：使用 str_replace_editor 读取参考代码
- **分析**：使用 think 工具理解模式
- **生成**：使用 str_replace_editor 创建新文件
- **报告**：使用 finish 工具输出结果

## 开发和扩展

### 添加新的参考 Playground

创建新的 playground 供 agent-builder 学习：

1. 在 `playground/` 下创建新的实现
2. 编写清晰、规范的代码
3. 添加详细注释
4. agent-builder 会自动发现并学习

### 改进学习能力

编辑 `configs/config.yaml` 中的 `system_prompt`：

```yaml
system_prompt: |
  # 添加新的学习指导
  # 调整分析逻辑
  # 支持新的代码模式
```

### 贡献

欢迎贡献：
- 新的参考 playground 实现
- 改进的 system_prompt（提升学习能力）
- Bug 修复
- 文档改进

## 总结

agent-builder 是 EvoMaster 的"元能力"，它展示了：

1. **智能学习**: Agent 从真实代码学习，而非套用模板
2. **自我进化**: 随着 EvoMaster 更新自动跟随最佳实践
3. **场景适配**: 根据需求生成定制化实现
4. **可扩展**: 添加新 playground 即可扩展学习库

**核心优势**：
- ✅ 无需维护硬编码模板
- ✅ 自动学习最新最佳实践
- ✅ 生成高质量、可运行的代码
- ✅ 灵活适应不同场景需求

通过 agent-builder，可以快速启动新的领域智能体项目，加速从想法到实现的过程。

## 参考

- [EvoMaster 主项目文档](../../README.md)
- [BasePlayground API](../../evomaster/core/playground.py)
- [Minimal Playground 示例](../minimal/)
- [Micro Playground 示例](../micro/)


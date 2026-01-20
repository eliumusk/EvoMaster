"""任务描述构建"""

from datetime import datetime
from typing import Dict, Any


def build_task_description(params: Dict[str, Any]) -> str:
    """构建传给 Agent 的任务描述

    Args:
        params: 参数字典

    Returns:
        任务描述字符串
    """
    # 获取当前时间
    generation_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    # 确定参考 playground
    reference = params.get('reference')
    if not reference:
        # 根据场景复杂度自动选择参考
        # 简单场景用 minimal，复杂场景让 Agent 自己判断
        reference = "auto"  # Agent 会自己决定

    task = f"""
你是一个 EvoMaster Playground 生成器。你需要通过学习现有的 playground 实现来生成新的 playground。

## 用户输入信息

**Playground 名称**: {params['name']}
**简短描述**: {params.get('description', '自动生成的 playground')}
**场景描述**:
{params['scenario']}

**配置参数**:
- Session 类型: {params['session_type']}
- 最大轮数: {params['max_turns']}
- 参考 playground: {reference}
- 输出目录: {params.get('output_dir', 'playground/')}
- 生成时间: {generation_time}

## 你的任务

请按照以下步骤完成 playground 的生成：

### 第 1 步：探索现有 playground

首先，列出所有现有的 playground：
```bash
ls -d playground/*/
```

### 第 2 步：分析场景并选择参考

根据用户场景的复杂度，决定参考哪个 playground：
- **简单场景**（单一任务，无复杂逻辑）→ 参考 playground/minimal/
- **复杂场景**（多步骤，需要自定义逻辑）→ 参考 playground/micro/ 或其他

### 第 3 步：学习参考 playground 的实现

读取参考 playground 的关键文件：
1. main.py - 了解代码结构和模式
2. configs/config.yaml - 了解配置格式
3. README.md - 了解文档风格
4. 其他自定义文件（如果有）

使用 think 工具分析这些文件的：
- 代码结构和模式
- 导入语句
- 类定义方式
- 配置格式
- 文档风格

### 第 4 步：生成新的 playground

基于学习到的模式，为用户场景生成代码：

**必需生成的文件**:
1. `playground/{params['name']}/__init__.py`
2. `playground/{params['name']}/main.py`
3. `playground/{params['name']}/configs/config.yaml`
4. `playground/{params['name']}/README.md`

**代码生成要求**:
- 根据学习到的模式编写，不要死板复制
- 根据场景需求定制代码
- 保持代码风格一致
- 添加合适的注释和文档

**特别注意**:
- 类名使用 PascalCase（如：SentimentAnalysis）
- 目录名使用 kebab-case（如：sentiment-analysis）
- config.yaml 中的 system_prompt 必须针对用户场景定制
- system_prompt 使用 YAML 多行格式，内容缩进 2 个空格

### 第 5 步：验证和报告

使用 finish 工具报告生成结果，包括：
- ✅ 生成的文件列表
- 📁 Playground 位置
- 🚀 运行方法
- ⚙️ 配置说明
- 📝 定制建议

## 关键原则

1. **学习而非套用**：理解模式，然后适配
2. **先思考后生成**：使用 think 工具分析
3. **代码从头写**：基于理解生成新代码，不是复制粘贴
4. **针对场景定制**：根据用户需求调整实现
5. **保持质量**：代码清晰、文档完整、可以直接运行

现在开始执行任务！
"""

    return task

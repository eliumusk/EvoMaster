"""Agent Builder Exp - 继承 BaseExp

针对 Agent 生成场景的实验逻辑。

注意：
agent-builder 目前不需要自定义 Exp 逻辑，直接使用 BaseExp 即可。
此文件作为架构示例保留，说明何时需要自定义 Exp。

何时需要自定义 Exp：
1. 需要自定义单次实验的前处理/后处理逻辑
2. 需要特殊的结果验证或评估
3. 需要在实验中添加额外的状态管理

示例（如果需要）：

```python
from evomaster.core import BaseExp

class AgentBuilderExp(BaseExp):
    '''自定义 Exp 实现'''

    def run(self, task_description: str, task_id: str = "exp_001"):
        '''运行单次实验，添加自定义逻辑'''

        # 前处理
        self.logger.info(f"Starting playground generation: {task_id}")

        # 调用基类的 run
        result = super().run(task_description, task_id)

        # 后处理（例如：验证生成的文件）
        self._validate_generated_files(result)

        return result

    def _validate_generated_files(self, result):
        '''验证生成的文件是否完整'''
        # 自定义验证逻辑
        pass
```

在 AgentBuilderPlayground 中使用：

```python
class AgentBuilderPlayground(BasePlayground):
    def _create_exp(self):
        return AgentBuilderExp(self.agent, self.config)
```
"""

# 当前 agent-builder 不需要自定义 Exp，使用 BaseExp 即可
# 如果未来需要，可以在此文件中实现 AgentBuilderExp 类

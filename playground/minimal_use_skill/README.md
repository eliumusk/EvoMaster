# Minimal Use Skill Playground

## 概述

这个 playground 用于测试 EvoMaster 的 Skills 系统集成。

## 任务

测试 Agent 使用 pdf skill 来完成任务：
1. 分析销售数据
2. 计算统计信息
3. 生成 PDF 报告

## 验证目标

- ✓ Agent 能够识别可用的 skills
- ✓ Agent 能够使用 `use_skill` 工具
- ✓ Agent 能够获取 skill 的详细信息
- ✓ Agent 能够使用 Python 库（reportlab）创建 PDF

## 运行方法

```bash
cd /data/zexi/EvoMaster
source /data/conda/ourconda_bashrc
conda activate yzc
python playground/minimal_use_skill/main.py
```

## 期望输出

- 执行日志显示 Agent 的推理过程
- 生成 PDF 文件：`/tmp/minimal_use_skill/sales_report.pdf`
- 任务状态：completed

## Skills 配置

在 `configs/config.yaml` 中启用了 skills：

```yaml
skills:
  enabled: true
  skills_root: "/data/zexi/EvoMaster/evomaster/skills"
```

这将自动加载所有可用的 skills（包括 pdf skill）。

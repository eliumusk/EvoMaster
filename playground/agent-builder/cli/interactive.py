"""交互式模式"""

import sys
from typing import Dict, Any

from .utils import list_available_playgrounds, validate_playground_name


def interactive_mode() -> Dict[str, Any]:
    """交互式生成模式

    Returns:
        用户输入的参数字典
    """
    print("🤖 EvoMaster Agent Builder")
    print("=" * 60)
    print()

    # 收集基本信息
    name = input("Playground 名称（如 'sentiment-analysis'）: ").strip()
    if not name:
        print("❌ 错误：Playground 名称不能为空")
        sys.exit(1)

    # 验证名称格式
    if not validate_playground_name(name):
        print("❌ 错误：名称格式不正确")
        print("   名称只能包含小写字母、数字和连字符")
        print("   例如：sentiment-analysis, data-analyzer, my-agent-2")
        sys.exit(1)

    description = input("简短描述: ").strip()

    print("\n详细场景描述（可多行，输入空行结束）:")
    lines = []
    while True:
        line = input()
        if not line.strip():
            break
        lines.append(line)
    scenario = '\n'.join(lines)

    if not scenario:
        print("❌ 错误：场景描述不能为空")
        sys.exit(1)

    # 高级选项
    print("\n高级选项（可选，直接回车使用默认值）:")
    session_type = input("Session 类型 (local/docker) [local]: ").strip() or "local"
    max_turns_input = input("最大轮数 [50]: ").strip()
    max_turns = int(max_turns_input) if max_turns_input else 50

    # 列出可用的 playground
    print("\n可用的参考 playground（Agent 会学习这些实现）:")
    playgrounds = list_available_playgrounds()
    if playgrounds:
        for pg in playgrounds:
            print(f"  - {pg}")
    else:
        print("  （未找到其他 playground）")

    reference = input("\n参考 playground（可选，留空自动选择）: ").strip() or None

    return {
        'name': name,
        'description': description,
        'scenario': scenario,
        'session_type': session_type,
        'max_turns': max_turns,
        'reference': reference,
        'output_dir': None
    }

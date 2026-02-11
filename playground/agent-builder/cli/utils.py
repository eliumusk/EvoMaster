"""CLI 辅助函数"""

import glob
import re
from pathlib import Path


def list_available_playgrounds() -> list:
    """列出可用的参考 playground

    Returns:
        playground 名称列表
    """
    playgrounds = []
    for pg_path in glob.glob("playground/*/"):
        pg_name = pg_path.split("/")[-2]
        if pg_name not in ["agent-builder"]:  # 排除自己
            playgrounds.append(pg_name)
    return sorted(playgrounds)


def validate_playground_name(name: str) -> bool:
    """验证 playground 名称是否符合规范

    Args:
        name: playground 名称

    Returns:
        是否有效
    """
    # 只允许小写字母、数字和连字符，且不能以连字符开头或结尾
    pattern = r'^[a-z0-9]+(-[a-z0-9]+)*$'
    return bool(re.match(pattern, name))


def print_available_playgrounds():
    """打印可用的 playground 列表（带描述）"""
    print("📚 可用的参考 playground:")
    print()
    playgrounds = list_available_playgrounds()
    if playgrounds:
        for pg in playgrounds:
            pg_path = Path(f"playground/{pg}")
            readme_path = pg_path / "README.md"
            description = ""
            if readme_path.exists():
                # 尝试从 README 读取第一行作为描述
                try:
                    with open(readme_path, 'r', encoding='utf-8') as f:
                        lines = f.readlines()
                        if len(lines) > 2:
                            description = lines[2].strip()
                except Exception:
                    pass
            print(f"  • {pg}")
            if description:
                print(f"    {description}")
            print()
    else:
        print("  （未找到其他 playground）")

#!/usr/bin/env python3
"""
Phase1 批量疾病评分脚本
用法: python run_batch.py --max-workers 4 --limit 100
"""

import argparse
import subprocess
import csv
import json
import time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from typing import Optional

@dataclass
class DiseaseTask:
    name: str
    mondo_id: str
    status: str = "pending"
    result: Optional[dict] = None
    error: Optional[str] = None

def sanitize_folder_name(name: str) -> str:
    """将疾病名称转换为合法的文件夹名"""
    # 替换非法字符
    name = name.replace(" ", "_")
    name = name.replace("/", "_")
    name = name.replace("\\", "_")
    name = name.replace(":", "_")
    name = name.replace("*", "_")
    name = name.replace("?", "_")
    name = name.replace("\"", "_")
    name = name.replace("<", "_")
    name = name.replace(">", "_")
    name = name.replace("|", "_")
    # 限制长度
    return name[:80]

def run_single_disease(disease_name: str, output_dir: Path) -> dict:
    """运行单个疾病评分"""
    folder_name = sanitize_folder_name(disease_name)
    disease_output_dir = output_dir / folder_name

    cmd = [
        "python", "run.py",
        "--agent", "phase1_team",
        "--task", disease_name,
        "--run-dir", str(disease_output_dir)
    ]

    start_time = time.time()
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=6000,  # 10分钟超时
            cwd=Path(__file__).parent.parent.parent
        )
        elapsed = time.time() - start_time

        if result.returncode == 0:
            return {"status": "success", "elapsed": elapsed, "output": result.stdout}
        else:
            return {"status": "failed", "elapsed": elapsed, "error": result.stderr}
    except subprocess.TimeoutExpired:
        return {"status": "timeout", "elapsed": 600, "error": "Task timed out"}
    except Exception as e:
        return {"status": "error", "elapsed": 0, "error": str(e)}

def main():
    parser = argparse.ArgumentParser(description="Run Phase1 batch disease scoring")
    parser.add_argument("--input", default="playground/phase1_team/disease_list.csv",
                        help="Input CSV file with disease list")
    parser.add_argument("--output-dir", default="results/phase1_batch",
                        help="Output directory for results")
    parser.add_argument("--max-workers", type=int, default=4,
                        help="Max concurrent workers")
    parser.add_argument("--limit", type=int, default=None,
                        help="Limit number of diseases to process")
    parser.add_argument("--start-index", type=int, default=0,
                        help="Start index in the disease list")
    args = parser.parse_args()

    # 读取疾病列表
    input_path = Path(args.input)
    if not input_path.exists():
        print(f"Error: Input file not found: {input_path}")
        return

    diseases = []
    with open(input_path, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for i, row in enumerate(reader):
            if args.limit and i >= args.limit:
                break
            if i >= args.start_index:
                diseases.append(DiseaseTask(
                    name=row['name'],
                    mondo_id=row['mondo_id']
                ))

    print(f"Loaded {len(diseases)} diseases to process")

    # 创建输出目录
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    # 进度文件
    progress_file = output_dir / "progress.json"

    completed = 0
    failed = 0

    # 并发执行
    with ThreadPoolExecutor(max_workers=args.max_workers) as executor:
        futures = {}
        for disease in diseases:
            future = executor.submit(run_single_disease, disease.name, output_dir)
            futures[future] = disease

        for future in as_completed(futures):
            disease = futures[future]
            result = future.result()

            # 保存单个结果索引文件到主目录
            folder_name = sanitize_folder_name(disease.name)
            index_file = output_dir / f"{folder_name}.json"
            with open(index_file, 'w', encoding='utf-8') as f:
                json.dump({
                    "disease": disease.name,
                    "mondo_id": disease.mondo_id,
                    "folder": folder_name,
                    "status": result["status"],
                    "elapsed": result.get("elapsed", 0)
                }, f, indent=2, ensure_ascii=False)

            if result["status"] == "success":
                completed += 1
                print(f"✓ [{completed+failed}/{len(diseases)}] {disease.name}")
            else:
                failed += 1
                print(f"✗ [{completed+failed}/{len(diseases)}] {disease.name}: {result.get('error', 'unknown')[:50]}")

            # 更新进度
            with open(progress_file, 'w') as f:
                json.dump({
                    "total": len(diseases),
                    "completed": completed,
                    "failed": failed,
                    "progress": f"{completed+failed}/{len(diseases)}"
                }, f)

    print(f"\n=== 完成 ===")
    print(f"成功: {completed}")
    print(f"失败: {failed}")
    print(f"结果保存在: {output_dir}")

if __name__ == "__main__":
    main()

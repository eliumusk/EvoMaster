#!/usr/bin/env python3
"""
Phase1 批量疾病评分脚本
用法: python run_batch.py --max-workers 4 --limit 100
"""

import argparse
import csv
import json
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

@dataclass
class DiseaseTask:
    name: str
    mondo_id: str
    status: str = "pending"
    result: Optional[dict] = None
    error: Optional[str] = None


TERMINAL_STATUSES = {"success", "failed", "timeout", "error"}
DEFAULT_SKIP_STATUSES = {"success"}


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def atomic_write_json(path: Path, payload: dict) -> None:
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    tmp_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    tmp_path.replace(path)


def task_key(name: str, mondo_id: str) -> str:
    return f"{name}||{mondo_id}"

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
            return {
                "status": "success",
                "elapsed": elapsed,
                "returncode": result.returncode,
                "output": result.stdout,
                "error": result.stderr,
            }
        else:
            return {
                "status": "failed",
                "elapsed": elapsed,
                "returncode": result.returncode,
                "output": result.stdout,
                "error": result.stderr,
            }
    except subprocess.TimeoutExpired:
        return {
            "status": "timeout",
            "elapsed": 600,
            "returncode": None,
            "output": "",
            "error": "Task timed out",
        }
    except Exception as e:
        return {
            "status": "error",
            "elapsed": 0,
            "returncode": None,
            "output": "",
            "error": str(e),
        }


def normalize_status(status: str) -> str:
    if status in TERMINAL_STATUSES or status == "running":
        return status
    return "pending"


def load_csv_tasks(input_path: Path, start_index: int, limit: Optional[int]) -> list[DiseaseTask]:
    tasks: list[DiseaseTask] = []
    with input_path.open("r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for i, row in enumerate(reader):
            if limit is not None and i >= limit:
                break
            if i < start_index:
                continue
            tasks.append(
                DiseaseTask(
                    name=(row.get("name") or "").strip(),
                    mondo_id=(row.get("mondo_id") or "").strip(),
                )
            )
    return [t for t in tasks if t.name]


def load_state(state_file: Path) -> dict:
    if not state_file.exists():
        return {
            "version": 1,
            "created_at": utc_now(),
            "updated_at": utc_now(),
            "config": {},
            "tasks": {},
        }

    try:
        payload = json.loads(state_file.read_text(encoding="utf-8"))
    except Exception:
        backup = state_file.with_suffix(state_file.suffix + ".corrupt")
        state_file.replace(backup)
        print(f"[warn] Corrupted state file moved to: {backup}")
        return {
            "version": 1,
            "created_at": utc_now(),
            "updated_at": utc_now(),
            "config": {},
            "tasks": {},
        }

    if not isinstance(payload, dict):
        return {
            "version": 1,
            "created_at": utc_now(),
            "updated_at": utc_now(),
            "config": {},
            "tasks": {},
        }

    payload.setdefault("version", 1)
    payload.setdefault("created_at", utc_now())
    payload.setdefault("updated_at", utc_now())
    payload.setdefault("config", {})
    payload.setdefault("tasks", {})
    if not isinstance(payload["tasks"], dict):
        payload["tasks"] = {}
    return payload


def build_progress_payload(
    scope_tasks: list[DiseaseTask],
    state_tasks: dict,
    to_run_count: int,
    done_this_run: int,
    success_this_run: int,
    failed_this_run: int,
    skip_statuses: set[str],
) -> dict:
    status_counter = {
        "success": 0,
        "failed": 0,
        "timeout": 0,
        "error": 0,
        "running": 0,
        "pending": 0,
    }

    for task in scope_tasks:
        key = task_key(task.name, task.mondo_id)
        record = state_tasks.get(key)
        status = normalize_status(str(record.get("status"))) if record else "pending"
        status_counter[status] = status_counter.get(status, 0) + 1

    skipped = 0
    for task in scope_tasks:
        key = task_key(task.name, task.mondo_id)
        status = normalize_status(str(state_tasks.get(key, {}).get("status", "pending")))
        if status in skip_statuses:
            skipped += 1

    return {
        "updated_at": utc_now(),
        "scope_total": len(scope_tasks),
        "skip_statuses": sorted(skip_statuses),
        "skipped_by_resume": skipped,
        "to_run_this_time": to_run_count,
        "finished_this_run": done_this_run,
        "success_this_run": success_this_run,
        "failed_this_run": failed_this_run,
        "remaining_this_run": max(0, to_run_count - done_this_run),
        "status_counter_in_scope": status_counter,
    }


def short_error(text: str, max_len: int = 180) -> str:
    content = (text or "").strip().replace("\n", " ").replace("\r", " ")
    if not content:
        return "unknown error"
    if len(content) <= max_len:
        return content
    return content[: max_len - 3] + "..."


def pick_tasks_to_run(
    tasks: list[DiseaseTask],
    state_tasks: dict,
    skip_statuses: set[str],
) -> tuple[list[DiseaseTask], int]:
    pending: list[DiseaseTask] = []
    skipped = 0

    for task in tasks:
        key = task_key(task.name, task.mondo_id)
        record = state_tasks.get(key)
        status = normalize_status(str(record.get("status"))) if record else "pending"

        # "running" means previous run was interrupted; rerun it.
        if status == "running":
            status = "pending"

        if status in skip_statuses:
            skipped += 1
            continue
        pending.append(task)

    return pending, skipped

def main():
    parser = argparse.ArgumentParser(description="Run Phase1 batch disease scoring")
    parser.add_argument("--input", default="playground/phase1_team/disease_list.csv",
                        help="Input CSV file with disease list")
    parser.add_argument("--output-dir", default="results/phase1_batch",
                        help="Output directory for results")
    parser.add_argument(
        "--state-file",
        default="batch_state.json",
        help="Single checkpoint file name under --output-dir",
    )
    parser.add_argument("--max-workers", type=int, default=4,
                        help="Max concurrent workers")
    parser.add_argument("--limit", type=int, default=None,
                        help="Limit number of diseases to process")
    parser.add_argument("--start-index", type=int, default=0,
                        help="Start index in the disease list")
    parser.add_argument(
        "--skip-failed",
        action="store_true",
        help="When resuming, also skip failed/timeout/error tasks",
    )
    parser.add_argument(
        "--reset-state",
        action="store_true",
        help="Ignore existing checkpoint and start fresh for current scope",
    )
    args = parser.parse_args()

    # 读取疾病列表
    input_path = Path(args.input)
    if not input_path.exists():
        print(f"Error: Input file not found: {input_path}")
        return

    diseases = load_csv_tasks(
        input_path=input_path,
        start_index=args.start_index,
        limit=args.limit,
    )
    print(f"Loaded {len(diseases)} diseases in current index window")

    # 创建输出目录
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    # 单状态文件 + 进度文件
    state_file = output_dir / args.state_file
    progress_file = output_dir / "progress.json"

    if args.reset_state and state_file.exists():
        backup = state_file.with_suffix(state_file.suffix + f".reset_{int(time.time())}.bak")
        state_file.replace(backup)
        print(f"[info] Existing state moved to backup: {backup}")

    state = load_state(state_file=state_file)
    state_tasks = state.setdefault("tasks", {})
    state["updated_at"] = utc_now()
    state["config"] = {
        "input": str(input_path),
        "output_dir": str(output_dir),
        "start_index": args.start_index,
        "limit": args.limit,
        "max_workers": args.max_workers,
    }

    skip_statuses = set(DEFAULT_SKIP_STATUSES)
    if args.skip_failed:
        skip_statuses |= {"failed", "timeout", "error"}

    pending_tasks, skipped = pick_tasks_to_run(
        tasks=diseases,
        state_tasks=state_tasks,
        skip_statuses=skip_statuses,
    )

    total_to_run = len(pending_tasks)
    print(
        f"Resume mode: skip {sorted(skip_statuses)} | "
        f"skip={skipped}, pending={total_to_run}, total_scope={len(diseases)}"
    )

    done_this_run = 0
    success_this_run = 0
    failed_this_run = 0

    atomic_write_json(state_file, state)
    atomic_write_json(
        progress_file,
        build_progress_payload(
            scope_tasks=diseases,
            state_tasks=state_tasks,
            to_run_count=total_to_run,
            done_this_run=done_this_run,
            success_this_run=success_this_run,
            failed_this_run=failed_this_run,
            skip_statuses=skip_statuses,
        ),
    )

    if total_to_run == 0:
        print("\n=== 完成 ===")
        print("没有需要运行的新疾病（全部已按当前 resume 规则跳过）")
        print(f"状态文件: {state_file}")
        return

    # 并发执行
    with ThreadPoolExecutor(max_workers=args.max_workers) as executor:
        futures: dict = {}

        for disease in pending_tasks:
            key = task_key(disease.name, disease.mondo_id)
            previous_attempts = int(state_tasks.get(key, {}).get("attempts", 0))
            state_tasks[key] = {
                "name": disease.name,
                "mondo_id": disease.mondo_id,
                "folder": sanitize_folder_name(disease.name),
                "status": "running",
                "attempts": previous_attempts + 1,
                "last_elapsed": float(state_tasks.get(key, {}).get("last_elapsed", 0) or 0),
                "last_error": state_tasks.get(key, {}).get("last_error", ""),
                "last_returncode": state_tasks.get(key, {}).get("last_returncode"),
                "updated_at": utc_now(),
            }
            future = executor.submit(run_single_disease, disease.name, output_dir)
            futures[future] = disease

        state["updated_at"] = utc_now()
        atomic_write_json(state_file, state)

        for future in as_completed(futures):
            disease = futures[future]
            key = task_key(disease.name, disease.mondo_id)

            try:
                result = future.result()
            except Exception as e:
                result = {
                    "status": "error",
                    "elapsed": 0,
                    "returncode": None,
                    "output": "",
                    "error": str(e),
                }

            done_this_run += 1
            status = normalize_status(str(result.get("status")))
            error_text = result.get("error") or ""
            if status == "success":
                success_this_run += 1
            else:
                failed_this_run += 1

            state_tasks[key] = {
                "name": disease.name,
                "mondo_id": disease.mondo_id,
                "folder": sanitize_folder_name(disease.name),
                "status": status,
                "attempts": int(state_tasks.get(key, {}).get("attempts", 1)),
                "last_elapsed": float(result.get("elapsed") or 0),
                "last_error": short_error(error_text, max_len=1000) if status != "success" else "",
                "last_returncode": result.get("returncode"),
                "updated_at": utc_now(),
            }

            if status == "success":
                print(f"✓ [{done_this_run}/{total_to_run}] {disease.name}")
            else:
                print(f"✗ [{done_this_run}/{total_to_run}] {disease.name}: {short_error(error_text)}")

            state["updated_at"] = utc_now()
            atomic_write_json(state_file, state)
            atomic_write_json(
                progress_file,
                build_progress_payload(
                    scope_tasks=diseases,
                    state_tasks=state_tasks,
                    to_run_count=total_to_run,
                    done_this_run=done_this_run,
                    success_this_run=success_this_run,
                    failed_this_run=failed_this_run,
                    skip_statuses=skip_statuses,
                ),
            )

    print(f"\n=== 完成 ===")
    print(f"成功: {success_this_run}")
    print(f"失败: {failed_this_run}")
    print(f"结果保存在: {output_dir}")
    print(f"状态文件: {state_file}")

if __name__ == "__main__":
    main()

# Repository Guidelines

## Project Structure & Module Organization
EvoMaster is an agent system for scientific experiment tasks. Key directories:
- `evomaster/agent`: core agent logic, tools, and sessions.
- `evomaster/env`: environment orchestration (e.g., sandboxing).
- `evomaster/skills`: reusable skill definitions and operator references.
- `configs/`: agent and model configuration files (YAML).
- `examples/`: example prompts/configs for multi-agent usage.
- `playground/`: experimental or demo setups.
- `data/`: datasets or local assets used by examples.
- `run.py`: primary entry point for running agents.

## Build, Test, and Development Commands
- Install dependencies:
  - `pip install -r requirements.txt`
- Run a minimal agent task:
  - `python run.py --agent minimal --task "your task description"`
- Run with a custom config:
  - `python run.py --agent minimal --config configs/agent/minimal/gpt-5-example.yaml --task "your task"`
- Run a task from file:
  - `python run.py --agent minimal --task task.txt`
- Run unit tests (unittest):
  - `python -m unittest evomaster/agent/test_agent_context.py`

## Coding Style & Naming Conventions
- Python code uses 4-space indentation and standard PEP 8 naming.
- Modules/classes follow existing patterns in `evomaster/agent` and `evomaster/env`.
- Tests typically use `test_*.py` names (e.g., `evomaster/agent/test_agent_context.py`).
- No formatter/linter is enforced in the repo; keep changes consistent with nearby code.

## Testing Guidelines
- Tests use Python’s built-in `unittest` framework.
- Place tests near the module they cover (see `evomaster/agent/test_agent_context.py`).
- Prefer clear, isolated tests with descriptive class/method names.

## Commit & Pull Request Guidelines
- Work on branch `dev/1.0`.
- Branch naming: `1.0/your-name/feature-name`.
- Commit format: `[your-name] {commit-message}`.
- Sync before PR:
  - `git fetch origin dev/1.0`
  - `git merge origin/dev/1.0`
  - Merge commit message: `[your-name] Merge dev/1.0`
- PRs should target `dev/1.0` with title format: `[your-name] {feature description}`.

## Security & Configuration Tips
- Keep API keys and credentials out of the repo.
- Prefer config files under `configs/` and local environment variables for secrets.

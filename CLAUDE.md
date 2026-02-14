# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

EvoMaster is a framework for building autonomous scientific research agents. It provides infrastructure for multi-agent collaboration, tool calling (MCP), and skill-based workflows.

## Running the Project

```bash
# Install dependencies
pip install -r requirements.txt

# Or with uv (recommended)
uv sync

# Run a task with minimal agent
python run.py --agent minimal --task "Your task description"

# Use custom config
python run.py --agent minimal --config configs/minimal/config.yaml --task "task"

# Interactive mode
python run.py --agent minimal --interactive

# Batch tasks (serial)
python run.py --agent minimal --task-file tasks.json

# Batch tasks (parallel)
python run.py --agent minimal --task-file tasks.json --parallel
```

## Architecture

### Core Components

- **`evomaster/core/`**: Base classes for Playground and Experiment
  - `BasePlayground`: Workflow lifecycle (init → setup → run → cleanup)
  - `BaseExp`: Experiment execution logic
  - Registry system for playground registration

- **`evomaster/agent/`**: Agent implementation
  - `BaseAgent`: Core agent with LLM, session, tools, and context management
  - `Session`: LocalSession (local execution) or DockerSession (containerized)
  - `Tools`: ToolRegistry and MCPToolManager for MCP integration

- **`evomaster/skills/`**: Skill system
  - `KnowledgeSkill`: Information-only skills (meta_info, full_info)
  - `OperatorSkill`: Executable skills with tool implementation
  - `SkillRegistry`: Skill management

- **`evomaster/utils/`**: LLM abstraction layer supporting OpenAI, Anthropic, Google

### Creating a New Playground

1. Create directory: `playground/<agent_name>/core/`
2. Create `playground.py` with:
```python
from evomaster.core import BasePlayground, register_playground

@register_playground("<agent_name>")
class MyPlayground(BasePlayground):
    def __init__(self, config_dir=None, config_path=None):
        # Default config_dir points to configs/<agent_name>/
        super().__init__(config_dir=config_dir, config_path=config_path)
```

3. Add config file at `configs/<agent_name>/config.yaml`

4. Run with: `python run.py --agent <agent_name> --task "..."`

### Configuration

YAML config in `configs/<agent_name>/config.yaml` with sections:
- `llm`: LLM providers (openai, anthropic, google-genai)
- `agents`: Agent configurations (llm, max_turns, tools, prompts)
- `mcp`: MCP server configuration
- `session`: local or docker execution environment
- `env`: Cluster and scheduler configuration

Environment variables in `.env` are loaded automatically (see `.env.template`).

### Playgrounds

| Playground | Description |
|------------|-------------|
| `minimal` | Basic single-agent |
| `minimal_kaggle` | Kaggle competition automation |
| `minimal_multi_agent` | Planning + Coding agents |
| `minimal_skill_task` | RAG-based Analyze→Search→Summarize |
| `x_master` | 4-phase parallel workflow (Solver→Critic→Rewriter→Selector) |

### Key Files

- `run.py`: Main entry point, handles task parsing and execution
- `evomaster/config.py`: Configuration loading and management
- `evomaster/core/registry.py`: Playground registration decorator `@register_playground`
- `configs/`: YAML configuration files for each playground

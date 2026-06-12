# Claude Chingchangchong

Plan-Execute orchestrator. Claude plans and reviews. DeepSeek executes. Cut costs on bulk code generation by routing mechanical work through DeepSeek ($0.27/M) instead of Claude ($3-15/M).

## Architecture

```
User task
  -> Claude (planner): decompose into plan.json steps
  -> orchestrator.py: run each step
      -> DeepSeek (executor): generate code / edit files / run commands
      -> DeepSeek (validator): check own output
      -> FAIL? -> Claude (reviewer): rewrite instruction -> retry
  -> plan.results.json: per-step outputs + cost summary
```

## Install as Claude Code Plugin

### Option A: Local dev (one-shot, not persistent)

```bash
claude --plugin-dir /path/to/claudechichanchon
```

Skills activate in that session only.

### Option B: Permanent install from local path

Add to `~/.claude/settings.json`:

```json
{
  "extraKnownMarketplaces": {
    "chingchangchong": {
      "source": {
        "source": "directory",
        "path": "/absolute/path/to/claudechichanchon"
      }
    }
  }
}
```

Then in Claude Code:

```
/plugin install claude-chingchangchong@chingchangchong
```

### Option C: Permanent install via GitHub (after pushing)

Add to `~/.claude/settings.json`:

```json
{
  "extraKnownMarketplaces": {
    "chingchangchong": {
      "source": {
        "source": "github",
        "repo": "your-username/claudechichanchon"
      }
    }
  }
}
```

Then:

```
/plugin install claude-chingchangchong@chingchangchong
```

---

Once installed, Claude Code automatically activates the skills:
- Ask Claude to "create a plan.json for [task]" → triggers `claude-chingchangchong` skill
- Ask Claude to "configure chingchangchong" → triggers `claude-chingchangchong-configure` skill

---

## Orchestrator Setup

```bash
# Install Python deps
pip install -r requirements.txt

# Configure API keys
cp .env.example .env
# Edit .env: add ANTHROPIC_API_KEY and DEEPSEEK_API_KEY

# Validate
python orchestrator.py --validate

# Run a plan
python orchestrator.py my_plan.json
```

## Plan Format

Create `plan.json`:

```json
{
  "goal": "What this plan achieves",
  "working_directory": "/absolute/path/to/project",
  "steps": [
    {
      "id": 1,
      "type": "code_generation",
      "instruction": "Write a Python function that...",
      "context": "Relevant context, file contents, constraints",
      "output_file": "src/utils.py",
      "success_criteria": "Valid Python with correct return type",
      "max_retries": 2,
      "escalate_on_fail": true
    },
    {
      "id": 2,
      "type": "bash_command",
      "instruction": "Generate a command to run the test suite with coverage",
      "context": "pytest project, coverage report to terminal",
      "success_criteria": "Valid pytest command with --cov flag"
    }
  ]
}
```

### Step Types

| type | description | `output_file` |
|------|-------------|---------------|
| `code_generation` | DeepSeek writes code to file | required |
| `file_edit` | DeepSeek rewrites existing file | required |
| `bash_command` | DeepSeek generates + executes shell command | not used |
| `analysis` | DeepSeek produces text, not written to disk | not used |

### Step Fields

| field | type | default | description |
|-------|------|---------|-------------|
| `id` | int | — | Step number, execution order |
| `type` | string | — | One of the four types above |
| `instruction` | string | — | What DeepSeek must do — be specific |
| `context` | string | `""` | File contents, prior outputs, constraints |
| `output_file` | string | — | Path relative to `working_directory` |
| `success_criteria` | string | `"Output is valid and complete"` | Pass/fail judge for DeepSeek self-validation |
| `max_retries` | int | `2` | Retries before marking step failed |
| `escalate_on_fail` | bool | `true` | Claude rewrites instruction on failure |

## Environment Variables

**DeepSeek backend (default):**

```env
ANTHROPIC_API_KEY=sk-ant-...
EXECUTOR_BACKEND=deepseek
DEEPSEEK_API_KEY=sk-...
DEEPSEEK_BASE_URL=https://api.deepseek.com
EXECUTOR_MODEL=deepseek-chat
PLANNER_MODEL=claude-sonnet-4-6
REVIEWER_MODEL=claude-sonnet-4-6
```

**Ollama backend (local, free):**

```env
ANTHROPIC_API_KEY=sk-ant-...
EXECUTOR_BACKEND=ollama
OLLAMA_BASE_URL=http://localhost:11434/v1
EXECUTOR_MODEL=llama3.2
PLANNER_MODEL=claude-sonnet-4-6
REVIEWER_MODEL=claude-sonnet-4-6
```

## Ollama Setup

```bash
# Install Ollama from ollama.com, then pull a model
ollama pull llama3.2              # general purpose
ollama pull qwen2.5-coder:7b     # best for code tasks
ollama pull deepseek-coder-v2    # deepseek locally

# Start Ollama (runs on localhost:11434 by default)
ollama serve
```

Then set `EXECUTOR_BACKEND=ollama` and `EXECUTOR_MODEL=<model-name>` in `.env`.

## Cost Model

| Executor | Input $/M | Output $/M |
|----------|-----------|------------|
| claude-sonnet-4-6 (planner/reviewer) | $3.00 | $15.00 |
| deepseek-chat | $0.27 | $1.10 |
| deepseek-reasoner | $0.55 | $2.19 |
| ollama (any local model) | $0.00 | $0.00 |

Total cost printed at end of run. Saved in `plan.results.json`.

## Output

`plan.results.json` contains:

```json
{
  "goal": "...",
  "success": true,
  "total_cost": 0.0023,
  "results": [
    {
      "step_id": 1,
      "status": "success",
      "output": "..."
    }
  ]
}
```

Exit code 0 on full success, 1 if any steps failed.

## Writing Effective Instructions

DeepSeek follows instructions literally. Precision matters:

**Vague (bad):**
> "Add error handling"

**Precise (good):**
> "Wrap the `process_file` function body in try/except. Catch `FileNotFoundError` and `PermissionError`. Log with `logger.error(f'Failed: {e}')` and return `None`."

Always inject needed file contents into `context` — DeepSeek has no file access.

## Claude Code Plugin

This repo is a Claude Code plugin. Claude uses the skills in `skills/` to:
- Create `plan.json` files when you describe a task
- Run the orchestrator
- Review results and handle failures

Skills:
- `claude-chingchangchong` — Plan-Execute workflow
- `claude-chingchangchong-configure` — Setup and configuration

---
name: claude-chingchangchong
description: >
  Plan-Execute orchestrator skill. Use when the user asks to "run a plan", "execute with DeepSeek",
  "use chingchangchong", "delegate to DeepSeek", "create a plan.json", or wants to offload
  bulk code generation / file editing / bash commands to a cheaper model while Claude plans
  and reviews. Activates for multi-step tasks where cost reduction matters.
version: 1.0.0
---

# Claude Chingchangchong — Plan-Execute

Claude plans. DeepSeek executes. Claude reviews on failure.

## How It Works

```
User task
  -> Claude: analyze + produce plan.json
  -> orchestrator.py: run each step via DeepSeek
      -> DeepSeek: execute step (code_generation | file_edit | bash_command)
      -> DeepSeek: self-validate output
      -> FAIL? -> Claude: rewrite instruction -> DeepSeek: retry
  -> Results saved to plan.results.json
```

## Your Role

When this skill activates:
1. **Understand the task** — ask clarifying questions if goal is ambiguous
2. **Create plan.json** — decompose into ordered steps
3. **Run the orchestrator** — `python orchestrator.py plan.json`
4. **Review results** — check `.results.json`, fix any failed steps if needed

## Plan JSON Schema

```json
{
  "goal": "One-sentence description of what this plan achieves",
  "working_directory": "/absolute/path/to/project",
  "steps": [
    {
      "id": 1,
      "type": "code_generation",
      "instruction": "Write a Python function that...",
      "context": "Additional context DeepSeek needs",
      "output_file": "src/utils.py",
      "success_criteria": "Function is syntactically valid Python with proper return type",
      "max_retries": 2,
      "escalate_on_fail": true
    }
  ]
}
```

### Step Types

| type | what happens | needs `output_file`? |
|------|-------------|----------------------|
| `code_generation` | DeepSeek writes code, saved to `output_file` | yes |
| `file_edit` | DeepSeek rewrites file, saved to `output_file` | yes |
| `bash_command` | DeepSeek generates shell command, executed via subprocess | no |
| `analysis` | DeepSeek produces text output, not written to disk | no |

### Step Fields

- **id** (int, required): sequential number, execution order
- **type** (string, required): one of the four types above
- **instruction** (string, required): what DeepSeek must do — be specific
- **context** (string, optional): file contents, prior outputs, constraints
- **output_file** (string, optional): path relative to `working_directory`
- **success_criteria** (string, optional): how to judge success — default: "Output is valid and complete"
- **max_retries** (int, optional): retry attempts on failure — default: 2
- **escalate_on_fail** (bool, optional): Claude rewrites instruction on fail — default: true

## Writing Good Instructions

DeepSeek follows instructions literally. Be precise:

**Bad:** "Add error handling"
**Good:** "Wrap the `process_file` function body in a try/except block. Catch `FileNotFoundError` and `PermissionError`. Log the error with `logger.error(f'Failed: {e}')` and return `None`."

**Bad:** "Fix the bug"
**Good:** "In `src/parser.py` line 42, change `data[key]` to `data.get(key, [])` to handle missing keys without raising KeyError."

## Context Strategy

DeepSeek has no file access. Inject needed context into the `context` field:
- Paste relevant file contents
- Include function signatures and type hints
- List constraints (Python 3.11+, no new dependencies, etc.)
- Reference outputs from prior steps: "Previous step produced: {step_1_output}"

## Running the Orchestrator

```bash
# Setup (first time)
cd /path/to/claudechichanchon
pip install -r requirements.txt
cp .env.example .env
# Edit .env with API keys

# Validate keys
python orchestrator.py --validate

# Run a plan
python orchestrator.py /path/to/your/plan.json
```

Output appears in `/path/to/your/plan.results.json`.

## Cost Model

| Model | Input $/M | Output $/M |
|-------|-----------|------------|
| claude-sonnet-4-6 | $3.00 | $15.00 |
| deepseek-chat | $0.27 | $1.10 |

Route to DeepSeek: mechanical code generation, file edits, bash commands.
Keep Claude for: architecture decisions, complex debugging, ambiguous requirements.

## Example Plan

Task: "Add a health check endpoint to my FastAPI app"

```json
{
  "goal": "Add GET /health endpoint to FastAPI app returning status and uptime",
  "working_directory": "/home/user/myapp",
  "steps": [
    {
      "id": 1,
      "type": "code_generation",
      "instruction": "Write a Python module `health.py` with a FastAPI router. Include: GET /health endpoint returning JSON {\"status\": \"ok\", \"uptime_seconds\": float}. Use `time.time()` minus a module-level `START_TIME = time.time()` for uptime. Import APIRouter from fastapi.",
      "context": "Python 3.11, FastAPI 0.110, no new dependencies",
      "output_file": "health.py",
      "success_criteria": "Valid Python module with FastAPI router and /health GET endpoint"
    },
    {
      "id": 2,
      "type": "file_edit",
      "instruction": "Add `from health import router as health_router` and `app.include_router(health_router)` to main.py. Insert after existing router includes. Do not remove any existing code.",
      "context": "File contents of main.py:\n```python\nfrom fastapi import FastAPI\napp = FastAPI()\n```",
      "output_file": "main.py",
      "success_criteria": "main.py imports health_router and includes it in app"
    }
  ]
}
```

## Failure Handling

When a step fails:
1. DeepSeek validates its own output — catches obvious issues
2. On fail: if `escalate_on_fail: true`, Claude rewrites the instruction (costs ~$0.001)
3. Retry with revised instruction
4. After `max_retries` exhausted: step marked failed, orchestrator continues
5. Exit code 1 if any steps failed

Check `plan.results.json` for per-step outputs and failure reasons.

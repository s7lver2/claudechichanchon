---
name: claude-chingchangchong-configure
description: >
  Configuration skill for Claude Chingchangchong. Use when the user asks to "configure chingchangchong",
  "set up the orchestrator", "add API keys", "install chingchangchong", "validate keys",
  or needs help with the .env file, dependencies, or environment setup for the plan-execute orchestrator.
version: 1.0.0
---

# Claude Chingchangchong — Configure

Setup guide for the Plan-Execute orchestrator.

## Prerequisites

- Python 3.9+
- Anthropic API key (for Claude planner + reviewer)
- One of:
  - DeepSeek API key (cloud executor, cheap)
  - Ollama running locally (free, private, no API key)

## Installation

```bash
cd /path/to/claudechichanchon
pip install -r requirements.txt
```

Dependencies: `anthropic`, `openai`, `python-dotenv`

## Environment Setup

Copy and edit the env file:

```bash
cp .env.example .env
```

Edit `.env` — choose executor backend:

**Option A: DeepSeek (cloud, cheap)**

```env
ANTHROPIC_API_KEY=sk-ant-...
EXECUTOR_BACKEND=deepseek
DEEPSEEK_API_KEY=sk-...
DEEPSEEK_BASE_URL=https://api.deepseek.com  # default
EXECUTOR_MODEL=deepseek-chat                # or deepseek-reasoner
PLANNER_MODEL=claude-sonnet-4-6
REVIEWER_MODEL=claude-sonnet-4-6
```

**Option B: Ollama (local, free, private)**

```env
ANTHROPIC_API_KEY=sk-ant-...
EXECUTOR_BACKEND=ollama
OLLAMA_BASE_URL=http://localhost:11434/v1   # default
EXECUTOR_MODEL=llama3.2                    # any model pulled in Ollama
PLANNER_MODEL=claude-sonnet-4-6
REVIEWER_MODEL=claude-sonnet-4-6
```

### Getting API Keys

- **Anthropic:** console.anthropic.com -> API Keys
- **DeepSeek:** platform.deepseek.com -> API Keys
- **Ollama:** no key needed — install from ollama.com, then `ollama pull llama3.2`

## Validate Configuration

```bash
python orchestrator.py --validate
```

Expected output:
```
Validating API keys...
  [OK] Anthropic — model: claude-sonnet-4-6
  [OK] DeepSeek — model: deepseek-chat
```

Common errors:
- `AuthenticationError` -> key wrong or expired
- `Connection refused` -> DEEPSEEK_BASE_URL wrong

## Model Options

| Variable | DeepSeek | Ollama | Notes |
|----------|----------|--------|-------|
| EXECUTOR_BACKEND | `deepseek` | `ollama` | Select backend |
| EXECUTOR_MODEL | `deepseek-chat` | `llama3.2`, `qwen2.5-coder`, etc. | Any model available in backend |
| PLANNER_MODEL | `claude-sonnet-4-6` | — | Always Claude |
| REVIEWER_MODEL | `claude-sonnet-4-6` | — | Always Claude, only on failure |

### Ollama Model Recommendations

For code tasks, prefer coding-focused models:

```bash
ollama pull qwen2.5-coder:7b    # best code quality small
ollama pull llama3.2             # general purpose
ollama pull deepseek-coder-v2   # deepseek locally
```

## Register as Claude Code Plugin

To use this as a local plugin in Claude Code, add it to your project's settings or install via Claude Code plugin system. The plugin directory contains `.claude-plugin/plugin.json` and `skills/` — Claude Code will auto-discover skills.

For global install, add the plugin path to your Claude Code settings.

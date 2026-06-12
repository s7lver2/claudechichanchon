#!/usr/bin/env python3
"""
Plan-Execute Orchestrator
Claude plans -> Executor (DeepSeek or Ollama) executes -> Claude reviews if needed
"""

import json
import os
import sys
import subprocess
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

from anthropic import Anthropic
from openai import OpenAI

PLANNER_MODEL = os.getenv("PLANNER_MODEL", "claude-sonnet-4-6")
REVIEWER_MODEL = os.getenv("REVIEWER_MODEL", "claude-sonnet-4-6")

EXECUTOR_BACKEND = os.getenv("EXECUTOR_BACKEND", "deepseek")  # deepseek | ollama
_default_model = "llama3.2" if EXECUTOR_BACKEND == "ollama" else "deepseek-chat"
EXECUTOR_MODEL = os.getenv("EXECUTOR_MODEL", _default_model)

if EXECUTOR_BACKEND == "ollama":
    OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434/v1")
    executor = OpenAI(api_key="ollama", base_url=OLLAMA_BASE_URL)
else:
    DEEPSEEK_BASE_URL = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
    executor = OpenAI(api_key=os.getenv("DEEPSEEK_API_KEY"), base_url=DEEPSEEK_BASE_URL)

claude = Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))

# Approximate cost per million tokens (USD). Ollama = free (local).
COSTS = {
    "claude-sonnet-4-6": {"input": 3.0, "output": 15.0},
    "claude-opus-4-6":   {"input": 15.0, "output": 75.0},
    "deepseek-chat":     {"input": 0.27, "output": 1.10},
    "deepseek-reasoner": {"input": 0.55, "output": 2.19},
}

total_cost = 0.0


def estimate_cost(model: str, input_tokens: int, output_tokens: int) -> float:
    if model not in COSTS:
        return 0.0
    rates = COSTS[model]
    return (input_tokens * rates["input"] + output_tokens * rates["output"]) / 1_000_000


def call_executor(instruction: str, context: str) -> tuple[str, int, int]:
    messages = [
        {
            "role": "system",
            "content": (
                "You are a precise code executor. Follow instructions exactly. "
                "Output only what is requested. No explanations unless asked."
            ),
        },
        {
            "role": "user",
            "content": f"Context:\n{context}\n\nInstruction:\n{instruction}",
        },
    ]
    response = executor.chat.completions.create(
        model=EXECUTOR_MODEL,
        messages=messages,
        temperature=0.1,
    )
    content = response.choices[0].message.content
    usage = response.usage
    in_tokens = usage.prompt_tokens if usage else 0
    out_tokens = usage.completion_tokens if usage else 0
    return content, in_tokens, out_tokens


def validate_output(output: str, success_criteria: str, step_type: str) -> tuple[bool, str]:
    """Executor self-validates its own output."""
    prompt = (
        f"Validate if this output meets the success criteria.\n\n"
        f"Output:\n{output[:2000]}\n\n"
        f"Success criteria: {success_criteria}\n"
        f"Step type: {step_type}\n\n"
        f"Reply with exactly:\n"
        f"PASS: <brief reason>\nor\nFAIL: <brief reason>"
    )
    response = executor.chat.completions.create(
        model=EXECUTOR_MODEL,
        messages=[{"role": "user", "content": prompt}],
        temperature=0,
        max_tokens=100,
    )
    result = response.choices[0].message.content.strip()
    passed = result.upper().startswith("PASS")
    return passed, result


def escalate_to_claude(step: dict, failed_output: str, failure_reason: str) -> str:
    """Claude reviews failed step, returns revised instruction."""
    global total_cost

    print(f"  [ESCALATE] Step {step['id']} -> Claude reviewing...")

    prompt = (
        f"A step in an automated plan failed. Provide a corrected instruction for the executor to retry.\n\n"
        f"Original instruction: {step['instruction']}\n"
        f"Context: {step.get('context', '')}\n"
        f"Success criteria: {step.get('success_criteria', '')}\n\n"
        f"Executor output:\n{failed_output[:1000]}\n\n"
        f"Failure reason: {failure_reason}\n\n"
        f"Provide a clearer, more specific instruction the executor can follow exactly. "
        f"Output only the new instruction."
    )

    response = claude.messages.create(
        model=REVIEWER_MODEL,
        max_tokens=500,
        messages=[{"role": "user", "content": prompt}],
    )

    content = response.content[0].text
    cost = estimate_cost(REVIEWER_MODEL, response.usage.input_tokens, response.usage.output_tokens)
    total_cost += cost
    print(f"  [ESCALATE] Claude revised instruction (cost: ${cost:.4f})")

    return content


def strip_code_fences(text: str) -> str:
    lines = text.split("\n")
    cleaned = [l for l in lines if not l.startswith("```")]
    return "\n".join(cleaned).strip()


def execute_step(step: dict, working_dir: str) -> dict:
    global total_cost

    step_id = step["id"]
    step_type = step["type"]
    instruction = step["instruction"]
    context = step.get("context", "")
    output_file = step.get("output_file")
    success_criteria = step.get("success_criteria", "Output is valid and complete")
    max_retries = step.get("max_retries", 2)
    escalate_on_fail = step.get("escalate_on_fail", True)

    print(f"\n[Step {step_id}] {step_type}: {instruction[:70]}...")

    current_instruction = instruction

    for attempt in range(max_retries + 1):
        if attempt > 0:
            print(f"  [Retry {attempt}/{max_retries}]")

        output, in_tokens, out_tokens = call_executor(current_instruction, context)
        cost = estimate_cost(EXECUTOR_MODEL, in_tokens, out_tokens)
        total_cost += cost
        print(f"  [{EXECUTOR_BACKEND}] {in_tokens}in/{out_tokens}out tokens (${cost:.4f})")

        passed, reason = validate_output(output, success_criteria, step_type)

        if passed:
            if step_type == "code_generation" and output_file:
                file_path = Path(working_dir) / output_file
                file_path.parent.mkdir(parents=True, exist_ok=True)
                file_path.write_text(strip_code_fences(output))
                print(f"  [OK] Written -> {output_file}")

            elif step_type == "file_edit" and output_file:
                file_path = Path(working_dir) / output_file
                file_path.parent.mkdir(parents=True, exist_ok=True)
                file_path.write_text(strip_code_fences(output))
                print(f"  [OK] Edited -> {output_file}")

            elif step_type == "bash_command":
                cmd = strip_code_fences(output).strip()
                result = subprocess.run(
                    cmd, shell=True, cwd=working_dir, capture_output=True, text=True
                )
                if result.returncode != 0:
                    print(f"  [WARN] Bash stderr: {result.stderr[:200]}")
                else:
                    print(f"  [OK] Command executed")
                output = result.stdout or output

            else:
                print(f"  [OK] Step complete")

            return {"step_id": step_id, "status": "success", "output": output}

        print(f"  [FAIL] {reason}")

        if attempt < max_retries and escalate_on_fail:
            current_instruction = escalate_to_claude(step, output, reason)

    return {"step_id": step_id, "status": "failed", "output": output, "reason": reason}


def run_plan(plan_path: str):
    plan = json.loads(Path(plan_path).read_text())

    goal = plan["goal"]
    working_dir = plan.get("working_directory", os.getcwd())
    steps = plan["steps"]

    print(f"\n=== PLAN EXECUTE ===")
    print(f"Goal: {goal}")
    print(f"Steps: {len(steps)}")
    print(f"Executor: {EXECUTOR_BACKEND} / {EXECUTOR_MODEL}")
    print(f"Working dir: {working_dir}")
    print("=" * 20)

    results = []
    failed_steps = []

    for step in steps:
        result = execute_step(step, working_dir)
        results.append(result)
        if result["status"] == "failed":
            failed_steps.append(result)

    print(f"\n=== SUMMARY ===")
    print(f"Steps total:  {len(steps)}")
    print(f"Successful:   {len(steps) - len(failed_steps)}")
    print(f"Failed:       {len(failed_steps)}")
    print(f"Total cost:   ${total_cost:.4f}")

    if failed_steps:
        print(f"Failed steps: {[r['step_id'] for r in failed_steps]}")

    results_path = Path(plan_path).with_suffix(".results.json")
    results_path.write_text(
        json.dumps(
            {
                "goal": goal,
                "executor": f"{EXECUTOR_BACKEND}/{EXECUTOR_MODEL}",
                "results": results,
                "total_cost": total_cost,
                "success": len(failed_steps) == 0,
            },
            indent=2,
        )
    )
    print(f"Results saved -> {results_path}")

    if failed_steps:
        sys.exit(1)


def validate_keys():
    print("Validating connections...")
    try:
        claude.messages.create(
            model=REVIEWER_MODEL,
            max_tokens=10,
            messages=[{"role": "user", "content": "hi"}],
        )
        print(f"  [OK] Anthropic — model: {REVIEWER_MODEL}")
    except Exception as e:
        print(f"  [FAIL] Anthropic — {e}")

    try:
        executor.chat.completions.create(
            model=EXECUTOR_MODEL,
            messages=[{"role": "user", "content": "hi"}],
            max_tokens=10,
        )
        print(f"  [OK] {EXECUTOR_BACKEND} — model: {EXECUTOR_MODEL}")
    except Exception as e:
        print(f"  [FAIL] {EXECUTOR_BACKEND} — {e}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python orchestrator.py <plan.json>")
        print("       python orchestrator.py --validate")
        sys.exit(1)
    if sys.argv[1] == "--validate":
        validate_keys()
    else:
        run_plan(sys.argv[1])

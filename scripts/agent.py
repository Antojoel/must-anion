#!/usr/bin/env python3
"""Run an agent role on a task and keep a full record of what it did.

Usage:
  scripts/agent.py run <role> <ID> "<prompt>" [--model MODEL]
  scripts/agent.py index

`run` starts `claude -p --agent <role>` in the task's worktree with that role's allowed tools,
streams its progress, and records the run in docs/agent-runs/<ID>/NN-<role>.{jsonl,md}
(full trace + readable transcript). Records and docs/reviews/INDEX.md are committed on `main`
as bookkeeping, never on the task branch.

Env override (tests): REDWATER_CLAUDE_CMD (default: claude).
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import re
import shlex
import signal
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import task as taskmod  # noqa: E402  (sibling script)


def kill_tree(pid: int) -> None:
    """Kill a process and everything it started (P23: Windows has no process groups/killpg)."""
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)], capture_output=True, check=False)
        return
    with contextlib.suppress(ProcessLookupError):
        os.killpg(pid, signal.SIGKILL)


RUNS = "docs/agent-runs"
INDEX = "docs/reviews/INDEX.md"

_READ_GIT = "Bash(git status:*),Bash(git diff:*),Bash(git log:*),Bash(git show:*)"
ROLE_TOOLS = {
    "planner": "Read,Grep,Glob,Edit(docs/**)",
    "builder": (
        f"Read,Grep,Glob,Edit,Write,{_READ_GIT},Bash(make check),Bash(uv run:*),Bash(uv add:*),"
        "Bash(ls:*),Bash(cat:*),Bash(git add:*),Bash(git commit:*),"
        "Bash(scripts/task.py review {id})"
    ),
    "tester": (
        f"Read,Grep,Glob,Edit(tests/**),Edit(evals/**),{_READ_GIT},Bash(make check),"
        "Bash(uv run pytest:*),Bash(ls:*),Bash(cat:*),Bash(git add:*),Bash(git commit:*)"
    ),
    "reviewer": (
        f"Read,Grep,Glob,Edit(docs/reviews/**),{_READ_GIT},Bash(make check),Bash(uv run pytest:*),"
        "Bash(uv run python:*),Bash(ls:*),Bash(cat:*),"
        "Bash(git add docs/reviews/{id}.md),Bash(git commit:*)"
    ),
}


# ---------- transcript ----------


def short_input(tool: str, data: dict[str, Any], cwd: Path) -> str:
    if "command" in data:
        return str(data["command"]).replace("\n", " ⏎ ")[:160]
    if "file_path" in data:
        path = Path(str(data["file_path"]))
        try:
            return str(path.relative_to(cwd))
        except ValueError:
            return str(path)
    if "pattern" in data:
        return f"{data['pattern']}" + (f" in {data['path']}" if data.get("path") else "")
    return json.dumps(data)[:160]


def parse_events(lines: list[str]) -> dict[str, Any]:
    """Pull model, tool calls, final reply and stats out of a stream-json trace."""
    out: dict[str, Any] = {"model": "?", "calls": [], "result": None, "limited_until": None}
    by_id: dict[str, dict[str, Any]] = {}
    for line in lines:
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        kind = event.get("type")
        if kind == "system" and event.get("subtype") == "init":
            out["model"] = event.get("model", "?")
        elif kind == "assistant":
            for block in event.get("message", {}).get("content", []):
                if block.get("type") == "tool_use":
                    call = {"tool": block.get("name", "?"), "input": block.get("input", {})}
                    call["error"] = False
                    by_id[block.get("id", "")] = call
                    out["calls"].append(call)
        elif kind == "user":
            for block in event.get("message", {}).get("content", []):
                if isinstance(block, dict) and block.get("type") == "tool_result":
                    call = by_id.get(block.get("tool_use_id", ""))
                    if call is not None and block.get("is_error"):
                        call["error"] = True
        elif kind == "result":
            out["result"] = event
        elif kind == "rate_limit_event":
            # The plan's usage limit was hit: the run did nothing; it resets at resetsAt (epoch s).
            info = event.get("rate_limit_info") or {}
            if info.get("status") == "rejected" and info.get("resetsAt"):
                out["limited_until"] = float(info["resetsAt"])
    return out


def render(meta: dict[str, Any], parsed: dict[str, Any], cwd: Path) -> str:
    result = parsed["result"] or {}
    cost = result.get("total_cost_usd")
    duration_s = (result.get("duration_ms") or meta["wall_ms"]) / 1000
    lines = [
        f"# {meta['task']} · run {meta['number']:02d} · {meta['role']}",
        "",
        f"- **When:** {meta['started']}",
        f"- **Model:** {parsed['model']}",
        f"- **Where:** `{meta['where']}`",
        f"- **Duration:** {duration_s:.0f}s · **Turns:** {result.get('num_turns', '?')}"
        + (f" · **Cost:** ${cost:.2f}" if isinstance(cost, (int, float)) else ""),
        f"- **Outcome:** {'error' if result.get('is_error') or meta['exit'] else 'ok'}"
        f" (exit {meta['exit']})",
        f"- **Full trace:** [{meta['number']:02d}-{meta['role']}.jsonl]"
        f"({meta['number']:02d}-{meta['role']}.jsonl)",
        "",
        "## Prompt",
        "",
        *[f"> {line}" for line in meta["prompt"].splitlines()],
        "",
        f"## What the agent did ({len(parsed['calls'])} tool calls)",
        "",
    ]
    for i, call in enumerate(parsed["calls"], 1):
        flag = " — ❌ refused/error" if call["error"] else ""
        lines.append(f"{i}. `{call['tool']}` {short_input(call['tool'], call['input'], cwd)}{flag}")
    lines += ["", "## Final reply", "", str(result.get("result") or "(no final reply)"), ""]
    return "\n".join(lines)


# ---------- index ----------


def build_index(root: Path) -> str:
    reviews = sorted(
        (root / "docs" / "reviews").glob("*.md"),
        key=lambda p: [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", p.stem)],
    )
    rows, total_rounds, total_changes = [], 0, 0
    for review in reviews:
        if review.name in ("README.md", "INDEX.md"):
            continue
        verdicts = taskmod.VERDICT_RE.findall(review.read_text(encoding="utf-8"))
        total_rounds += len(verdicts)
        total_changes += verdicts.count("CHANGES")
        runs_dir = root / RUNS / review.stem
        runs = sorted(runs_dir.glob("*.md")) if runs_dir.exists() else []
        run_links = ", ".join(f"[{r.stem}](../agent-runs/{review.stem}/{r.name})" for r in runs)
        rows.append(
            f"| {review.stem} | {len(verdicts)} | {' → '.join(verdicts) or '-'} "
            f"| [{review.name}]({review.name}) | {run_links or '-'} |"
        )
    return "\n".join(
        [
            "# Review index",
            "",
            "_Generated by `scripts/agent.py index` — do not edit by hand._",
            "",
            f"**{total_rounds} review rounds, {total_changes} sent back with CHANGES**"
            " before merge.",
            "",
            "| Task | Rounds | Verdicts | Review | Agent runs |",
            "|---|---|---|---|---|",
            *rows,
            "",
        ]
    )


def write_index(root: Path) -> Path:
    path = root / INDEX
    path.write_text(build_index(root), encoding="utf-8")
    return path


# ---------- commands ----------


def task_worktree(root: Path, task_id: str) -> Path | None:
    for path, branch in taskmod.worktrees(root):
        if branch.startswith(f"task/{task_id}-"):
            return path
    return None


def commit_on_main(root: Path, paths: list[Path], message: str) -> None:
    if taskmod.git("branch", "--show-current", cwd=root) != taskmod.MAIN:
        print(f"⚠️  main checkout is not on '{taskmod.MAIN}'; records written but not committed.")
        return
    rel = [str(p.relative_to(root)) for p in paths]
    taskmod.git("add", "--", *rel, cwd=root)
    taskmod.git("commit", "-q", "-m", message, "--", *rel, cwd=root)


def cmd_run(args: argparse.Namespace) -> int:
    result = run_agent(
        args.role,
        args.id,
        args.prompt,
        model=args.model,
        timeout_s=args.timeout_min * 60 if args.timeout_min else None,
        budget_usd=args.budget_usd,
    )
    print(f"\n{result['reply']}\n\n📄 {result['record']}")
    return result["exit"]


def run_agent(
    role: str,
    task_id: str,
    prompt: str,
    *,
    model: str | None = None,
    timeout_s: float | None = None,
    budget_usd: float | None = None,
    disallowed: str | None = None,
) -> dict[str, Any]:
    """Run one agent, record it, and return exit, cost, time, reply (used by overnight.py).

    timeout_s: the agent is killed after this long (recorded as exit 124).
    budget_usd: passed to `claude --max-budget-usd`, so one run cannot overspend.
    """
    if role not in ROLE_TOOLS:
        raise taskmod.TaskError(f"Unknown role '{role}'. Roles: {', '.join(ROLE_TOOLS)}")
    root = taskmod.main_root()
    cwd = task_worktree(root, task_id) or root

    run_dir = root / RUNS / task_id
    run_dir.mkdir(parents=True, exist_ok=True)
    number = len(list(run_dir.glob("[0-9][0-9]-*.md"))) + 1
    stem = run_dir / f"{number:02d}-{role}"

    cmd = shlex.split(os.environ.get("REDWATER_CLAUDE_CMD", "claude"))
    cmd += ["-p", "--agent", role, "--output-format", "stream-json", "--verbose"]
    cmd += ["--allowedTools", ROLE_TOOLS[role].format(id=task_id)]
    if model:
        cmd += ["--model", model]
    if budget_usd:
        cmd += ["--max-budget-usd", f"{budget_usd:g}"]
    if disallowed:
        cmd += ["--disallowedTools", disallowed]
    cmd += ["--", prompt]

    started = datetime.now().astimezone()
    print(f"▶ {role} on {task_id} in {cwd}  (record: {stem.relative_to(root)}.md)", flush=True)
    lines: list[str] = []
    t0 = time.perf_counter()
    timed_out = threading.Event()
    with (
        subprocess.Popen(
            cmd,
            cwd=cwd,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            text=True,
            start_new_session=True,  # a timeout kills what the agent started too (review E6 #6)
        ) as proc,
        stem.with_suffix(".jsonl").open("w", encoding="utf-8") as trace,
    ):
        assert proc.stdout is not None
        watchdog = None
        if timeout_s:

            def kill() -> None:
                timed_out.set()
                kill_tree(proc.pid)

            watchdog = threading.Timer(timeout_s, kill)
            watchdog.daemon = True
            watchdog.start()
        for line in proc.stdout:
            trace.write(line)
            lines.append(line)
            for call in parse_events([line])["calls"]:  # live progress
                print(
                    f"   · {call['tool']} {short_input(call['tool'], call['input'], cwd)}",
                    flush=True,
                )
        if watchdog is not None:
            watchdog.cancel()
    exit_code = 124 if timed_out.is_set() else proc.returncode

    meta = {
        "task": task_id,
        "number": number,
        "role": role,
        "started": started.strftime("%Y-%m-%d %H:%M %Z"),
        "where": taskmod.git("branch", "--show-current", cwd=cwd) or str(cwd),
        "wall_ms": (time.perf_counter() - t0) * 1000,
        "exit": exit_code,
        "prompt": prompt,
    }
    if timed_out.is_set():
        meta["prompt"] = f"{prompt}\n\n(killed after the {timeout_s / 60:.0f} min time limit)"
    parsed = parse_events(lines)
    stem.with_suffix(".md").write_text(render(meta, parsed, cwd), encoding="utf-8")
    index = write_index(root)
    commit_on_main(
        root,
        [stem.with_suffix(".md"), stem.with_suffix(".jsonl"), index],
        f"agent-run: {task_id} #{number:02d} {role} (exit {exit_code})",
    )
    result = parsed["result"] or {}
    # No result event (killed, crashed): the real cost is unknown, so count the whole cap it was
    # allowed, never $0, or the night's budget could be overspent (review E6 #1).
    estimated = parsed["result"] is None
    cost = float(budget_usd or 0.0) if estimated else float(result.get("total_cost_usd") or 0.0)
    return {
        "exit": exit_code,
        "timed_out": timed_out.is_set(),
        "cost_usd": cost,
        "cost_estimated": estimated,
        "is_error": estimated or bool(result.get("is_error")) or exit_code != 0,
        "wall_s": round(meta["wall_ms"] / 1000, 1),
        "reply": result.get("result") or "(no final reply)",
        "limited_until": parsed["limited_until"],  # epoch s if the usage limit stopped the run
        "record": str(stem.relative_to(root)) + ".md",
    }


def cmd_index(_: argparse.Namespace) -> int:
    root = taskmod.main_root()
    print(f"✅ wrote {write_index(root).relative_to(root)}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="agent.py", description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("run", help="run an agent role on a task and record it")
    p.add_argument("role")
    p.add_argument("id")
    p.add_argument("prompt")
    p.add_argument("--model")
    p.add_argument("--timeout-min", type=float, help="kill the agent after this many minutes")
    p.add_argument("--budget-usd", type=float, help="claude --max-budget-usd for this run")
    p.set_defaults(func=cmd_run)
    p = sub.add_parser("index", help="regenerate docs/reviews/INDEX.md")
    p.set_defaults(func=cmd_index)
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except taskmod.TaskError as err:
        print(f"❌ {err}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())

"""Generator-critic loop with two Claude Code sessions.

The generator writes code in this working tree and keeps one session across rounds, so it
remembers what it did. The critic is a new read-only session every round. It sees the diff,
the rubric and its own previous verdict, never the generator's reasoning. The loop ends when
the critic approves or after MAX_ROUNDS. The code state after every generator turn is
committed, so `git log` shows the revisions.

Usage (from the starter directory, on a branch that may be committed to):
    python orchestration/generator_critic.py <transcript-dir>
"""

import json
import subprocess
import sys
from pathlib import Path

MAX_ROUNDS = 5
MODEL = "sonnet"
HERE = Path(__file__).parent
RUBRIC = (HERE / "rubric.md").read_text()

TASK = (
    "Implement task 3 (Ingredient scaling) from docs/TASKS.md: "
    "`GET /recipes/{id}/scaled?factor=2` returns the recipe with quantities scaled "
    '(assume ingredients like "200 g flour"). Add tests to test_main.py and run pytest. '
    "Do not commit."
)

GENERATOR_TOOLS = (
    "Read,Grep,Glob,Edit,Write,Bash(pytest:*),Bash(python -m pytest:*),"
    "Bash(git diff:*),Bash(git status:*)"
)
CRITIC_TOOLS = (
    "Read,Grep,Glob,Bash(git diff:*),Bash(git log:*),Bash(pytest:*),"
    "Bash(python -m pytest:*),Bash(python -c:*)"
)


def claude(prompt: str, mode: str, tools: str, *extra: str) -> dict:
    """Run one headless Claude Code turn and return its final result event."""
    out = subprocess.run(
        [
            "claude",
            "-p",
            "--model",
            MODEL,
            "--setting-sources",
            "project",
            "--strict-mcp-config",
            "--permission-mode",
            mode,
            "--allowedTools",
            tools,
            "--output-format",
            "json",
            *extra,
        ],
        input=prompt,
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(out.stdout)


def git(*args: str) -> str:
    return subprocess.run(["git", *args], capture_output=True, text=True, check=True).stdout


def critique(base: str, previous: dict | None) -> dict:
    prompt = (
        "You are the critic in a generator-critic loop. Do not edit any file.\n\n"
        f"The task given to the generator:\n{TASK}\n\n"
        f"Review the change with `git diff {base} -- .` and read main.py and test_main.py. "
        "Run pytest and small `python -c` probes with fastapi.testclient to check real "
        "behavior.\n\n"
        f"{RUBRIC}\n"
    )
    if previous:
        prompt += (
            "\nYour verdict from the previous round, for checking whether each issue "
            f"is now fixed:\n{json.dumps(previous, indent=1)}\n"
        )
    prompt += (
        '\nReply with ONLY a JSON object: {"verdict": "APPROVE" | "REVISE", '
        '"scores": {"correctness": n, "tests": n, "clarity": n}, '
        '"issues": [{"severity": "blocker" | "major" | "minor", "where": "file:line", '
        '"problem": "...", "fix": "..."}]}'
    )
    result = claude(prompt, "default", CRITIC_TOOLS, "--disallowedTools", "Edit,Write,NotebookEdit")
    text = result["result"]
    return json.loads(text[text.index("{") : text.rindex("}") + 1])


def main() -> None:
    out_dir = Path(sys.argv[1])
    out_dir.mkdir(parents=True, exist_ok=True)
    base = git("rev-parse", "HEAD").strip()
    log = []

    gen = claude(TASK, "acceptEdits", GENERATOR_TOOLS)
    session = gen["session_id"]
    for round_no in range(1, MAX_ROUNDS + 1):
        git("add", "-A", ".")
        git("commit", "-q", "--allow-empty", "-m", f"Week 8: scaling, generator round {round_no}")
        sha = git("rev-parse", "--short", "HEAD").strip()
        verdict = critique(base, log[-1]["critic"] if log else None)
        log.append(
            {"round": round_no, "commit": sha, "generator": gen["result"], "critic": verdict}
        )
        (out_dir / "loop.json").write_text(json.dumps(log, indent=1, ensure_ascii=False))
        print(f"round {round_no} ({sha}): {verdict['verdict']} {verdict['scores']}", flush=True)
        if verdict["verdict"] == "APPROVE":
            break
        feedback = (
            "A critic reviewed your change against this rubric:\n\n"
            f"{RUBRIC}\nIts verdict:\n{json.dumps(verdict, indent=1)}\n\n"
            "Fix every blocker and major issue, and the minor ones where you agree. If you "
            "disagree with an issue, say why instead of changing the code. Run pytest. "
            "Do not commit."
        )
        gen = claude(feedback, "acceptEdits", GENERATOR_TOOLS, "--resume", session)


if __name__ == "__main__":
    main()

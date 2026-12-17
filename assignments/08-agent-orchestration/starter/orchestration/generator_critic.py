"""Generator-critic loop with two Claude Code sessions.

The generator writes code in this working tree and keeps one session across rounds, so it
remembers what it did. The critic is a new read-only session every round. It sees the diff,
the rubric and its own previous verdict, never the generator's reasoning. The loop ends when
the critic signs off (see signed_off) or after MAX_ROUNDS. The code state after every
generator turn is committed, so `git log` shows the revisions.

Usage (from the starter directory, on a branch that may be committed to):
    python orchestration/generator_critic.py <transcript-dir>
    # continue an earlier run: same transcript dir, its base commit and generator session
    python orchestration/generator_critic.py <transcript-dir> --resume <session-id> --base <sha>
"""

import argparse
import json
import subprocess
from pathlib import Path

MAX_ROUNDS = 7  # was 5; raised once after round 5, see writeup.md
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


def signed_off(verdict: dict) -> bool:
    """Stop only on APPROVE with no open issues at all.

    The first run stopped on APPROVE alone, which let a round end with known minor issues
    still listed. Requiring an empty list makes the generator fix them or argue them away.
    """
    return verdict["verdict"] == "APPROVE" and not verdict["issues"]


def revise(verdict: dict, session: str) -> dict:
    feedback = (
        "A critic reviewed your change against this rubric:\n\n"
        f"{RUBRIC}\nIts verdict:\n{json.dumps(verdict, indent=1)}\n\n"
        "Fix every blocker and major issue, and the minor ones where you agree. If you "
        "disagree with an issue, say why instead of changing the code. Run pytest. "
        "Do not commit."
    )
    return claude(feedback, "acceptEdits", GENERATOR_TOOLS, "--resume", session)


def last_reply(session: str) -> str:
    """The generator's last message, read from Claude Code's saved session."""
    project = Path.home() / ".claude" / "projects" / str(Path.cwd()).replace("/", "-")
    text = ""
    for line in (project / f"{session}.jsonl").read_text().splitlines():
        event = json.loads(line)
        if event.get("type") == "assistant":
            parts = [b.get("text", "") for b in event["message"]["content"] if b["type"] == "text"]
            text = "\n".join(p for p in parts if p) or text
    return text


def main() -> None:
    args = argparse.ArgumentParser()
    args.add_argument("out_dir", type=Path)
    args.add_argument("--resume", help="generator session id of an earlier run")
    args.add_argument("--base", help="commit the earlier run started from")
    opts = args.parse_args()
    out_dir = opts.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    if opts.resume:
        log = json.loads((out_dir / "loop.json").read_text())
        base, session = opts.base, opts.resume
        if git("status", "--porcelain", "."):
            # The generator already answered the last verdict, but the run stopped before
            # the critic saw it: review that pending change instead of asking for another.
            gen = {"result": last_reply(session)}
        else:
            gen = revise(log[-1]["critic"], session)
        start = log[-1]["round"] + 1
    else:
        log = []
        base = git("rev-parse", "HEAD").strip()
        gen = claude(TASK, "acceptEdits", GENERATOR_TOOLS)
        session = gen["session_id"]
        start = 1

    for round_no in range(start, MAX_ROUNDS + 1):
        git("add", "-A", ".")
        git("commit", "-q", "--allow-empty", "-m", f"Week 8: scaling, generator round {round_no}")
        sha = git("rev-parse", "--short", "HEAD").strip()
        verdict = critique(base, log[-1]["critic"] if log else None)
        log.append(
            {"round": round_no, "commit": sha, "generator": gen["result"], "critic": verdict}
        )
        (out_dir / "loop.json").write_text(json.dumps(log, indent=1, ensure_ascii=False))
        print(f"round {round_no} ({sha}): {verdict['verdict']} {verdict['scores']}", flush=True)
        if signed_off(verdict) or round_no == MAX_ROUNDS:
            break  # never ask for a revision that no critic will review
        gen = revise(verdict, session)


if __name__ == "__main__":
    main()

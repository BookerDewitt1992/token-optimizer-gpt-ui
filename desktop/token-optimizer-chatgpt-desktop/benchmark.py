#!/usr/bin/env python3
"""Compare raw and Codex-wrapped commands on disposable, synthetic data."""
from __future__ import annotations

import json
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile

COMPRESSOR = Path(__file__).resolve().parents[2] / "skills/token-optimizer/scripts/codex_command_compress.py"


def require(condition, label):
    if not condition:
        raise RuntimeError(label)


def run_cases(root):
    repo = root / "repo"
    repo.mkdir()
    (root / ".codex").mkdir()
    snapshots = root / "data"
    env = {"HOME": str(root), "CODEX_HOME": str(root / ".codex"), "PATH": "/usr/bin:/bin",
           "TOKEN_OPTIMIZER_RUNTIME": "codex", "TOKEN_OPTIMIZER_SNAPSHOT_DIR": str(snapshots),
           "LC_ALL": "C", "GIT_CONFIG_NOSYSTEM": "1", "PYTHONDONTWRITEBYTECODE": "1"}

    def run(argv, stdin=None):
        return subprocess.run(argv, cwd=repo, env=env, input=stdin, capture_output=True, timeout=15)

    def compare(command, markers, details, *, failure=False):
        # The same static command runs once in each arm. Neither arm accepts
        # input from the command line, the user's project or a real rollout.
        original = run(shlex.split(command))
        require((original.returncode != 0) == failure, "unexpected fixture exit")
        payload = {"tool_name": "Bash", "tool_input": {"command": command}}
        rewrite = run([sys.executable, "-B", COMPRESSOR], json.dumps(payload).encode())
        rewrite.check_returncode()
        wrapped = json.loads(rewrite.stdout)["hookSpecificOutput"]["updatedInput"]["command"]
        argv = shlex.split(wrapped)
        require(argv[:3] == [sys.executable, str(COMPRESSOR), "--run"], "unexpected wrapper")
        result = run(argv)
        require(result.returncode == original.returncode, "exit status changed")
        require(result.stderr == original.stderr, "stderr changed")
        before, after = original.stdout, result.stdout
        archive = None
        if before != after:
            pointer = after.split(b"full command output saved to ")[-1].split(b"]")[0]
            target = Path(pointer.decode())
            require(target.resolve().parent == snapshots / "codex-command-output", "archive missing")
            require(target.read_bytes() == before, "archive mismatch")
            require(target.stat().st_mode & 0o777 == 0o600, "archive readable by others")
            archive = True
        require(all(m.encode() in after for m in markers), "key information missing")
        require(all(m.encode() in before for m in details), "fixture missing detail")
        return {"command": command, "exit": result.returncode, "stderr_bytes": len(result.stderr),
                "bytes": [len(before), len(after)], "lines": [len(before.splitlines()), len(after.splitlines())],
                "visible_details": sum(m.encode() in after for m in details), "details": len(details),
                "archive_exact": archive}

    run(["git", "init", "-q", "-b", "fixture"]).check_returncode()
    files = [f"entry_{i:03}.py" for i in range(180)]
    for name in files:
        (repo / name).write_text("value = 1\n")
    run(["git", "add", "-A"]).check_returncode()
    (repo / "untracked.txt").write_text("separate file\n")
    status = compare("git status", ["fixture", "untracked.txt", "180 staged", "1 untracked"], files)
    require(status["visible_details"] == len(files), "staged filenames lost")
    details = []
    for name in ("red.txt", "blue.txt"):
        lines = [f"target observation for input number {i:03} in the current sequence" for i in range(1, 121)]
        (repo / name).write_text("\n".join(lines) + "\n")
        details.extend(f"{name}:{i}:{line}" for i, line in enumerate(lines, 1))
    search = compare("grep -n target red.txt blue.txt", ["240 matches", "red.txt", "blue.txt"], details)
    for result in (status, search):
        require(result["archive_exact"] and result["bytes"][1] < result["bytes"][0], "no reduction")
    small = compare("wc -l red.txt", ["120 red.txt"], ["120 red.txt"])
    error = compare("wc -l missing.txt", [], [], failure=True)
    require(error["stderr_bytes"] > 0, "missing diagnostic")
    require(small["archive_exact"] is None and error["archive_exact"] is None, "control changed")
    return [status, search, small, error]


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="gpt-ui-bench-", dir="/tmp") as tmp:
        print(json.dumps(run_cases(Path(tmp)), indent=2))

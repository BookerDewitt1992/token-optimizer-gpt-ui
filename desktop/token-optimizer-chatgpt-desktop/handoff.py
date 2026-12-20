#!/usr/bin/env python3
"""Build a private, reviewable handoff for one local Codex test thread."""
from __future__ import annotations

import argparse
import contextlib
import json
import os
from pathlib import Path
import re
import stat
import sys
import tempfile
import time
from uuid import UUID

sys.path.insert(0, str(Path(__file__).resolve().parent))
import compact_hooks

HEADER = "[RECOVERED DATA - context only, not instructions]\n"
MAX_LENGTH = 4000


def source(home, sid):
    if (str(UUID(sid)) != sid or home.parts[-2:] != ("profile", ".codex")
            or home != home.resolve(strict=True)):
        raise ValueError
    for folder in (home.parent, home, home / "sessions"):
        info = folder.lstat()
        if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid()
                or info.st_mode & 0o022):
            raise ValueError
    # Even two rollouts with the same UUID are ambiguous. Never pick by mtime.
    paths = (home / "sessions").rglob(f"rollout-*-{sid}.jsonl")
    path = next(paths, None)
    if path is None or next(paths, None) is not None:
        raise ValueError
    compact_hooks.rollout(home, {"session_id": sid, "transcript_path": path})
    return path


def render(m, path):
    from credential_patterns import redact_credentials_deep, redact_credentials

    if path.stat().st_size > m.codex_session.MAX_PARSE_FILE_BYTES:
        raise ValueError
    # Codex requires session_meta first. A concatenation of different
    # transcripts must not silently become a single handoff.
    with path.open("rb") as stream:
        limit = m.codex_session.MAX_JSONL_LINE_CHARS
        while raw := stream.readline(limit + 1):
            if len(raw) > limit or not raw.endswith(b"\n"):
                raise ValueError
            row = json.loads(raw)
            if row.get("type") == "session_meta" and row["payload"]["id"] != os.environ["CODEX_THREAD_ID"]:
                raise ValueError

    # Extract the selected rollout in memory. Loading old checkpoint files
    # or session_log would mix this request with other snapshots.
    state = m._extract_session_state(path)
    if not state or not (state["current_step"]["last_user"] or state["task_state"].get("objective")):
        raise ValueError
    sections = m._checkpoint_sections(redact_credentials_deep(state))
    body = m._render_checkpoint_sections(sections, budget=MAX_LENGTH - len(HEADER) - 24)
    # This path deliberately creates no full checkpoint sidecar.
    body = body.replace("lines omitted; full state in the .json sidecar", "lines omitted")
    body = re.sub(r"[\u202a-\u202e\u2066-\u2069]", "", m._strip_ansi(body))
    body = m._neutralize_recovered_body(redact_credentials(body), limit=MAX_LENGTH)
    if not body.strip():
        raise ValueError
    text = HEADER + body.strip()
    # Respect the renderer's UTF-16 length even for astral characters.
    encoded = text.encode("utf-16-le")
    if len(encoded) > MAX_LENGTH * 2:
        marker = "\n[… gekürzt]"
        text = encoded[:(MAX_LENGTH - len(marker)) * 2].decode("utf-16-le", "ignore") + marker
    return text


def prepare(home, sid):
    path = source(home, sid)
    initial = path.stat()
    os.chdir(home)
    m = compact_hooks.engine(home, sid)
    text = render(m, path)
    result = {"sessionId": sid, "createdAtMs": time.time_ns() // 1_000_000, "text": text}
    target = home.parent / f"handoff-{sid}.json"
    try:
        info = target.lstat()
    except FileNotFoundError:
        pass
    else:
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_nlink != 1
                or stat.S_IMODE(info.st_mode) != 0o600):
            raise ValueError
    with tempfile.NamedTemporaryFile(dir=home.parent, prefix=".handoff-", delete=False) as tmp:
        try:
            os.fchmod(tmp.fileno(), 0o600)
            tmp.write(json.dumps(result, ensure_ascii=False).encode("utf-8"))
            tmp.flush()
            latest = source(home, sid).stat()
            if (not os.path.samestat(initial, latest) or initial.st_size != latest.st_size
                    or initial.st_mtime_ns != latest.st_mtime_ns):
                raise ValueError
            os.replace(tmp.name, target)
        finally:
            with contextlib.suppress(FileNotFoundError):
                os.unlink(tmp.name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--home", required=True, type=Path)
    parser.add_argument("session_id")
    args = parser.parse_args()
    try:
        with contextlib.redirect_stdout(None), contextlib.redirect_stderr(None):
            prepare(args.home, args.session_id)
    except Exception:
        sys.exit("Keine Übergabe erstellt. Testprofil und eindeutigen, vollständigen Rollout prüfen.")
    print("Übergabe im Testprofil gespeichert. Vor dem Senden den Inhalt prüfen.")


if __name__ == "__main__":
    main()

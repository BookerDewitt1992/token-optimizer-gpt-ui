#!/usr/bin/env python3
"""Explicit, read-only project tools for selected local Codex test threads."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys
import tempfile

HERE = Path(__file__).resolve().parent
THREAD = re.compile(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}")


def identity(project):
    if (not project.is_absolute() or project.resolve(strict=True) != project
            or project.parts[-3:-1] != ("profile", "projects")
            or not re.fullmatch(r"[^\W_][\w. -]{0,95}", project.name)):
        raise ValueError("Einzelnes Testprojekt unter profile/projects erforderlich")
    for folder in (project.parent.parent, project.parent, project):
        info = folder.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o022:
            raise ValueError("Unzulässiges Testprojekt")
    return f"{info.st_dev}.{info.st_ino}"


def digest(sid):
    return hashlib.sha256(sid.encode("ascii")).hexdigest()


def configuration(script, profile, name, selected):
    if (not name or Path(name).name != name or not script.is_absolute()
            or not 1 <= len(selected) <= 4 or len(set(selected)) != len(selected)
            or not all(THREAD.fullmatch(sid) for sid in selected)):
        raise ValueError("Projekt und eindeutige Freigabe erforderlich")
    project = profile / "projects" / name
    args = ["-I", "-B", str(script), "--project", str(project), "--identity", identity(project),
            *("--allow=" + digest(sid) for sid in selected)]
    return ('[mcp_servers.optimizer_workspace]\ncommand = "/usr/bin/python3"\n'
            'args = ' + json.dumps(args, ensure_ascii=False) + '\n')


def dispatch_for(project, expected, allowed):
    import dashboard
    from workspace_tools import Workspace, TOOLS
    sessions = {}

    def dispatch(method, params):
        if method == "initialize":
            if sessions:
                raise ValueError
            result = dashboard.dispatch(method, params)
            result.update(capabilities={"tools": {}},
                          serverInfo={"name":"optimizer_workspace","version":"1.0.0"})
            return result
        if method == "ping":
            return {}
        if method == "tools/list":
            return {"tools": TOOLS}
        if method != "tools/call":
            raise LookupError
        # The installed Codex app-server supplies threadId as call metadata.
        # Neither the model's arguments nor a default UUID select a workspace.
        meta = params.get("_meta")
        sid = meta.get("threadId") if isinstance(meta, dict) else None
        arguments = params.get("arguments", {})
        name = params.get("name")
        try:
            if (not isinstance(sid, str) or not THREAD.fullmatch(sid) or digest(sid) not in allowed
                    or not isinstance(arguments, dict) or not isinstance(name, str)
                    or name not in {tool["name"] for tool in TOOLS} or identity(project) != expected):
                raise ValueError
            if sid not in sessions:
                sessions[sid] = Workspace(project, sid)
            text = sessions[sid].handle(name, arguments)
            if identity(project) != expected or not isinstance(text, str):
                raise ValueError
            return {"content":[{"type":"text", "text":text}]}
        except (OSError, ValueError, TypeError, RecursionError, OverflowError, KeyError):
            return {"content":[{"type":"text","text":"Projekt, Chat-Freigabe oder Werkzeugparameter prüfen."}],
                    "isError":True}
    return dispatch


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=Path, required=True)
    parser.add_argument("--identity", required=True)
    parser.add_argument("--allow", action="append", required=True)
    args = parser.parse_args()
    if (not 1 <= len(args.allow) <= 4 or len(set(args.allow)) != len(args.allow)
            or any(not re.fullmatch(r"[0-9a-f]{64}", s) for s in args.allow)
            or identity(args.project) != args.identity):
        raise ValueError
    # Core modules must never load workspace configuration, account settings
    # or optimizer caches from the user's HOME when imported by this process.
    os.umask(0o077)
    os.environ.clear()
    sys.path.insert(0, str(HERE))
    with tempfile.TemporaryDirectory(dir="/tmp") as isolated:
        os.chdir(isolated)
        os.environ.update(HOME=isolated, CODEX_HOME=isolated + "/.codex", PATH="/usr/bin:/bin",
                          TOKEN_OPTIMIZER_RUNTIME="codex", LANG="C.UTF-8")
        import dashboard
        dashboard.serve(dispatch_for(args.project, args.identity, set(args.allow)))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError):
        sys.exit("Projektfreigabe nicht verfügbar.")

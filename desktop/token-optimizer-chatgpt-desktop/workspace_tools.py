"""Read-only, explicitly scoped tools for one local Codex thread. Linux only.

The stdio owner supplies both bindings. Tool arguments can never set them.
No subprocesses, shell commands, glob expansion, repository scans or disk cache.
"""
from __future__ import annotations

import ast
from collections import OrderedDict
import hmac
import json
import os
from pathlib import Path
import re
import stat
import sys
import warnings

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "skills/token-optimizer/scripts"))
import build_output_compress
from command_compress_extra import _is_important_line
from credential_patterns import PATTERNS_ONLY
import delta_diff
import structure_map


MAX_INPUT = 128 * 1024
MAX_LINE = 4096
MAX_ARCHIVE = 256 * 1024
MAX_FILES = 8
MAX_REFS = 8
MAX_PAGE = 8192
MAX_PATH = 384

_PATH = {"type": "string", "minLength": 1, "maxLength": MAX_PATH,
         "description": "Relative Textdatei im freigegebenen Projekt."}
_REF = {"type": "string", "pattern": "^[a-f0-9]{32}$"}
_QUERY = {"type": "string", "minLength": 1, "maxLength": 256}
_RANGE = {"start": {"type": "integer", "minimum": 1, "description": "Erste Zeile, ab 1."},
          "limit": {"type": "integer", "minimum": 1, "maximum": 200}}


def _tool(name, description, required, **properties):
    return {"name": name, "description": description,
            "inputSchema": {"type": "object", "required": required, "properties": properties,
                            "additionalProperties": False},
            "annotations": {"readOnlyHint": True, "openWorldHint": False}}


TOOLS = [
    _tool("optimizer_read", "Text lesen. Mit base aus einem bekannten vollständigen Stand derselben "
          "Datei ggf. nur den Diff liefern. Für Ausschnitte start und limit ohne base verwenden.",
          ["path"], path=_PATH, base=_REF, **_RANGE),
    _tool("optimizer_structure", "Struktur mit Zeilennummern für Python, JavaScript oder TypeScript. "
          "Mit optimizer_expand und ref lässt sich der Quelltext gezielt nachlesen.", ["path"], path=_PATH),
    _tool("optimizer_search", "Wörtliche Suche mit Groß-/Kleinschreibung in genannten Dateien. "
          "Für alle Treffer optimizer_expand mit ref und start ab 1 verwenden.",
          ["paths", "query"], paths={"type": "array", "items": _PATH, "uniqueItems": True,
                                     "minItems": 1, "maxItems": MAX_FILES},
          query=_QUERY),
    _tool("optimizer_compact", "Vorhandene Werkzeugausgabe aus genau einer Quelle kürzen, entweder "
          "path zur Textdatei oder text. Führt nie Befehle aus. Das Original bleibt über ref lesbar.",
          [], path=_PATH, text={"type": "string", "maxLength": MAX_INPUT}),
    _tool("optimizer_expand", "Gespeicherten Stand nachlesen. Optionale wörtliche Teilmenge mit query. "
          "Zum Fortsetzen next als start verwenden. Bei einer Suche zählt start die Treffer ab 1.",
          ["ref"], ref=_REF, query=_QUERY, **_RANGE),
]
_SCHEMAS = {t["name"]: t["inputSchema"] for t in TOOLS}
_UNSAFE_NAME = re.compile(
    r"^(?:tokens?|keys?|private|login|oauth|id_ecdsa|id_dsa)(?:[.]|$)|"
    r"(?:^|[._-])(?:auth|credentials?|secrets?|passwords?|passwd|api[_-]?key|private[_-]?key|"
    r"access[_-]?token|cookies?|id_rsa|id_ed25519|netrc|env|keystore|session[s]?)(?:[._-]|$)", re.I)
_ASSIGNMENT = re.compile(
    r"""(?i)(?:api[_-]?key|secret|password|passwd|authorization|access[_-]?token|refresh[_-]?token|"""
    r"""private[_-]?key|client[_-]?secret|\btoken)["']?\s*[:=]\s*\S""")
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\u2028-\u202e\u2066-\u2069]|\r(?!\n)")


def _require(ok):
    if not ok:
        raise ValueError


def _check_text(value):
    # Reject the entire source before slicing, diffing, searching or caching.
    _require(isinstance(value, str) and len(value) <= MAX_INPUT and len(value.encode()) <= MAX_INPUT)
    _require(not _CONTROL.search(value) and all(len(line) <= MAX_LINE for line in value.splitlines()))
    _require(not _ASSIGNMENT.search(value) and not any(p.search(value) for p in PATTERNS_ONLY))


def _version(info):
    return info.st_dev, info.st_ino, info.st_ctime_ns, info.st_size


def _check_query(query):
    _require(isinstance(query, str) and 1 <= len(query) <= 256 and "\n" not in query)
    _check_text(query)


def _page(text, start, limit):
    _require(type(start) is int and start >= 1 and type(limit) is int and 1 <= limit <= 200)
    rows = text.splitlines(keepends=True)
    _require(start <= max(1, len(rows)))
    page = []
    size = 0
    for row in rows[start - 1:start - 1 + limit]:
        if size + len(row) > MAX_PAGE:
            break
        page.append(row)
        size += len(row)
    stop = start + len(page)
    return {"mode": "page" if start != 1 or stop <= len(rows) else "full",
            "start": start, "text": "".join(page), "next": stop if stop <= len(rows) else None}


def _outline(path, source):
    # Use the fork's actual collectors, including for small explicit requests
    # below its automatic replacement threshold. Do not follow imports.
    if structure_map.is_python_file(path):
        # A SyntaxWarning can quote an entire source row on stderr.
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", SyntaxWarning)
            tree = ast.parse(source)
        imports, classes, functions, assignments = structure_map._collect_module_structure(tree)
        symbols = ()
    else:
        _require(structure_map.is_js_ts_file(path))
        imports, classes, functions, symbols = structure_map._collect_js_ts_structure(source)
        assignments = ()
    items = [(node.lineno, node.signature) for node in (*classes, *functions, *symbols)]
    items.extend((method.lineno, "  " + method.signature) for cls in classes for method in cls.methods)
    rows = [*imports, *assignments, *(f"{n} {signature}" for n, signature in sorted(items))]
    shown = []
    used = 0
    for row in rows:
        if used + len(row) + 1 > MAX_PAGE:
            break
        shown.append(row)
        used += len(row) + 1
    return {"mode": "structure", "language": structure_map.detect_structure_language(path),
            "heuristic": structure_map.is_js_ts_file(path), "text": "\n".join(shown),
            "omitted": len(rows) - len(shown)}


def _summary(text):
    # Never let a successful-looking summary silently lose diagnostics.
    # A complete, paged result remains available if a summary is unsuitable.
    rows = text.splitlines()
    if len(rows) >= 25:
        result = build_output_compress.compress("", text)
        important = {line for line in rows if _is_important_line(line)}
        if not result or not important.issubset(result.splitlines()):
            indices = [i for i, line in enumerate(rows)
                       if i < 3 or i >= len(rows) - 3 or line in important]
            result = "\n".join(f"{i+1} {rows[i]}" for i in indices)
        if result and len(result) <= MAX_PAGE and len(result.encode()) < len(text.encode()):
            return {"mode": "summary", "text": result}
    return _page(text, 1, 100)


class Workspace:
    """One explicitly selected source directory, one thread and an in-memory LRU."""

    def __init__(self, root: Path, sid: str):
        try:
            _require(isinstance(sid, str) and re.fullmatch(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}", sid))
            _require(root.is_absolute() and root.resolve(strict=True) == root and len(root.parts) >= 3)
            _require(not any(p.startswith(".") for p in root.parts))
            home = Path.home().resolve()
            codex = Path(os.environ.get("CODEX_HOME", home / ".codex")).resolve()
            _require(not home.is_relative_to(root) and not codex.is_relative_to(root)
                     and not root.is_relative_to(codex))
            self.root = root
            self.identity = root.lstat()
            self._check_root()
        except (OSError, RuntimeError, ValueError, TypeError, AttributeError):
            raise ValueError("Projekt oder Thread nicht freigegeben.") from None
        self._key = hmac.digest(os.urandom(32), sid.encode(), "sha256")
        self._records = OrderedDict()
        self._last_full = None
        self._repeats = 0

    def _check_root(self):
        info = self.root.lstat()
        _require(stat.S_ISDIR(info.st_mode) and self.root.resolve(strict=True) == self.root
                 and os.path.samestat(info, self.identity) and info.st_uid == os.getuid()
                 and not (info.st_mode & 0o022))

    def _file(self, path):
        _require(isinstance(path, str) and 0 < len(path) <= MAX_PATH
                 and not any(c in path for c in ":\\\r\n\t"))
        _check_text(path)
        parts = path.split("/")
        _require(all(part and not part.startswith(".") and not _UNSAFE_NAME.search(part) for part in parts))
        _require(delta_diff.is_delta_eligible(path) or structure_map.is_js_ts_file(path)
                 or Path(path).suffix.lower() == ".log")
        # Walk via directory descriptors. Before opening the leaf, rule out
        # symlinks, device files, sockets and FIFOs. A racing FIFO cannot block.
        flags = os.O_DIRECTORY | os.O_RDONLY | os.O_NOFOLLOW
        folder = os.open(self.root, flags)
        try:
            _require(os.path.samestat(os.fstat(folder), self.identity))
            for part in parts[:-1]:
                child = os.open(part, flags, dir_fd=folder)
                os.close(folder)
                folder = child
                info = os.fstat(folder)
                _require(info.st_dev == self.identity.st_dev and info.st_uid == os.getuid()
                         and not (info.st_mode & 0o022))
            info = os.stat(parts[-1], dir_fd=folder, follow_symlinks=False)
            _require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_uid == os.getuid()
                     and not (info.st_mode & 0o022) and info.st_dev == self.identity.st_dev
                     and info.st_size <= MAX_INPUT)
            fd = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=folder)
            with os.fdopen(fd, "rb") as stream:
                _require(_version(info) == _version(os.fstat(fd)))
                raw = stream.read(MAX_INPUT + 1)
                _require(_version(info) == _version(os.fstat(fd)) and len(raw) == info.st_size)
            target = self.root / path
            _require(target.resolve(strict=True) == target and _version(info) == _version(target.lstat()))
        finally:
            os.close(folder)
        source = raw.decode("utf-8")
        _check_text(source)
        return source

    def _keep(self, origin, text):
        raw = text.encode()
        _require(len(raw) <= MAX_ARCHIVE)
        ref = hmac.digest(self._key, origin.encode() + b"\0" + raw, "sha256")[:16].hex()
        self._records[ref] = (origin, text)
        self._records.move_to_end(ref)
        if len(self._records) > MAX_REFS:
            self._records.popitem(last=False)
        return {"ref": ref, "bytes": len(raw), "lines": len(text.splitlines())}

    def _get(self, ref):
        _require(isinstance(ref, str) and ref in self._records)
        self._records.move_to_end(ref)
        return self._records[ref]

    def _search(self, paths, query):
        _require(isinstance(paths, list) and 1 <= len(paths) <= MAX_FILES and
                 all(isinstance(p, str) for p in paths) and len(set(paths)) == len(paths))
        _check_query(query)
        groups, matches = [], []
        size = 0
        for path in paths:
            start = len(matches) + 1
            for n, row in enumerate(self._file(path).splitlines(), 1):
                if query in row:
                    match = f"{path}:{n}:{row}\n"
                    size += len(match.encode())
                    _require(size <= MAX_ARCHIVE)
                    matches.append(match)
            count = len(matches) - start + 1
            if count:
                # A stable offset for each file makes even the last match
                # directly retrievable. Samples do not replace the full list.
                indices = sorted({start - 1, len(matches) - 1})
                preview = [matches[i].rstrip("\n") for i in indices if len(matches[i]) <= 384]
                groups.append({"path": path, "start": start, "count": count, "sample": preview})
        return {**self._keep("search", "".join(matches)), "mode": "search", "files": groups}

    def _run(self, name, args):
        schema = _SCHEMAS[name]
        _require(type(args) is dict and set(schema["required"]) <= args.keys() <= schema["properties"].keys())
        start, limit = args.get("start", 1), args.get("limit", 100)
        if name == "optimizer_expand":
            ref = args["ref"]
            origin, text = self._get(ref)
            if "query" in args:
                _check_query(args["query"])
                text = "".join(row for row in text.splitlines(keepends=True) if args["query"] in row)
                origin = "filter"
            body = _page(text, start, limit)
            return {**self._keep(origin, text), **body}
        if name == "optimizer_search":
            return self._search(args["paths"], args["query"])
        if name == "optimizer_compact":
            _require(("text" in args) != ("path" in args))
            text = self._file(args["path"]) if "path" in args else args["text"]
            _check_text(text)
            return {**self._keep("output", text), **_summary(text)}
        path = args["path"]
        source = self._file(path)
        if name == "optimizer_structure":
            body = _outline(path, source)
        elif "base" in args:
            _require("start" not in args and "limit" not in args)
            origin, old = self._get(args["base"])
            _require(origin == path)
            # The fork concatenates unified-diff rows. A missing terminal
            # newline can merge a removed line with an added one.
            if source == old:
                return {**self._keep(path, source), "mode": "unchanged"}
            delta = None
            if old.endswith("\n") and source.endswith("\n"):
                delta, _ = delta_diff.compute_delta(old, source, path)
            if delta and len(delta.encode()) < len(source.encode()):
                body = {"mode": "delta", "text": delta}
            else:
                body = _page(source, 1, 100)
        else:
            body = _page(source, start, limit)
        return {**self._keep(path, source), **body}

    def handle(self, name, arguments):
        last, repeats = self._last_full, self._repeats
        self._last_full, self._repeats = None, 0
        try:
            self._check_root()
            result = self._run(name, arguments)
            if name == "optimizer_read" and arguments.keys() == {"path"} and result["mode"] == "full":
                self._last_full = result["ref"]
                self._repeats = min(3, repeats + 1) if self._last_full == last else 1
                if self._repeats == 3:
                    result["hint"] = f"Unverändert. Für Änderungen beim nächsten Lesen base={last} verwenden."
            return json.dumps(result, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        except (ValueError, KeyError, TypeError, OSError, SyntaxError, RuntimeError, OverflowError):
            raise ValueError("Quelle, Verweis oder Argumente ungültig. Auswahl und Dateistand prüfen.") from None

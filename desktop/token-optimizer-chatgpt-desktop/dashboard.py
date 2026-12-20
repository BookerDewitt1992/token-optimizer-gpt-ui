#!/usr/bin/env python3
"""Read-only local MCP App for the Codex dashboard. Run with python3 -I -B."""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import stat
import sys
from contextlib import ExitStack
from pathlib import Path

SKILL = Path(__file__).resolve().parents[2] / "skills" / "token-optimizer"
sys.path.insert(0, str(SKILL / "scripts"))
import dashboard_assets
from credential_patterns import PATTERNS_ONLY

URI = "ui://token-optimizer/dashboard-v1"
MIME = "text/html;profile=mcp-app"
OPEN = "optimizer_dashboard"
DATA = "optimizer_dashboard_data"
MARKER = "window.__TOKEN_DATA__ = null;"
MAX_REPORT = 16 * 1024 * 1024
MAX_LINE = 1024 * 1024


def _replace_section(html, begin, end, replacement):
    """Match exactly one section. Fail closed if a newer template has moved it."""
    if html.count(begin) != 1:
        raise ValueError("Unbekannte Dashboard-Vorlage")
    first = html.index(begin)
    last = html.index(end, first + len(begin))
    return html[:first] + replacement + html[last:]


def _template():
    assets = SKILL / "assets"
    html = dashboard_assets.inline((assets / "dashboard.html").read_text("utf-8"), assets)
    if "/*@include" in html or html.count(MARKER) != 1:
        raise ValueError("Unvollständige Dashboard-Vorlage")
    # Keep the 11 views and upstream readonly actions. Never probe a localhost
    # daemon in a host iframe or fetch public counters and fonts on page load.
    html = re.sub(r'<link [^>]+>\n', '', html)
    html = _replace_section(html, '<span class="footer-byline">', '\n    </div>\n  </main>',
                            '<span class="footer-byline">Built by Alex Greenshpun</span>')
    html = _replace_section(html, "'This is a render error,", "'Other tabs still work",
                            "'This tab could not be displayed. ' +\n            ")
    html = _replace_section(html, '/* ========== SAMPLE DATA', '/* ========== INIT', '')
    html = _replace_section(html, 'viewSourceEl.textContent = (isUrl', ' + ctxSource;',
                            "viewSourceEl.textContent = 'Local Codex snapshot. Read-only.'")
    html = _replace_section(html, "(window.location.protocol === 'file:' ?", """'<span id="to-regen-msg""",
                            "' Local snapshot. ' +\n            ")
    html = html.replace("; Regenerate will not refresh it.", ".")
    # Preserve the file-mode command preview. Omit the live write paths and
    # session JSONL loader entirely. Only already embedded turns can expand.
    html = _replace_section(html, "        if (row) row.style.opacity = '0.5';",
                            "    el.querySelectorAll('[data-manage-cmd]')", "      });\n    });\n")
    html = _replace_section(html, "        if (isServed) {", "          // File mode:", "        {\n")
    html = _replace_section(html, " else if (window.__TOKEN_API_LIVE === true && sessionPath) {",
                            "\n        }\n        return;", "")
    html = html.replace("window.__TOKEN_API_LIVE", "false")
    html = _replace_section(html, '  function startApp() {', '</body>',
                            """  window.__TOKEN_LOAD_HISTORY = function(choice, message) {
    if (message) message.textContent = 'Only the period in this snapshot is available.';
  };
  DB.init(data);
});
</script>
""")
    # Inline event attributes do not work under a strict script policy.
    html = re.sub(r'<button class="date-nav-btn" onclick="window\.__TOKEN_LOAD_HISTORY[^"]+">Load full history</button>', '', html)
    html = _replace_section(html, """'<button class="date-nav-btn" id="load-full-history">""", """'<span id="history-load-message" """, '')
    html = _replace_section(html, "      document.getElementById('load-full-history').addEventListener", '      var picker =', '')
    html = re.sub(r'href="#" onclick="document\.querySelector[^"]+"', 'href="#manage"', html)
    html = re.sub(r' onchange="window\.__pricingTierChanged[^"]+"', ' disabled', html)
    # Keep prompts and local command lines out of host logs even when the
    # sandbox denies clipboard access. Offer selection in the UI instead.
    html = _replace_section(html, "  function copyHookCmd(cmd) {", "  function _updateManageBanner()",
                            """  function copyHookCmd(cmd) {
    showCmdToast({title: 'Command preview', cmd: cmd});
  }
""")
    html = _replace_section(html, "  function fallbackModal(text, btn) {", "  function flashModal(btn)",
                            """  function fallbackModal(text, btn) {
    document.getElementById('prompt-modal-text').select();
    btn.textContent = 'Text selected. Press Ctrl+C';
    setTimeout(function() { btn.textContent = 'Copy to Clipboard'; }, 3000);
  }
""")
    html = html.replace("if (tgt.matches('[data-cmd-toast-copy]') && opts.cmd) {",
                        """if (tgt.matches('[data-cmd-toast-copy]') && opts.cmd) {
      if (!navigator.clipboard?.writeText) tgt.textContent = 'Select the command above and press Ctrl+C';""")
    html = html.replace(" + ' render failed', err, 'data keys:', keys", " + ' render failed'")
    return html


def _restrict(html, *, external_scripts=False):
    # Hash only scripts from the trusted, fixed template. Report data never
    # enters this code path. The file adapter can move scripts to own resources.
    blocks = re.findall(r"<script>(.*?)</script>", html, re.S)
    if len(blocks) != 3:
        raise ValueError("Unbekannte Skriptstruktur")
    hashes = [base64.b64encode(hashlib.sha256(code.encode()).digest()).decode() for code in blocks]
    allowed = ("'self' " if external_scripts else "") + " ".join(f"'sha256-{h}'" for h in hashes)
    policy = (f"default-src 'none'; script-src {allowed}; style-src 'unsafe-inline'; "
              "img-src data:; connect-src 'none'; base-uri 'none'; form-action 'none'")
    html = _replace_section(html, '<meta http-equiv="Content-Security-Policy"', '\n',
                            f'<meta http-equiv="Content-Security-Policy" content="{policy}">')
    if re.search(r'https?://|\bfetch\s*\(|__TOKEN_API_|\son\w+=["\']|<script\s|@import\b|console\.log\(', html, re.I):
        raise ValueError("Unbekannte Abhängigkeit im Dashboard")
    return html


def offline_html():
    """Trusted offline view with one inert data assignment for the local adapter."""
    return _restrict(_template(), external_scripts=True)


# The host may preload static resources. No report is requested until the user
# chooses to display it. Only protocol metadata and an empty tool call leave the UI.
_WELCOME = """
<section id="to-start" lang="de" style="max-width:38rem;margin:10vh auto;padding:2rem">
  <small style="letter-spacing:.14em;color:var(--c-accent-cyan)">TOKEN OPTIMIZER</small>
  <h1 style="line-height:1.15;margin:1rem 0">Codex-Dashboard</h1>
  <p>Öffne den letzten lokalen Bericht für alle erfassten Codex-Sitzungen.
  Er kann Projektpfade, Sitzungsnamen und Auszüge aus Audits enthalten.</p>
  <button type="button" class="apply-btn" id="to-open-dashboard" style="margin:1rem 0" disabled>Lokalen Bericht anzeigen</button>
  <p role="status" id="to-dashboard-note">Verbindung mit der Desktop-App wird hergestellt …</p>
</section>
<style>body:has(#to-start) > :is(.layout, #theme-toggle) {display:none}</style>
"""

_BRIDGE = """
  const openButton = document.getElementById('to-open-dashboard');
  const note = document.getElementById('to-dashboard-note');
  let nextId = 0, hostOrigin = null;
  function request(method, params) {
    return new Promise((resolve, reject) => {
      const id = ++nextId;
      const timer = setTimeout(() => { cleanup(); reject(); }, 15000);
      function cleanup() {
        clearTimeout(timer);
        window.removeEventListener('message', receive);
      }
      function receive(event) {
        const response = event.data;
        if (event.source !== parent || (hostOrigin !== null && event.origin !== hostOrigin)
            || response?.jsonrpc !== '2.0' || response.id !== id || response.method) return;
        cleanup();
        if (!response.result || response.error) return reject();
        hostOrigin = event.origin;
        resolve(response.result);
      }
      window.addEventListener('message', receive);
      parent.postMessage({jsonrpc:'2.0', id, method, params}, hostOrigin && hostOrigin !== 'null' ? hostOrigin : '*');
    });
  }
  async function connect() {
    try {
      if (window === parent) throw Error();
      await request('ui/initialize', {
        appInfo: {name:'token-optimizer',version:'1.0.0'},
        appCapabilities:{}, protocolVersion:'2026-01-26'
      });
      parent.postMessage({jsonrpc:'2.0', method:'ui/notifications/initialized', params:{}},
                         hostOrigin && hostOrigin !== 'null' ? hostOrigin : '*');
      openButton.disabled = false;
      note.textContent = 'Nur Anzeige. Es wird keine Modellanfrage gestartet.';
    } catch {
      note.textContent = 'Die Verbindung zur MCP-App ist fehlgeschlagen. Öffne den Tab erneut.';
    }
  }
  connect();
  openButton.addEventListener('click', async () => {
    openButton.disabled = true;
    note.textContent = 'Bericht wird geladen …';
    try {
      const response = await request('tools/call', {name:'optimizer_dashboard_data',arguments:{}});
      const report = response._meta?.dashboard;
      if (response.isError || report?.runtime !== 'codex' || !report.snapshot?.components) throw Error();
      window.__TOKEN_DATA__ = report;
      displayDashboard();
      document.getElementById('to-start').remove();
    } catch {
      openButton.disabled = false;
      note.textContent = 'Kein lesbarer lokaler Codex-Bericht. Erzeuge oder prüfe den Bericht und versuche es erneut.';
    }
  });
  function displayDashboard() {
"""


def resource_html():
    """MCP Apps UI, safe to preload. No access to HOME or report files here."""
    html = _template().replace('<body>', '<body>' + _WELCOME)
    html = html.replace("  var data = window.__TOKEN_DATA__;", _BRIDGE + "  var data = window.__TOKEN_DATA__;")
    html = html.replace("  DB.init(data);\n});", "  DB.init(data);\n  }\n});")
    if html.count(_BRIDGE) != 1 or html.count(_WELCOME) != 1:
        raise ValueError("Unbekannter Dashboard-Start")
    return _restrict(html)


def _check_json(pairs):
    result = {}
    for key, value in pairs:
        if key in result or key == "__proto__" or key.lower() in (
                "password", "private_key", "api_key", "auth_token", "access_token",
                "refresh_token", "client_secret", "authorization", "cookie"):
            raise ValueError("Ungültiges JSON")
        result[key] = value
    return result


def extract_report(html):
    """Only decode the single-line assignment written by _measure/dashboard.py."""
    matches = re.findall(r"^window\.__TOKEN_DATA__ = (.*);\r?$", html, re.M)
    if len(matches) != 1:
        raise ValueError("Bericht fehlt oder ist mehrdeutig")
    data = json.loads(matches[0], object_pairs_hook=_check_json)
    if not isinstance(data, dict) or data.get("runtime") != "codex":
        raise ValueError("Kein Codex-Bericht")
    snapshot = data.get("snapshot")
    if not isinstance(snapshot, dict) or not all(isinstance(snapshot.get(k), dict) for k in ("totals", "components")):
        raise ValueError("Unvollständiger Bericht")
    # Scan decoded values too, so JSON escaping cannot hide a known credential.
    text = json.dumps(data, ensure_ascii=False, allow_nan=False)
    if any(pattern.search(text) for pattern in PATTERNS_ONLY):
        raise ValueError("Vertraulicher Bericht")
    return data


def read_report():
    """Read the fixed upstream mirror only. No path parameter over MCP."""
    root = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
    if not root.is_absolute():
        raise ValueError("Ungültiges Codex-Verzeichnis")
    with ExitStack() as stack:
        parent = None
        for part in (root, "_backups", "token-optimizer"):
            parent = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
            stack.callback(os.close, parent)
        fd = os.open("dashboard.html", os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW, dir_fd=parent)
        with os.fdopen(fd, "rb") as file:
            st = os.fstat(fd)
            if (not stat.S_ISREG(st.st_mode) or st.st_uid != os.getuid() or st.st_nlink != 1
                    or st.st_mode & 0o022 or st.st_size > MAX_REPORT):
                raise ValueError("Unzulässige Berichtsdatei")
            raw = file.read(MAX_REPORT + 1)
            if len(raw) != st.st_size:
                raise ValueError("Bericht wurde geändert")
    return extract_report(raw.decode("utf-8"))


def _tool(name, title):
    meta = {"ui": {"visibility": ["app"]}}
    if name == OPEN:
        meta["ui"]["resourceUri"] = URI
        meta["openai/ui"] = {"entrypoints": [{"type": "global"}, {"type": "thread"}]}
    return {
        "name": name, "title": title,
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
        "annotations": {"readOnlyHint": True, "openWorldHint": False, "destructiveHint": False},
        "_meta": meta,
    }


def dispatch(method, params):
    if method == "initialize":
        requested = params.get("protocolVersion")
        versions = ("2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25")
        return {"protocolVersion": requested if requested in versions else versions[-1],
                "capabilities": {"tools": {}, "resources": {}},
                "serverInfo": {"name": "token-optimizer", "version": "1.0.0"}}
    if method == "ping":
        return {}
    if method == "tools/list":
        return {"tools": [_tool(OPEN, "Token Optimizer"), _tool(DATA, "Lokalen Codex-Bericht lesen")]}
    if method == "resources/list":
        return {"resources": [{"uri": URI, "name": "Token Optimizer", "mimeType": MIME}]}
    if method == "resources/templates/list":
        return {"resourceTemplates": []}
    if method == "resources/read":
        if params.get("uri") != URI:
            raise ValueError
        return {"contents": [{"uri": URI, "mimeType": MIME, "text": resource_html(),
                              "_meta": {"ui": {"csp": {"connectDomains": [], "resourceDomains": []}}}}]}
    if method == "tools/call":
        if params.get("arguments", {}) != {} or params.get("name") not in (OPEN, DATA):
            raise ValueError
        if params["name"] == OPEN:
            return {"content": []}
        try:
            return {"content": [], "_meta": {"dashboard": read_report()}}
        except (OSError, ValueError, RecursionError):
            return {"content": [], "isError": True}
    raise LookupError


def serve(dispatcher=dispatch):
    """One bounded JSON-RPC request per line. Never echo invalid inputs or local paths."""
    stream = sys.stdin.buffer
    while line := stream.readline(MAX_LINE + 1):
        message_id = None
        try:
            if len(line) > MAX_LINE:
                while line and not line.endswith(b"\n"):
                    line = stream.readline(MAX_LINE + 1)
                raise ValueError
            request = json.loads(line, object_pairs_hook=_check_json)
            if not isinstance(request, dict) or request.get("jsonrpc") != "2.0" or not isinstance(request.get("method"), str):
                raise ValueError
            if "id" not in request:
                continue
            if type(request["id"]) not in (str, int) or not isinstance(request.get("params", {}), dict):
                raise ValueError
            message_id = request["id"]
            body = {"result": dispatcher(request["method"], request.get("params", {}))}
        except (json.JSONDecodeError, UnicodeDecodeError):
            body = {"error": {"code": -32700, "message": "Parse error"}}
        except LookupError:
            body = {"error": {"code": -32601, "message": "Method not found"}}
        except (OSError, ValueError, RecursionError):
            code = -32600 if message_id is None else -32602
            body = {"error": {"code": code, "message": "Invalid request" if code == -32600 else "Invalid params"}}
        print(json.dumps({"jsonrpc": "2.0", "id": message_id, **body}, allow_nan=False), flush=True)


if __name__ == "__main__":
    serve()

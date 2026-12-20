"""Build the separate Linux test renderer. Do not write to the system image."""
import hashlib
import json
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import dashboard

INDEX = "webview/index.html"
ASSETS = "webview/assets/token-optimizer/"
BAND = ASSETS + "band.js"

TAG = b'<script defer src="/assets/token-optimizer/band.js"></script>'
BLOCK = 4 * 1024 * 1024


def digest(data):
    return hashlib.sha256(data).hexdigest()


def read_header(stream):
    outer, size, inner, length = struct.unpack("<4I", stream.read(16))
    if (outer != 4 or size != inner + 4 or not 1 <= length <= 16_777_216
            or not 0 <= size - 8 - length <= 3 or size % 4):
        raise ValueError("Unbekannter ASAR-Header")
    return json.loads(stream.read(length)), size + 8


def entries(header, prefix=""):
    for name, value in header["files"].items():
        if name in ("", ".", "..") or "/" in name:
            raise ValueError("Ungültiger ASAR-Pfad")
        if "files" in value:
            yield from entries(value, prefix + name + "/")
        else:
            yield prefix + name, value


def integrity(data, block=BLOCK):
    if block != BLOCK:
        raise ValueError("Unbekannte ASAR-Blockgröße")
    return {"algorithm": "SHA256", "hash": digest(data), "blockSize": block,
            "blocks": [digest(data[i:i+block]) for i in range(0, max(1, len(data)), block)]}


def read_entry(stream, base, info):
    if not 0 <= info["size"] <= 128 * 1024 * 1024 or int(info["offset"]) < 0:
        raise ValueError("Unbekannte Dateigröße")
    stream.seek(base + int(info["offset"]))
    data = stream.read(info["size"])
    if len(data) != info["size"] or integrity(data) != info["integrity"]:
        raise ValueError("ASAR-Datei oder Block beschädigt")
    return data


def verify(path, expected=None):
    """Verify every file and block, not just the added assets."""
    with path.open("rb") as stream:
        header, base = read_header(stream)
        remaining = set(expected or {})
        for name, info in entries(header):
            data = read_entry(stream, base, info)
            if name in remaining:
                if data != expected[name]:
                    raise ValueError("Renderer stimmt nicht mit Build überein")
                remaining.remove(name)
        if remaining:
            raise ValueError("Renderer-Erweiterung fehlt")


def panel_code():
    # Build from the same offline template, with local DOM and navigation.
    # No privileged subframe navigation and no runtime script evaluation.
    welcome = """
    <section id="to-start" lang="de" style="max-width:38rem;margin:10vh auto;padding:2rem">
      <h1>Codex-Dashboard</h1>
      <p style="margin:1rem 0">Wähle die Datei <b>dashboard.json</b> aus dem Testprofil.
      Der lokale Bericht kann Projektnamen und Audit-Auszüge enthalten.</p>
      <input id="to-local" type="file" accept=".json">
      <p id="to-note" role="status" style="margin:1rem 0">Erzeuge den Bericht im Testprofil mit dem Befehl „report“ des Installers.</p>
    </section>
    <style>body:has(#to-start) > :is(.layout,#theme-toggle) {display:none}</style>"""
    handler = """

  document.getElementById('to-local').addEventListener('change', async function() {
    try {
      const file = this.files[0];
      if (!file || file.name !== 'dashboard.json' || file.size > 16777216) throw Error();
      const data = JSON.parse(await file.text(), (k, v) => {
        if (k === '__proto__') throw Error();
        return v;
      });
      if (data?.runtime !== 'codex' || !data.snapshot?.components || !data.snapshot?.totals) throw Error();
      window.__TOKEN_DATA__ = data;
      displayDashboard();
      document.getElementById('to-start').remove();
    } catch {
      this.value = '';
      document.getElementById('to-note').textContent = 'Ungültiger Bericht. Bitte den Export erneut erstellen.';
    }
  });
  function displayDashboard() {
"""
    html = dashboard._template().replace("<body>", "<body>" + welcome)
    entry, end = "  var data = window.__TOKEN_DATA__;", "  DB.init(data);\n});"
    if html.count(entry) != 1 or html.count(end) != 1:
        raise ValueError("Geänderter Dashboard-Einstieg")
    html = html.replace(entry, handler + entry).replace(end, "  DB.init(data);\n  }\n});")
    html = dashboard._restrict(html)
    scripts = "\n".join(re.findall(r"<script>(.*?)</script>", html, re.S))
    html = re.sub(r"<script>.*?</script>", "", html, flags=re.S)
    css = "\n".join(re.findall(r"<style>(.*?)</style>", html, re.S))
    html = re.sub(r"<style>.*?</style>", "", html, flags=re.S)
    body = html.split("<body>")[1].split("</body>")[0]
    css = re.sub(r"(?<![\w-])body\b|:root", ".report", css)
    css += "\n:host{display:block;position:relative;contain:content;height:100%;overflow:auto} .report{min-height:100%}"
    scripts, changes = re.subn(r"(document\.body|document\.getElementById\('[\w-]+'\)|\b\w+)\.innerHTML\s*=",
                               r"safeTarget(\1).html =", scripts)
    scripts = scripts.replace("gridEl.insertAdjacentHTML('afterend', healthCardsHtml)",
                              "gridEl.after(clean(healthCardsHtml))")
    if changes != 39 or re.search(r"\.innerHTML\s*=|\.outerHTML|\.insertAdjacentHTML|\beval\(|\bglobalThis\b", scripts):
        raise ValueError(f"Ungeprüfte Dashboard-Vorlage ({changes})")
    view = (HERE / "panel.js").read_text("utf-8")
    return (view.replace('/* REPORT_CSS */ ""', json.dumps(css))
            .replace('/* REPORT_BODY */ ""', json.dumps(body))
            .replace('/* REPORT_SCRIPTS */', scripts)).encode()


def assets():
    node = shutil.which("node", path="/usr/bin:/bin")
    if not node or int(subprocess.check_output([node, "-p", "process.versions.node.split('.')[0]"])) < 24:
        raise ValueError("Node 24 oder neuer erforderlich")
    script = subprocess.check_output([node, "build.mjs"], cwd=HERE, env={"PATH":"/usr/bin:/bin"})
    script = b"(() => {\n" + panel_code() + b"\n" + script + b"\n})()\n"
    subprocess.run([node, "--check"], check=True, input=script, env={"PATH":"/usr/bin:/bin"})
    return {BAND: script}


def quota_meta(limits):
    """Only numeric window data is allowed into a disposable preview."""
    if not limits:
        return b""
    values = []
    for key in ("fiveHour", "week"):
        item = limits.get(key)
        if item is None:
            values.append(None)
            continue
        fields = [item["percentUsed"], item["resetsAtMs"], item["observedAtMs"]]
        if any(n is not None and (type(n) not in (int, float) or not 0 <= n < 2**53) for n in fields):
            raise ValueError("Ungültige Kontingentdaten")
        values.append(fields)
    encoded = json.dumps(values, separators=(",", ":"), allow_nan=False).encode("ascii")
    return b'<meta name="token-optimizer-limits" content="' + encoded + b'">'


def quality_meta(sample):
    """Only for the temporary launch copy. Keep the UUID and the report out."""
    if sample is None:
        return b""
    sid, q = sample["sessionId"], sample["quality"]
    counts = [sample[k] for k in ("contextTokens", "contextWindow", "totalTokens")]
    if (not isinstance(sid, str) or not re.fullmatch(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}", sid)
            or any(type(n) is not int or not 0 < n < 2**53 for n in [*counts, q["observedAtMs"]])
            or counts[0] > counts[1] or type(q["score"]) not in (int, float) or not 0 <= q["score"] <= 100
            or q["grade"] not in ("S", "A", "B", "C", "D", "F")
            or q.get("curve") not in (None, "proxy", "astra-proxy")):
        raise ValueError("Unzulässige Startbewertung")
    values = [digest(sid.encode("ascii")), *counts, q["observedAtMs"], q["score"], q["grade"], q.get("curve")]
    encoded = json.dumps(values, separators=(",", ":"), allow_nan=False).encode("ascii")
    return b"<meta name=\"token-optimizer-quality\" content='" + encoded + b"'>"


def build(source, destination, extra, *, limits=None, quality=None):
    """Repackage only an already pinned renderer in a new, empty file.

    Keep the app host, original CSP, executable and all security settings intact.
    """
    if set(extra) != {BAND}:
        raise ValueError("Unerwartete Ressourcen")
    with source.open("rb") as inp, destination.open("xb") as out:
        header, base = read_header(inp)
        table = dict(entries(header))
        index = read_entry(inp, base, table[INDEX])
        if index.count(b"</head>") != 1 or TAG in index:
            raise ValueError("Unerwarteter Renderer-Einstieg")
        additions = {INDEX:index.replace(b"</head>", quota_meta(limits) + quality_meta(quality) + TAG + b"</head>"), **extra}
        container = header["files"]["webview"]["files"]["assets"]["files"]
        if "token-optimizer" in container:
            raise ValueError("Ressourcen bereits vorhanden")
        container["token-optimizer"] = {"files": {Path(name).name:{} for name in extra}}
        offset = 0
        parts = []
        for name, info in entries(header):
            if name in additions:
                data = additions[name]
                info.update(size=len(data), integrity=integrity(data))
                parts.append(data)
            else:
                parts.append(dict(info))
            info["offset"] = str(offset)
            offset += info["size"]
        raw = json.dumps(header, ensure_ascii=False, separators=(",", ":")).encode()
        padding = bytes(-len(raw) % 4)
        size = len(raw) + len(padding) + 8
        out.write(struct.pack("<4I", 4, size, size - 4, len(raw)) + raw + padding)
        for part in parts:
            out.write(part if isinstance(part, bytes) else read_entry(inp, base, part))
    verify(destination, additions)

#!/usr/bin/env python3
"""CachyOS lab installer. Never changes the host application or an existing profile."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import stat
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(HERE))
import renderer_package as renderer
import dashboard

SYSTEM = Path("/usr/lib/chatgpt")
RELEASE = "26.1215.40051-1"
WEB = "resources/webview.asar"
PIN = {
    "ChatGPT": "0ad5250cb32d013ed4f1d02151c3966060e478abdd24014eee416faa254a68dd",
    "codex-launcher": "aab6b1105d7273443234e77412fbaa35ff9e04098ac63c2f73ae8e87afb43bd2",
    "resources/codex": "a0cf6db450c63382a7b403e7a099c0e1e039d5c920462a670bd8bdcb5b0c1ea4",
    "resources/app.asar": "0efe834c7d3d5befc3982b9334c54fe81cd73576d02142e574f028a45f564b37",
    WEB: "37e67606551fdd7cc35ec36567158dfd4fb684332c2797e765eeaa48234bfc2b",
}
MARK = "token-optimizer-lab-v1"
NAME = "token-optimizer-gpt-ui"
PLUGIN = Path("marketplace/plugins") / NAME
ADAPTER = PLUGIN / HERE.relative_to(REPO)
ADAPTER_FILES = ("dashboard.py", "compact_hooks.py", "metrics.py", "publish.py", "handoff.py",
                 "recovery.py", "workspace_tools.py", "workspace_mcp.py")
CODEX_MANIFEST = Path(".codex-plugin/plugin.json")


def engine_version():
    # measure.py resolves its dashboard version from the active plugin.
    manifest = json.loads((REPO / CODEX_MANIFEST).read_bytes())
    version = manifest.get("version")
    if (manifest.get("name") != "token-optimizer" or not isinstance(version, str)
            or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version)):
        raise ValueError("Unbekannte Token-Optimizer-Version")
    return version


def check_engine(image):
    manifest = json.loads((image / PLUGIN / CODEX_MANIFEST).read_bytes())
    if manifest.get("name") != NAME or manifest.get("version") != engine_version():
        raise ValueError("Andere Engine-Version. Testkopie mit repair neu bauen. "
                         "Bei registriertem Dashboard zuerst dashboard-off ausführen.")


def sha(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"Keine reguläre Datei: {path.name}")
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def check_package():
    if platform.system() != "Linux" or platform.machine() != "x86_64" or sys.version_info < (3, 11):
        raise ValueError("Linux x86_64 und Python ab 3.11 erforderlich")
    package = subprocess.check_output(["/usr/bin/pacman", "-Q", "chatgpt-desktop"], text=True).strip()
    if package != "chatgpt-desktop " + RELEASE:
        raise ValueError("Ungeprüftes Paket. Erneute Prüfung nach Update erforderlich")
    metadata = json.loads((SYSTEM / "resources/linux-package-metadata.json").read_bytes())
    if (metadata.get("version") != RELEASE.rsplit("-", 1)[0] or metadata.get("codexAppBrand") != "chatgpt"
            or metadata.get("codexBuildFlavor") != "prod"):
        raise ValueError("Unbekannte Paketmetadaten")
    for path, digest in PIN.items():
        if sha(SYSTEM / path) != digest:
            raise ValueError(f"Abweichende Prüfsumme für {path}")
    if any(p.is_symlink() for p in SYSTEM.rglob("*")):
        raise ValueError("Unerwartete Verknüpfung im Paket")


def output(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as file:
        json.dump(value, file, ensure_ascii=False, indent=2, allow_nan=False)
        file.write("\n")


def profile_env(root):
    home = root / "profile"
    secret_free = {"HOME": str(home), "PATH": "/usr/bin:/bin", "LANG": "C.UTF-8",
                   "CODEX_HOME": str(home / ".codex"), "TOKEN_OPTIMIZER_RUNTIME": "codex",
                   "XDG_DATA_HOME": str(home / ".local/share"), "XDG_CONFIG_HOME": str(home / ".config"),
                   "XDG_CACHE_HOME": str(home / ".cache"), "XDG_STATE_HOME": str(home / ".local/state")}
    return secret_free


def plugin(base, root):
    dest = base / PLUGIN
    # Do not accidentally package local profiles, generated reports or untracked code.
    files = subprocess.check_output(["/usr/bin/git", "ls-files", "-z", "--",
        "skills/token-optimizer/scripts", "skills/token-optimizer/assets",
        "skills/token-optimizer/pricing"], cwd=REPO).decode().split("\0")
    for item in filter(None, files):
        relative = Path(item)
        original = REPO / relative
        if original.resolve() != original or not original.is_file():
            raise ValueError("Unerwartete Datei im Quellpaket")
        if relative.parts[2] == "assets" and relative.name != "dashboard.html" and relative.suffix != ".js":
            continue
        if relative.suffix not in (".py", ".js", ".json", ".html") and relative.name != "LICENSE":
            continue
        (dest / relative).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(original, dest / relative)
    if not (dest / "skills/token-optimizer/scripts/measure.py").is_file():
        raise ValueError("Git-Quellen für die Engine fehlen")
    (base / ADAPTER).mkdir(parents=True)
    for name in ADAPTER_FILES:
        shutil.copyfile(HERE / name, base / ADAPTER / name)
    for name in ("LICENSE", "LICENSE-SMALL-BUSINESS.md"):
        shutil.copyfile(REPO / name, dest / name)
    output(dest / CODEX_MANIFEST, {
        "name": NAME, "version": engine_version(), "description": "Lokales Codex-Dashboard für das ChatGPT-Testprofil",
        "mcpServers": "./.mcp.json", "interface": {"displayName":"Token Optimizer – GPT UI",
        "shortDescription":"Zeigt das lokale Codex-Dashboard an.", "category":"Developer Tools"}})
    output(dest / ".mcp.json", {"mcpServers": {"token_optimizer_ui": {
        "cwd": ".", "command": "/usr/bin/python3",
        "args": ["-I", "-B", "./" + str(HERE.relative_to(REPO) / "dashboard.py")],
        "env": {"CODEX_HOME": str(root / "profile/.codex")}}}})
    output(base / "marketplace/.agents/plugins/marketplace.json", {
        "name": "token-optimizer-lab", "interface": {"displayName": "Token Optimizer · Testprofil"},
        "plugins": [{"name": NAME, "source": {"source":"local", "path":"./plugins/" + NAME},
                     "category":"Coding", "policy":{"installation":"AVAILABLE", "authentication":"ON_INSTALL"}}]})
    from compact_hooks import configuration
    export = configuration(root / "profile/.codex", root / "image" / ADAPTER / "compact_hooks.py", False)
    output(base / "hooks.review.json", export)


def inventory(base):
    records = {}
    for p in sorted(base.rglob("*")):
        if p.is_symlink() or not (p.is_dir() or p.is_file()):
            raise ValueError("Unerwarteter Dateityp im Testabbild")
        if p.is_file():
            records[str(p.relative_to(base))] = [sha(p), stat.S_IMODE(p.stat().st_mode)]
    return records


def verify_lab(root, *, intact=True):
    base = root / "image"
    if not base.is_dir() or base.is_symlink():
        raise ValueError("Testabbild fehlt")
    marker = base / "manifest.json"
    if marker.is_symlink() or not marker.is_file():
        raise ValueError("Testabbild nicht zuordenbar")
    data = json.loads(marker.read_bytes())
    if data["format"] != MARK or data["root"] != str(root):
        raise ValueError("Fremde Installation")
    actual = inventory(base)
    actual.pop("manifest.json")
    if actual.keys() - data["files"].keys():
        raise ValueError("Fremde Dateien im Testabbild. Abbruch zum Schutz dieser Dateien")
    if intact and actual != data["files"]:
        raise ValueError("Abweichende Dateien im Testabbild. Reparatur erforderlich")
    return data


def prepare(root, base, extra):
    plugin(base, root)
    app = base / "app"
    shutil.copytree(SYSTEM, app)
    for path, digest in PIN.items():
        if sha(app / path) != digest:
            raise ValueError("Das Paket wurde während der Installation geändert")
    backup = base / "original-webview.asar"
    (app / WEB).rename(backup)
    renderer.build(backup, app / WEB, extra)
    data = {"format": MARK, "root":str(root), "release":RELEASE, "mode":"preview", "files":inventory(base)}
    output(base / "manifest.json", data)
    return data


def replace_image(root, staged):
    target = root / "image"
    old = staged.parent / "previous"
    if target.exists():
        target.rename(old)
    try:
        staged.rename(target)
    except BaseException:
        if old.exists():
            old.rename(target)
        raise


def update_renderer(root, previous, *, measurements=False):
    """Refresh a verified preview under the same exclusive lock as rollback."""
    if not previous or previous["mode"] != "preview" or previous["release"] != RELEASE:
        raise ValueError("Aktive Testkopie der geprüften Version erforderlich")
    image = root / "image"
    web = image / "app" / WEB
    backup = image / "original-webview.asar"
    for name in (*previous["files"], "manifest.json"):
        if (image / name).stat().st_nlink != 1:
            raise ValueError("Unerwarteter Hardlink im Testabbild")
    check_package()
    for name, digest in PIN.items():
        if sha(backup if name == WEB else image / "app" / name) != digest:
            raise ValueError("Ungeprüfte Anwendung oder abweichendes Originalbackup")

    extra = renderer.assets()
    replacements = {}
    if measurements:
        for name in ADAPTER_FILES:
            path = ADAPTER / name
            source = HERE / name
            if source.resolve() != source or not source.is_file():
                raise ValueError("Ungültige Quelle für die Testkopie")
            digest = sha(source)
            if str(path) not in previous["files"] or digest != previous["files"][str(path)][0]:
                replacements[path] = (source, digest)
    renderer.verify(web)
    with web.open("rb") as stream:
        header, offset = renderer.read_header(stream)
        files = dict(renderer.entries(header))
        index = renderer.read_entry(stream, offset, files[renderer.INDEX])
        if index.count(renderer.TAG) != 1 or renderer.BAND not in files:
            raise ValueError("Unbekannter Vorschau-Renderer")
        same = all(renderer.read_entry(stream, offset, files[key]) == value for key, value in extra.items())
        if same and not replacements:
            return "Testadapter bereits aktuell." if measurements else "Renderer bereits aktuell."

    with tempfile.TemporaryDirectory(dir=root) as work:
        base = Path(work) / "next"
        # Never write through a hard link. Omit only the explicit replacements.
        omit = {image: ["manifest.json"]}
        if not same:
            omit[web.parent] = [web.name]
        for path in replacements:
            omit.setdefault(image / path.parent, []).append(path.name)
        shutil.copytree(image, base, copy_function=os.link,
                        ignore=lambda folder, names: omit.get(Path(folder), []))
        new_web = base / "app" / WEB
        expected = dict(previous["files"])
        if not same:
            renderer.build(backup, new_web, extra)
            new_web.chmod(stat.S_IMODE(web.stat().st_mode))
            renderer.verify(new_web, extra)
            expected["app/" + WEB] = [sha(new_web), previous["files"]["app/" + WEB][1]]
        for path, (source, digest) in replacements.items():
            mode = previous["files"].get(str(path), (None, 0o600))[1]
            shutil.copyfile(source, base / path)
            (base / path).chmod(mode)
            expected[str(path)] = [digest, mode]
        updated = inventory(base)
        if updated != expected:
            raise ValueError("Testabbild während des Updates verändert")
        output(base / "manifest.json", {**previous, "files":updated})
        replace_image(root, base)
    return "Testkopie aktualisiert. Profil und Dashboard-Registrierung bleiben erhalten."


def change(root, action):
    image = root / "image"
    if action == "uninstall" and not image.exists():
        return "Kein Testabbild installiert."
    previous = verify_lab(root, intact=action != "repair") if image.exists() else None
    if previous and action in ("install", "diagnose", "update-renderer", "update-adapter"):
        check_engine(image)
    if action in ("update-renderer", "update-adapter"):
        return update_renderer(root, previous, measurements=action == "update-adapter")
    if action in ("uninstall", "repair", "rollback") and registration(root).exists():
        raise ValueError("Zuerst das Dashboard im Testprofil mit dashboard-off abmelden")
    if action == "uninstall":
        shutil.rmtree(image)
        return "Testabbild entfernt. Testprofil und Exporte bleiben erhalten."
    if action == "rollback":
        if not previous or sha(image / "original-webview.asar") != PIN[WEB]:
            raise ValueError("Kein geprüftes Originalbackup")
        if previous["mode"] == "original":
            return "Original bereits aktiv."
        with tempfile.TemporaryDirectory(dir=root) as work:
            base = Path(work) / "next"
            shutil.copytree(image, base, copy_function=os.link)
            (base / "app" / WEB).unlink()
            (base / "manifest.json").unlink()
            shutil.copy2(image / "original-webview.asar", base / "app" / WEB)
            if sha(base / "app" / WEB) != PIN[WEB]:
                raise ValueError("Rücklesefehler")
            previous.update(mode="original", files=inventory(base))
            output(base / "manifest.json", previous)
            replace_image(root, base)
        return "Original-Renderer in der Kopie wiederhergestellt."
    check_package()
    extra = renderer.assets()
    if action == "diagnose":
        renderer.verify(SYSTEM / WEB)
        if previous:
            if previous["release"] != RELEASE:
                raise ValueError("Veraltete Kopie")
            renderer.verify(image / "app" / WEB, extra if previous["mode"] == "preview" else None)
        return f"Geprüft: {RELEASE}, Token Optimizer {engine_version()}, Python {platform.python_version()}, Node und Renderer. Testabbild: " + (
            previous["mode"] if previous else "fehlt")
    if action == "install" and previous and previous["mode"] == "preview":
        renderer.verify(image / "app" / WEB, extra)
        return "Testabbild bereits vorhanden. Für geänderten Quellcode repair verwenden."
    with tempfile.TemporaryDirectory(dir=root) as work:
        base = Path(work) / "next"
        prepare(root, base, extra)
        replace_image(root, base)
    return "Geprüfte Testkopie eingerichtet. Weder App noch Hooks wurden gestartet."


def report(root):
    check_package()
    verify_lab(root)
    check_engine(root / "image")
    env = profile_env(root)
    work = root / "profile"
    # Run the existing generator quietly, with no browser launch or user CLI config.
    engine = root / "image" / PLUGIN / "skills/token-optimizer/scripts/measure.py"
    subprocess.run(["/usr/bin/python3", "-B", str(engine), "--runtime", "codex", "dashboard",
                    "--quiet", "--force", "--user"], env=env, cwd=work, timeout=300, check=True,
                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    os.environ["CODEX_HOME"] = env["CODEX_HOME"]
    path = work / "dashboard.json"
    with tempfile.TemporaryDirectory(dir=root) as name:
        temp = Path(name) / "dashboard.json"
        data = dashboard.read_report()
        if data.get("version") != engine_version():
            raise ValueError("Der Bericht stammt von einer anderen Engine-Version.")
        output(temp, data)
        if temp.stat().st_size > dashboard.MAX_REPORT:
            raise ValueError("Dashboard für den Import zu groß")
        temp.replace(path)
    return f"Lokaler Codex-Bericht für den Import: {path}"


def registration(root):
    return root / ".dashboard-local.json"


def dashboard_plugin(root, enable):
    data = verify_lab(root)
    if enable:
        check_package()
        check_engine(root / "image")
        if data["mode"] != "preview":
            raise ValueError("Vor der Aktivierung die Testkopie einrichten")
    binary = root / "image/app/resources/codex"
    if sha(binary) != PIN["resources/codex"]:
        raise ValueError("Ungeprüfte Codex-Runtime")

    def cli(*args):
        return json.loads(subprocess.check_output([binary, "plugin", *args, "--json"],
                          cwd=root / "profile", env=profile_env(root), timeout=30,
                          stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL))

    market = root / "image/marketplace"
    key = "token-optimizer-lab"
    selector = NAME + "@" + key
    marker = registration(root)
    reference = {"source":str(market), "plugin":selector}
    sources = [m["root"] for m in cli("marketplace", "list")["marketplaces"] if m["name"] == key]
    if marker.is_symlink() or marker.exists() and json.loads(marker.read_bytes()) != reference:
        raise ValueError("Unbekannte Dashboard-Registrierung")
    if sources and (sources != [str(market)] or not marker.exists()):
        raise ValueError("Marktplatzname bereits vergeben")
    if enable:
        if not marker.exists():
            output(marker, reference)
        if not sources:
            cli("marketplace", "add", market)
        cli("add", selector)
        return "Dashboard im separaten Profil registriert. Die Freigabe erfolgt in der App."
    if marker.exists():
        if any(p["pluginId"] == selector for p in cli("list")["installed"]):
            cli("remove", selector)
        if sources:
            cli("marketplace", "remove", key)
        marker.unlink()
    return "Eigene Dashboard-Registrierung im Testprofil entfernt."


def validate_root(root, create):
    if not root.is_absolute() or root.name != "token-optimizer-lab" or root != root.resolve():
        raise ValueError("Absoluter, unverknüpfter Pfad mit Endung /token-optimizer-lab erforderlich")
    if root.is_relative_to(REPO) or root.is_relative_to(SYSTEM) or root.is_relative_to(Path.home() / ".codex"):
        raise ValueError("Testinstallation außerhalb von Projekt, App und Codex-Profil erforderlich")
    if not root.exists() and create:
        root.mkdir(mode=0o700)
    if (not root.is_dir() or root.stat().st_uid != os.getuid() or root.stat().st_mode & 0o077):
        raise ValueError("Eigenes privates Testverzeichnis mit Modus 0700 erforderlich")
    for path in (root / "profile", root / "profile/.codex", root / "image"):
        if path.is_symlink() or path.exists() and not path.is_dir():
            raise ValueError("Unerwarteter Testpfad")
    marker = root / ".token-optimizer"
    if not any(root.iterdir()) and create:
        output(marker, {"format":MARK})
    if marker.is_symlink() or json.loads(marker.read_bytes()) != {"format":MARK}:
        raise ValueError("Fremdes Verzeichnis")
    return marker


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["diagnose", "install", "repair", "update-renderer", "update-adapter", "rollback",
                                          "report", "uninstall", "dashboard-on", "dashboard-off", "workspace-config"])
    parser.add_argument("--root", type=Path, help="Absoluter Pfad zu einem eigenen token-optimizer-lab")
    parser.add_argument("--project", help="Name eines einzelnen Testprojekts unter profile/projects")
    args = parser.parse_args()
    if (args.action == "workspace-config") != (args.project is not None):
        parser.error("--project gehört ausschließlich zu workspace-config und ist dort erforderlich")
    os.umask(0o077)
    if args.action == "diagnose" and args.root is None:
        check_package()
        renderer.verify(SYSTEM / WEB)
        renderer.assets()
        print(f"Unterstütztes Testpaket {RELEASE}. Prüfsummen, Renderer und Build geprüft.")
        return
    if not args.root:
        parser.error("--root erforderlich")
    marker = validate_root(args.root, args.action == "install")
    with marker.open("rb") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if args.action == "install":
            (args.root / "profile/.codex").mkdir(parents=True, exist_ok=True, mode=0o700)
        if args.action == "workspace-config":
            if sys.stdin.isatty():
                parser.error("Freigegebene IDs über die Standardeingabe erforderlich")
            check_package()
            image = args.root / "image"
            manifest = verify_lab(args.root)
            check_engine(image)
            if (manifest["mode"] != "preview" or manifest["release"] != RELEASE
                    or any(sha(image / ADAPTER / name) != sha(HERE / name) for name in ADAPTER_FILES)):
                raise ValueError("Aktuelle Testkopie mit update-adapter vorbereiten")
            from metrics import selected_ids
            from workspace_mcp import configuration
            print(configuration(image / ADAPTER / "workspace_mcp.py", args.root / "profile",
                                args.project, selected_ids(sys.stdin.buffer)))
        elif args.action in {"dashboard-on", "dashboard-off"}:
            print(dashboard_plugin(args.root, args.action == "dashboard-on"))
        elif args.action == "report":
            print(report(args.root))
        else:
            print(change(args.root, args.action))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
        sys.exit(f"Abbruch: {error}")

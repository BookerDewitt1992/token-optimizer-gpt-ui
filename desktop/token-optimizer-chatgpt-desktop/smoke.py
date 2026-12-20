#!/usr/bin/env python3
"""Start a verified test copy in a Linux sandbox. Offline and headless by default."""
import argparse
import fcntl
import os
from pathlib import Path
import signal
import shutil
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import install
import quota


def sandbox(app, online):
    cmd = ["/usr/bin/bwrap", "--unshare-all", "--die-with-parent", "--new-session",
           "--ro-bind", "/usr", "/usr", "--symlink", "usr/bin", "/bin",
           "--symlink", "usr/lib", "/lib", "--symlink", "usr/lib", "/lib64",
           "--ro-bind", "/etc/fonts", "/etc/fonts", "--ro-bind", "/etc/os-release", "/etc/os-release",
           "--ro-bind", "/etc/ld.so.cache", "/etc/ld.so.cache",
           "--ro-bind", str(app), "/preview", "--proc", "/proc", "--dev", "/dev",
           "--tmpfs", "/tmp", "--tmpfs", "/home", "--perms", "0700", "--dir", "/run/user/test"]
    if Path("/etc/localtime").is_file():
        cmd += ["--ro-bind", "/etc/localtime", "/etc/localtime"]
    if online:
        cmd += ["--share-net"]
        for system in ("/etc/ssl", "/etc/ca-certificates", "/etc/resolv.conf", "/etc/hosts", "/etc/nsswitch.conf"):
            if Path(system).exists():
                cmd += ["--ro-bind", system, system]
    return cmd


def read_startup_limits(root):
    app = root / "image/app"
    if install.sha(app / "resources/codex") != install.PIN["resources/codex"]:
        raise ValueError("Ungeprüfte Codex-Runtime")
    env = install.profile_env(root)
    home = env["HOME"]
    cmd = sandbox(app, True) + [
        "--ro-bind", str(root / "image"), str(root / "image"),
        "--bind", home, home, "--chdir", home, "/preview/resources/codex", "app-server", "--stdio"]
    return quota.read_limits(cmd, env)


def ui_status(line):
    """Only allow constant status labels out of the preview's output pipe."""
    if b"asar" in line.lower() and b"integrity" in line.lower():
        return "integrity warning"
    for label in ("renderer ready", "composer mounted", "home in viewport", "quota reply received",
                  "weekly gauge ready", "weekly gauge empty",
                  "measurement connected", "measurement rejected", "quality in dashboard",
                  "thread in viewport", "chatgpt in viewport", "band outside viewport"):
        if b'"token-optimizer: ' + label.encode("ascii") + b'"' in line:
            return label
    if b"rendererWindowVisible=true" in line:
        return "window visible"
    if b"hostId=local " in line and b"state=connected" in line:
        return "local server connected"
    if line.startswith(b"bwrap:"):
        return "sandbox error"


def interactive(cmd, env):
    # No log file or raw host messages, including on failure. Limit each read.
    reported = set()
    with subprocess.Popen([*cmd, "--enable-logging=stderr"], env=env, stdin=subprocess.DEVNULL,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT) as child:
        while chunk := child.stdout.readline(65536):
            status = ui_status(chunk)
            if not status or status in reported:
                continue
            if status in ("window visible", "local server connected"):
                reported.add(status)
            print(status, flush=True)
            if status == "integrity warning":
                child.terminate()
                raise ValueError("Integritätsmeldung. Test abgebrochen.")
        if child.wait():
            raise ValueError("Testfenster mit Fehler beendet")


def run(root, graphical=False, online=False, probe=False, testdir=None, status_only=False, startup_dir=None):
    install.check_package()
    data = install.verify_lab(root)
    install.check_engine(root / "image")
    app = root / "image/app"
    if data["mode"] != "preview":
        raise ValueError("Keine Testversion aktiv")
    for path, digest in install.PIN.items():
        if path != install.WEB and install.sha(app / path) != digest:
            raise ValueError("Ungeprüfte Anwendung")
    renderer = install.renderer
    assets = renderer.assets()
    renderer.verify(app / install.WEB, assets)
    limits = None
    if startup_dir:
        if not (graphical and online) or probe or testdir:
            raise ValueError("Limitabruf nur beim manuellen Online-Start")
        limits = read_startup_limits(root)
        print("Startkontingent empfangen" if limits else "Kein Startkontingent verfügbar", flush=True)
    if testdir:
        if graphical or online:
            raise ValueError("Komponententests nur ohne Fenster und Netzwerk")
        limits = {"week":{"percentUsed":12.5, "resetsAtMs":None, "observedAtMs":time.time_ns() // 1_000_000}}
        script = assets[renderer.BAND]
        suffix = b"\n})()\n\n})()\n"
        if not script.endswith(suffix):
            raise ValueError("Unbekanntes Bundle")
        assets[renderer.BAND] = script[:-len(suffix)] + (install.HERE / "test_native.js").read_bytes() + suffix
    if testdir or limits:
        original = root / "image/original-webview.asar"
        if install.sha(original) != install.PIN[install.WEB]:
            raise ValueError("Backup nicht verifiziert")
        dest = Path(testdir or startup_dir) / "app"
        shutil.copytree(app, dest, ignore=shutil.ignore_patterns("webview.asar"))
        renderer.build(original, dest / install.WEB, assets, limits=limits)
        app = dest
    # The smoke test is offline and ephemeral. A separately requested Wayland
    # preview shares only the test profile and display socket by default.
    cmd = sandbox(app, online)
    if graphical:
        runtime = Path(os.environ["XDG_RUNTIME_DIR"])
        name = os.environ.get("WAYLAND_DISPLAY", "wayland-0")
        socket = runtime / name
        if not name.startswith("wayland-") or "/" in name or not socket.is_socket() or socket.stat().st_uid != os.getuid():
            raise ValueError("Keine eigene Wayland-Sitzung")
        env = install.profile_env(root)
        env.update(XDG_RUNTIME_DIR="/run/user/test", WAYLAND_DISPLAY="wayland-0")
        cmd += ["--ro-bind", str(socket), "/run/user/test/wayland-0",
                "--ro-bind", str(root / "image"), str(root / "image"),
                "--bind", env["HOME"], env["HOME"], "--chdir", env["HOME"],
                "/preview/ChatGPT", "--ozone-platform=wayland",
                "--user-data-dir=" + env["XDG_CONFIG_HOME"] + "/Test"]
        if status_only:
            return interactive(cmd, env)
        if not probe:
            return subprocess.run(cmd, env=env, stdin=subprocess.DEVNULL, check=True)
    else:
        cmd += ["--dir", "/home/test", "--dir", "/home/test/.codex", "--chdir", "/home/test",
                "/preview/ChatGPT", "--ozone-platform=headless", "--user-data-dir=/home/test/config"]
        env = {"HOME":"/home/test", "CODEX_HOME":"/home/test/.codex", "XDG_RUNTIME_DIR":"/run/user/test",
               "PATH":"/usr/bin:/bin", "LANG":"C.UTF-8"}
    cmd.append("--enable-logging=stderr")
    with tempfile.TemporaryFile() as logs:
        with subprocess.Popen(cmd, stdin=subprocess.DEVNULL, env=env, stdout=logs, stderr=logs) as child:
            try:
                status = child.wait(timeout=18)
            except subprocess.TimeoutExpired:
                status = "running"
                child.send_signal(signal.SIGTERM)
                try:
                    child.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    child.kill()
        logs.seek(0)
        lines = logs.read(4_000_000).decode("utf-8", "replace").splitlines()
        connected = any("hostId=local " in l and "state=connected" in l for l in lines)
        mounted = any("token-optimizer: composer mounted" in l for l in lines)
        print("Prozess nach 18 s:", status, "Lokaler App-Server verbunden:", connected,
              "Composer gefunden:", mounted)
        if testdir:
            passed = any("token-optimizer: component checks passed" in l for l in lines)
            panel = any("token-optimizer: offline panel ready" in l for l in lines)
            print("Leiste im Test-DOM:", passed, "Dashboard geprüft:", panel)
            if not (passed and panel):
                for line in lines:
                    if "token-optimizer:" in line:
                        print(line.partition("token-optimizer:")[2].split('"')[0][:140])
                raise ValueError("Native Komponentenprüfung fehlgeschlagen")
        if any("integrity" in line.lower() for line in lines):
            raise ValueError("Integritätsmeldung. Test abbrechen.")
        if status != "running" or not connected or not any("token-optimizer: renderer ready" in l for l in lines):
            raise ValueError("Renderer-Start nicht bestätigt")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--wayland", action="store_true", help="Separate graphical preview with the persistent lab profile")
    parser.add_argument("--online", action="store_true", help="Allow the Wayland preview to use normal host networking")
    parser.add_argument("--read-limits", action="store_true", help="Read Codex quota windows once before opening the online test window")
    parser.add_argument("--ui-status", action="store_true", help="Show only fixed renderer and window status labels during manual testing")
    parser.add_argument("--probe", action="store_true", help="End the offline graphical test after 18 s")
    parser.add_argument("--components", action="store_true", help="Second disposable image with a synthetic Shadow DOM test")
    args = parser.parse_args()
    if args.read_limits and (not args.online or not args.wayland or args.components or args.probe):
        parser.error("--read-limits benötigt die manuelle Online-Vorschau")
    if args.ui_status and (not args.wayland or args.probe or args.components):
        parser.error("--ui-status ist nur für die manuelle Wayland-Vorschau verfügbar")
    if args.probe and args.online:
        parser.error("Die automatische Prüfung läuft offline")
    if args.online and not args.wayland:
        parser.error("--online ist nur für die manuelle Wayland-Vorschau verfügbar")
    try:
        marker = install.validate_root(args.root, False)
        with marker.open("rb") as lock:
            fcntl.flock(lock, fcntl.LOCK_SH | fcntl.LOCK_NB)
            if args.read_limits:
                with tempfile.TemporaryDirectory(dir=args.root) as startup:
                    run(args.root, True, True, status_only=args.ui_status, startup_dir=startup)
            elif args.components:
                with tempfile.TemporaryDirectory() as testdir:
                    run(args.root, args.wayland, args.online, args.probe, testdir)
            else:
                run(args.root, args.wayland, args.online, args.probe, status_only=args.ui_status)
    except (OSError, KeyError, ValueError, subprocess.SubprocessError) as error:
        sys.exit(f"Abbruch: {error}")

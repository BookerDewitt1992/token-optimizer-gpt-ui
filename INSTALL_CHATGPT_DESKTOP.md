# ChatGPT Desktop auf CachyOS testen

Die Vorschau verwendet die vorhandene ChatGPT-Anwendung aus einem separaten, privaten Verzeichnis. Sie ersetzt weder den Systemstarter noch die vorhandene Benutzerkonfiguration. Ohne Anmeldung startet der Host im Testprofil, es fehlt aber die bestätigte Ansicht eines laufenden Threads. Der [Testbericht](TEST_REPORT.md) und die [bekannten Grenzen](KNOWN_LIMITATIONS.md) beschreiben den Stand.

## Voraussetzungen

* Geprüftes x86_64-Paket `chatgpt-desktop 26.1215.40051-1` unter `/usr/lib/chatgpt`. Bei einem Update die Prüfung wiederholen und die Freigabe des neuen Builds abwarten. Prüfwerte keinesfalls ungeprüft übernehmen.
* Lokaler Git-Checkout des Forks mit System-Git, Python ab 3.11 und Node ab 24. Für den Start wird `/usr/bin/bwrap` benötigt. Die grafische Vorschau ist für eine lokale Wayland-Sitzung vorgesehen. Es wird kein `sudo` benötigt.
* Rund 2 GiB für das Testabbild. Für einen Austausch oder eine zusätzliche Testkopie etwa 5 GiB freien Platz einplanen. Das Testprofil und Exporte benötigen weiteren Platz. Die Abhängigkeiten für die Entwickler-UI-Tests stehen im [Testbericht](TEST_REPORT.md).

## Einrichtung in Fish

Alle Befehle ab Projektwurzel. Der erste Aufruf prüft die Systemdateien und den Build. Er richtet keine Kopie ein.

```fish
set adapter desktop/token-optimizer-chatgpt-desktop
set lab "$HOME/token-optimizer-lab"
python3 -I -B "$adapter/install.py" diagnose
python3 -I -B "$adapter/install.py" install --root "$lab"
python3 -I -B "$adapter/install.py" diagnose --root "$lab"
```

Der letzte Pfadteil muss `token-optimizer-lab` heißen. Der Elternordner muss bereits existieren. Der Installer erstellt das private Ziel mit Modus 0700 und verweigert fremde oder verlinkte Verzeichnisse. Installation im Projekt, System-App-Verzeichnis und normalen Codex-Profil ist gesperrt. Die erste Einrichtung schreibt ein Abbild und eine Prüfdatei. Eine wiederholte Installation eines identischen Abbilderstands schreibt das Abbild nicht neu.

Für die in dieser Entwicklungssitzung erzeugte **temporäre** Kopie lässt sich stattdessen der folgende Pfad verwenden, solange das temporäre Dateisystem sie enthält. Die Registrierung und der Bericht sind dort bereits vorhanden.

```fish
set adapter desktop/token-optimizer-chatgpt-desktop
set lab /tmp/to-ui-verify/token-optimizer-lab
python3 -I -B "$adapter/install.py" diagnose --root "$lab"
```

## Offline prüfen und starten

```fish
python3 -I -B "$adapter/smoke.py" --root "$lab"
python3 -I -B "$adapter/smoke.py" --components --root "$lab"
python3 -I -B "$adapter/smoke.py" --wayland --probe --root "$lab"
```

Die ersten beiden Prüfungen verwenden ein flüchtiges leeres Profil ohne Fenster und Netzwerk. `--components` baut eine zweite, kurzlebige Kopie mit einer isolierten Testfläche für die Leiste. Nur dort werden synthetische Ereignisse erzeugt. Die dritte Prüfung öffnet das Testfenster für 18 Sekunden mit dem eigenen Profil. Dafür ein leeres Testprofil verwenden. Der Bericht weist getrennt aus, ob der echte Composer vorhanden war.

Mit folgendem Befehl bleibt die Offline-Vorschau bis zum Schließen geöffnet.

```fish
python3 -I -B "$adapter/smoke.py" --wayland --root "$lab"
```

Für den angemeldeten Test ist eine **bewusste Freigabe des normalen Netzwerkverkehrs der Desktop-App** erforderlich. Nur dafür kann der letzte Befehl um `--online` ergänzt werden. Dann gelten die Netzwerkanfragen und die reguläre Anmeldung der App. Den produktiven Profilordner, Zugangsdaten, Cookies oder Datenbanken niemals in das Labor kopieren. Browser- und Schlüsselbundübergaben sind im isolierten Profil unbestätigt. Bei einer Integritätsmeldung sofort beenden. Die ausführbare Datei der Kopie nicht direkt starten, da dabei die Profiltrennung des Starters fehlen würde.

Für den manuellen Test gibt `--ui-status` nur vorgegebene Start- und Anzeigemeldungen aus. Der Starter filtert die Ausgabe im Speicher und legt dafür keine Protokolldatei an. Mit Freigabe für den angemeldeten Test lautet der Befehl

```fish
python3 -I -B "$adapter/smoke.py" --wayland --online --ui-status --root "$lab"
```

In Codex unter „New chat“ erscheint die Leiste über „This computer“ und „Choose project“. Die Meldung `home in viewport` bestätigt die Lage des Elements im Fenster. Unter „Details“ steht „Neuer Codex-Chat“. Ohne aktiven Thread bleiben Messwerte als „–“ gekennzeichnet. Die Anzeige und der Dashboard-Dialog lassen sich ohne Versand einer Nachricht prüfen.

## Nur die Oberfläche aktualisieren

Bei geschlossener Vorschau und unverändertem Hostpaket kann das installierte Testabbild seine Dashboard-Registrierung behalten. Der folgende Befehl prüft die vorhandene Vorschau samt Originalbackup und erneuert bei Bedarf nur das Rendererarchiv und dessen Eintrag in der Prüfsummenliste.

```fish
python3 -I -B "$adapter/install.py" update-renderer --root "$lab"
```

Die Aktion erhält Testprofil, Berichte, Hooks und Backend. Sie bricht bei laufender Vorschau, abweichender Version oder beschädigtem Abbild ab. Ein zweiter Lauf mit demselben Build ändert keine Datei.

## Dashboard

Bei geschlossener Testkopie ausführen. Die folgenden Befehle ändern ausschließlich das Testprofil. Ein schon angemeldetes Dashboard muss nicht erneut registriert werden.

```fish
python3 -I -B "$adapter/install.py" report --root "$lab"
python3 -I -B "$adapter/install.py" dashboard-on --root "$lab"
```

* **Leiste**. Unter Dashboard die erzeugte Datei `$lab/profile/dashboard.json` auswählen. Die Datei enthält die Daten des gesamten Testprofils. Der Originalbericht unter `profile/.codex/_backups/token-optimizer/dashboard.html` dient als Datenquelle. Er muss weder separat geöffnet noch über HTTP bereitgestellt werden.
* **Menü**. Die gebündelte CLI registriert den lokalen Marktplatz und das Plugin im separaten Profil. Falls im Konto unterstützt, kann **Token Optimizer** in der Seitenleiste oder im Gespräch geöffnet werden. Erst **Lokalen Bericht anzeigen** fordert den Inhalt an. Die App entscheidet über die regulären Berechtigungen.
* **Aktualisierung**. Zum Aktualisieren der Profilauswertung erneut `report` ausführen und die Ansicht neu öffnen. Die Leiste empfängt die unterstützten Live-Ereignisse unabhängig davon. Die [Dashboard-Dokumentation](desktop/token-optimizer-chatgpt-desktop/DASHBOARD.md) erklärt die Unterschiede.

## Messdaten und Übergaben

Die zusätzliche Datei ist optional. Nur die bestätigte UUID eines lokalen Testthreads einsetzen. Die Messung liest keine fremde Sitzung als Ersatz und sendet nichts an ein Modell.

```fish
set thread THREAD-UUID
env HOME="$lab/profile" CODEX_HOME="$lab/profile/.codex" python3 -I -B "$adapter/publish.py" "$thread"
```

In **Details → Messdatei verbinden** die Datei `$lab/profile/.codex/token-optimizer-ui/$thread.json` wählen. Das versteckte Verzeichnis lässt sich im Dateidialog häufig mit Strg+H einblenden. Strg+C beendet die Veröffentlichung. [METRICS.md](desktop/token-optimizer-chatgpt-desktop/METRICS.md) beschreibt den Einzelstand und die automatische Aktualisierung bei unterstützten Datei-Handles.

```fish
python3 -I -B "$adapter/handoff.py" --home "$lab/profile/.codex" "$thread"
```

Unter **Details → Übergabe prüfen** innerhalb von zehn Minuten `$lab/profile/handoff-$thread.json` wählen. Den Inhalt und das Zielprojekt selbst prüfen. Das Kopieren ist optional und schreibt in die Systemzwischenablage. [HANDOFF.md](desktop/token-optimizer-chatgpt-desktop/HANDOFF.md) erklärt die Grenzen. Erst das Absenden einer Eingabe mit dem Text verbraucht dafür zusätzliche Modell-Tokens.

**Hooks bleiben aus**, bis die reguläre Prüfung und Einrichtung im Testprofil erfolgt. In `$lab/image/hooks.review.json` liegt die Vorschau für PreCompact und PostCompact. [COMPACTION.md](desktop/token-optimizer-chatgpt-desktop/COMPACTION.md) beschreibt die getrennte, potenziell Token verbrauchende Option zur Wiederherstellung. Eine Kompaktierung wird ausschließlich im Host angestoßen.

## Reparatur, Rollback und Deinstallation

Die Vorschau schließen. Falls eigene Hooks manuell aktiviert wurden, die Einträge im Testprofil vor dem Entfernen deaktivieren. Sofern das Dashboard registriert ist, zuerst `dashboard-off` ausführen. Der Installer verweigert einen Austausch bei aktiver Registrierung. Die nächsten Befehle sind Einzelaktionen.

```fish
python3 -I -B "$adapter/install.py" dashboard-off --root "$lab"
python3 -I -B "$adapter/install.py" repair --root "$lab"
python3 -I -B "$adapter/install.py" rollback --root "$lab"
python3 -I -B "$adapter/install.py" uninstall --root "$lab"
```

| Aktion | Wirkung |
|---|---|
| `diagnose` | Prüft unterstützte Version, Paketdateien und lokale Buildfähigkeit. Mit `--root` zusätzlich die vollständige Prüfsummenliste des Testabbilds. |
| `repair` | Baut die Kopie auf Basis des geprüften Systempakets neu auf. Auch nach Backend-Änderungen verwenden. Das Dashboard anschließend bei Bedarf erneut registrieren. |
| `rollback` | Stellt die originale Rendererdatei aus dem lokal geprüften Backup in der Kopie wieder her. Der Vorschau-Starter akzeptiert nur den Modus `preview`. Die originale Anwendung ist jederzeit regulär über `chatgpt` startbar. |
| `uninstall` | Entfernt das geprüfte Abbild samt Backup. Testprofil und private Exporte bleiben erhalten. Unbekannte Dateien im Abbild lösen einen Abbruch aus. |

Bei einem neuen Host-Build bleiben Start und Installation gesperrt. Ein intaktes altes Testabbild kann weiterhin abgemeldet, zurückgesetzt und entfernt werden. Bei beschädigtem Abbild oder veränderten fremden Dateien zuerst die Diagnose prüfen. Es gibt keinen automatischen Eingriff in Pakete, Autostarts, globale Hooks oder Benutzerprofile.

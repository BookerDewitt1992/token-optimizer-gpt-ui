# Testbericht vom 20.12.2026

**Phase 1 bestanden.** In der angemeldeten Linux-Testkopie erschien die Leiste über dem Eingabebereich der Codex-Startansicht und eines lokalen Threads. Der Nutzer bestätigte Live-Werte sowie den Wechsel in einen leeren Chat und zurück. Die vollständige Dashboard-Prüfung mit allen elf Ansichten erfolgte separat in Owl mit synthetischen Daten.

## Manueller Test unter Wayland

1. Nach regulärer Anmeldung fehlte die Leiste in „New chat“. Der bisherige Selektor berücksichtigte bei Codex nur `thread`. Die Startansicht verwendet `home`.
2. Der korrigierte Renderer bestand den isolierten Test. `update-renderer` erneuerte die gestoppte Vorschau bei erhaltener Registrierung. Nach dem Start mit `--wayland --online --ui-status` bestätigte der Renderer die Position im Fenster. Die Sichtprüfung zeigte die Leiste direkt über „This computer“ und „Choose project“. Der Nutzer bestätigte Details und Dashboard-Dialog bis zur Dateiauswahl.
3. Der Nutzer sandte selbst eine kurze Testnachricht. Im lokalen Thread zeigte die Leiste Kontext und Wochenverbrauch an. Die Tokenanzeige unter Details wurde bestätigt. Qualität und Fünf-Stunden-Fenster blieben unbekannt. Die Prüfung belegt die Anzeige, ein unabhängiger Vergleich mit Messdatei und Kontoseite steht aus.
4. Beim Wechsel in „New chat“ wurde die Kontextanzeige zu „–“. Nach der Rückkehr zeigte sie wieder denselben Wert. Die Prüfung erfolgte im selben Fenster ohne weiteren Versand. Zwei gleichzeitig laufende Gespräche und die Wiederaufnahme nach einem Neustart sind separate Prüffälle.

## Umgebung und Quellen

* Fork `5d84a557`, Token Optimizer 5.13.79, CachyOS x86_64, ChatGPT 26.1215.40051-1, Owl 159.0.8154.113. Node 26.15.0, Python 3.14.10, Playwright 1.62.1 und Firefox 153.0. Versionen und Prüfwerte stehen im [Hostbefund](desktop/token-optimizer-chatgpt-desktop/HOST_EVIDENCE.md).
* Ein direkter ChatGPT-Kindprozess mit dem Unterbefehl `app-server` verwendete npm-Codex 0.177.3. Die Offline-Kopie meldete die gebündelte Version 0.179.0-alpha.5.1. Die per [App-Server-Schnittstelle](https://learn.chatgpt.com/docs/app-server) generierten Schemata stimmen für die relevanten Token-, Limit- und Kompaktierungsfelder überein. Das gesamte Schema ist nicht identisch.
* Für die automatischen Tests wurden leere Profile oder synthetische Dateien verwendet. Kein produktiver Rollout, keine produktive Datenbank, kein Modellaufruf aus der Erweiterung und kein automatisches Akzeptieren eines Hooks.

## Automatisierte Ergebnisse

Die Zahlen zählen verschiedene Testfälle. Wiederholungen mit der zweiten Runtime sind gesondert bezeichnet.

| Bereich | Ergebnis | Geprüft |
|---|---:|---|
| Bestehende Codex- und Paketsuite | 435 bestanden, 7 übersprungen | Pfade mit Leerzeichen, Archive, Plugin, Codex-Installation, Kontinuität. Die übersprungenen Tests benötigen Windows-Befehle bzw. PowerShell. |
| Ergänzende bestehende Python-Suite | 745 bestanden, 2 Untertests bestanden | Qualität, Einsparungen, Checkpoints, SQLite, Ausgabekompression, Dashboard und Statusleistenlogik |
| Claude-Desktop-Referenz | 17 Testdateien bestanden | Reine Module mit `npm test`. Keine laufende Claude-Mod. |
| `test_metrics.py` | 15 bestanden | Explizite ID, parallele Verläufe, fehlende und manipulierte Dateien, SQLite-Zuordnung, Kompaktierung, Änderungssignale, private Exporte |
| `test_events.mjs` | 8 bestanden | Filter, Kontowechsel, Teilstände, Limits, Ablauf, Duplikate, Python-JSON im Renderer |
| `test_compact_hooks.py` | 8 bestanden je Runtime | Synthetischer Kompaktierungszyklus, Wiederherstellung und echte Abfrage von `hooks/list`. Alle drei optionalen Hooks blieben `untrusted`. |
| `test_handoff.py` | 6 bestanden | Eindeutige Quelle, Fehlerfälle, Maskierung, Länge und Dateirechte |
| `test_dashboard.py` | 8 bestanden | Originalgenerator im Testprofil, JSON-Erkennung, CSP, MCP-Protokoll und Bereitstellung auf Klick |
| `test_install.py` | 12 bestanden | Paket, Prüfsummen, Fremdverzeichnis, Links, Sperre, Renderer-Austausch, Fehlerbehandlung, gefilterte Startdiagnose und vollständiger Lebenszyklus an echter Paketkopie |

Damit bestanden 1.180 ausgewählte bestehende Python-Tests sowie 57 neue Python- und Node-Testfälle. Hinzu kommen die gesondert erfassten UI-Läufe. Der erste Lauf der Codex-Suite entdeckte genau einen Pfadfehler im Test selbst. Der Aufruf wird jetzt durch `shlex.split` zerlegt. Testauswahl und Referenzpfade stehen in der [Funktionsmatrix](FEATURE_PARITY.md).

## UI und Host

| Prüfung | Beobachtung |
|---|---|
| `test_band_ui.cjs` | Firefox mit lokal abgefangenem Testursprung, ohne echten Host. Breiten 910, 525, 395 und 320 px. Startansicht nach CSS-Einblendung, Wechsel zwischen `home` und `thread`, vorbereitete ID, ausgeblendete und uneindeutige Eingabebereiche, ChatGPT- und Work-Formular, Details, Kompaktmodus, Theme und reduzierte Bewegung, Eingabefokus, 20 Updates, zwei Thread-IDs, Kompaktierung, Kontowechsel, Dateiauswahl, abgelaufene Übergabe und Dashboard bestanden. Kein Verkehr zu externen Zielen. |
| `test_dashboard_ui.cjs` | Die lokale Komponente bei 1.280 px und das MCP-Dokument in einem isolierten Frame bei 470 px öffneten alle elf Ansichten. Theme-Wechsel, Fehlerfall beim Import und Datenabruf auf Klick bestanden. Keine Netzwerkanfragen aus dem Testkontext. |
| `smoke.py` | Unveränderter Host mit separat gebautem Renderer. Der eigene Skriptstart auf dem Ursprung `app://-` und der lokale App-Server wurden bestätigt. Der Offline-Start meldete einen fehlgeschlagenen GitHub-Abgleich des Host-Plugin-Katalogs. Der lokale Verbindungszustand war `connected`. |
| `smoke.py --components` | Eine zusätzliche, flüchtige Kopie führte [test_native.js](desktop/token-optimizer-chatgpt-desktop/test_native.js) in Owl aus. Ein getrennter Testbereich prüfte die Auswahl von `home` und `thread` und erhielt fünf synthetische Zählerstände. Platz im Dokumentfluss oberhalb eines Testeingabefelds bei 320 und 740 px, Maskottchen, ausklappbare Details, JSON-Import, alle elf Dashboard-Tabs und Schließen bestanden. Die Testnachrichten gingen ausschließlich an den eigenen Adapter. |
| `smoke.py --wayland --probe` | Die grafische Kopie startete mit eigenem Testprofil und ohne Netz für 18 Sekunden. Im Abschlusslauf war das Dashboard-Plugin im Testprofil registriert. Der lokale Server war verbunden. Es wurde kein echter Composer erkannt. |
| Registrierung | Beide Runtimes gaben für `mcpServerStatus/list` das Plugin, zwei Werkzeuge mit Sichtbarkeit `app`, die Ressource und die Einträge `global` sowie `thread` zurück. Die Bedienung über das Kontomenü ist offen. |
| Installer | Erneute Installation erhält dieselbe Rendererdatei. Rollback stellt den ursprünglichen SHA-256-Wert wieder her. Eine absichtlich beschädigte Kopie scheiterte bei der Diagnose und wurde repariert. Deinstallation verweigerte fremde Dateien, entfernte später nur das Abbild und ließ den Testbericht im Profil bestehen. Die Systemprüfsummen blieben gleich. |

**Wichtige Korrektur aus dem Hosttest.** Ein früherer Ansatz über einen zusätzlichen `app:`-Frame bestand im Browser, scheiterte in Owl aber an der Navigation. Die Einschränkung wurde im Hostcode bestätigt. Der endgültige Adapter rendert die geprüfte Vorlage direkt im Dokument. Es wurden weder Navigationsrichtlinien noch Preload, Fuses oder CSP verändert.

## Messung und Qualitätsprüfung

Der [reproduzierbare Benchmark](desktop/token-optimizer-chatgpt-desktop/BENCHMARK.md) verwendet den echten Codex-Wrapper. Die gekürzte Git-Ausgabe enthielt weiterhin alle 180 Dateinamen. Die Suchausgabe schrumpfte von 18.144 auf 851 Byte, zeigte jedoch nur 6 von 240 vollständigen Treffern. Beide Originalarchive waren bytegleich, die Kleinausgabe und der Fehlerkanal blieben erhalten. Das sind Ausgabemengen und Sichtbarkeitsprüfungen. Weder Kosten noch Modellqualität oder die tatsächlich eingesparten Modell-Tokens wurden daraus abgeleitet.

## Reproduktion mit Fish

Im lokalen Git-Checkout mit dem geprüften Paket ausführen. Für die vollständige Installationsprüfung werden etwa 5 GiB freier temporärer Speicher benötigt. `NODE_PATH` muss bei extern installiertem Playwright auf dessen `node_modules`-Ordner zeigen.

```fish
cd desktop/token-optimizer-chatgpt-desktop
set active "$HOME/.local/npm/lib/node_modules/@openai/codex/node_modules/@openai/codex-linux-x64/vendor/x86_64-unknown-linux-musl/bin/codex"
python3 -I -B test_metrics.py
python3 -I -B test_handoff.py
python3 -I -B test_dashboard.py
node --test --test-isolation=none test_events.mjs
for binary in /usr/lib/chatgpt/resources/codex "$active"
    env GPT_UI_TEST_APP_SERVER="$binary" python3 -I -B test_compact_hooks.py
end
env GPT_UI_TEST_IMAGE=1 GPT_UI_TEST_APP_SERVER="$active" python3 -I -B test_install.py
python3 -I -B benchmark.py
node test_band_ui.cjs
node test_dashboard_ui.cjs
```

Der zweite Codex-Pfad ist der auf diesem Rechner beobachtete Pfad. Vor einem Lauf auf einem anderen System neu bestimmen. [Installationsanleitung](INSTALL_CHATGPT_DESKTOP.md) und [Roadmap](ROADMAP.md) beschreiben den nativen Test und die ausstehende Abnahme.

# Phase 3 · Lesewerkzeuge für ein Testprojekt

Die fünf optionalen [Werkzeuge](workspace_tools.py) laufen im eigenen [MCP-Prozess](workspace_mcp.py) über die Standardein- und -ausgabe. Sie können innerhalb eines ausdrücklich ausgewählten Testprojekts Dateien lesen, suchen und Text verdichten. Sie führen keine Shell-Befehle aus und ändern keine eingebauten Codex-Werkzeuge. Ein Modell muss das jeweilige Werkzeug tatsächlich benutzen, damit die gekürzte Ausgabe in dessen Kontext gelangt.

## Freigabe und Grenzen

1. Ausschließlich ein eigenes Projekt mit freigegebenen Inhalten unter `$lab/profile/projects/` verwenden. Der konkrete Ordner, seine übergeordneten Profilverzeichnisse und die Dateien müssen dem Nutzer gehören und dürfen für Gruppe oder andere nicht schreibbar sein. Keine Zugangsdaten ins Testprojekt kopieren.
2. Die [Testkopie](../../INSTALL_CHATGPT_DESKTOP.md) schließen und eine **eigene** Liste der Thread-UUIDs für den Dateizugriff vorbereiten. Dasselbe JSON-Format wie bei der [Mehrfachauswahl](../../INSTALL_CHATGPT_DESKTOP.md#getrennte-freigabe-für-mehrere-testchats) verwenden. Die Freigabe zur Messung von Tokenständen erlaubt für sich allein keinen Dateizugriff.
3. Aus dem Repository die Konfiguration für das konkrete Projekt ausgeben. Das Beispiel nimmt eine vorhandene private Eingabedatei außerhalb des Projekts und den Testordner `Beispiel` an.

```fish
set lab /tmp/to-ui-verify/token-optimizer-lab
set adapter desktop/token-optimizer-chatgpt-desktop
python3 -I -B "$adapter/install.py" workspace-config --root "$lab" --project Beispiel < "$lab/projektfreigabe.json"
```

Der Befehl erzeugt ausschließlich die Vorschau des TOML-Abschnitts. Bei bewusster Aktivierung den geprüften Abschnitt einmalig in `$lab/profile/.codex/config.toml` übernehmen, vorhandene Einträge erhalten und Codex im Testprofil neu starten. Zum Deaktivieren nur diesen Abschnitt wieder entfernen und die Vorschau neu starten. Eine Änderung der JSON-Liste wird erst wirksam, wenn die Konfiguration neu erzeugt und übernommen wird. Bei Austausch des Projektordners ist eine erneute Prüfung erforderlich.

Der Server verlangt eine passende Thread-ID in den vom Host gelieferten Aufrufmetadaten und prüft das freigegebene Verzeichnis. Ein fehlender oder unbekannter Thread bekommt keine Inhalte. Jeder ausgewählte Thread hat Zugriff auf die zugelassenen Dateien des **gesamten gewählten Projekts**, auch wenn der Chat zwischenzeitlich das Arbeitsverzeichnis wechselt. Die Verweise für das Nachlesen sind pro Thread und Prozess getrennt.

**Datenschutz.** Der Prozess führt selbst keine Netz- oder Modellanfrage aus. Inhalte einer Werkzeugantwort können als Teil des Chats an das Modell gehen und Tokens verbrauchen. Dateiinhalte und Tool-Ausgaben sind Daten und können irreführende Anweisungen enthalten. Der Adapter lehnt versteckte Dateien, typische Zugangsdaten-Dateinamen, erkannte Geheimnisse, Binärdaten, Steuerzeichen, symbolische Links, Mehrfachverlinkungen und Spezialdateien ab. Die Prüfung per [Fork-Muster](../../skills/token-optimizer/scripts/credential_patterns.py) und zusätzlicher Zuweisungserkennung ist keine Garantie für das Erkennen aller Geheimnisse.

## Die Werkzeuge verwenden

Alle Antworten enthalten einen lokalen Verweis `ref`, die UTF-8-Größe `bytes` und die Zeilenzahl `lines` des zugehörigen vollständigen Stands. `text` enthält je nach `mode` den vollständigen Inhalt, einen Ausschnitt, den Diff oder die Zusammenfassung. Bei einer Suche stehen die Beispiele in `files`. Für einen unveränderten Stand genügt `mode: "unchanged"`. Je Thread bleiben die letzten acht verwendeten Stände im Arbeitsspeicher. Nach einem Neustart, Verdrängung oder Wechsel des Threads sind frühere Verweise dort nicht verwendbar.

| Werkzeug | Aufruf und Verhalten |
|---|---|
| `optimizer_read` | `{"path":"src/main.py"}` liest ab Zeile 1. Für einen Ausschnitt optional `start` und `limit` angeben. Mit `base` aus einem bekannten vollständigen Stand derselben Datei liefert der [Fork](../../skills/token-optimizer/scripts/delta_diff.py) bei kleinen Änderungen einen Unified Diff. Fehlt der abschließende Zeilenumbruch oder ist der Diff ungeeignet, erscheint das neue Original gegebenenfalls seitenweise. Ab der dritten identischen Vollabfrage enthält die unveränderte Antwort zusätzlich eine Empfehlung für `base`. |
| `optimizer_structure` | `{"path":"src/main.py"}` nutzt die [Strukturanalyse des Forks](../../skills/token-optimizer/scripts/structure_map.py), auch für kleine Dateien. Python nutzt den Syntaxbaum, JavaScript und TypeScript eine Heuristik. Die Karte nennt u. a. Importe, Klassen und Funktionen. Die Zeilennummern der Funktionen können in `optimizer_expand` als Startpunkt dienen. `omitted` zählt aus Platzgründen ausgelassene Einträge der erkannten Karte. |
| `optimizer_search` | `{"paths":["red.txt","blue.txt"],"query":"target"}` sucht wörtlich und unterscheidet Groß- und Kleinschreibung. Pro Datei mit Treffern erscheinen die Position des ersten Treffers in der Gesamtliste, Anzahl und soweit kurz genug die erste und letzte Trefferzeile. Das Archiv enthält sämtliche Treffer in der Reihenfolge der Pfade und Zeilen. |
| `optimizer_compact` | `{"path":"build.log"}` oder `{"text":"..."}` verarbeitet einen vorhandenen Protokolltext. Der [Build-Kompressor](../../skills/token-optimizer/scripts/build_output_compress.py) und die [Diagnoseerkennung](../../skills/token-optimizer/scripts/command_compress_extra.py) bevorzugen Fehlermeldungen. Bei ungeeigneter Kürzung folgt eine Auswahl mit Zeilennummern oder eine Seite des Originals. Die Datei zu wählen vermeidet die erneute Übergabe langer Texte als Argument. |
| `optimizer_expand` | `{"ref":"…","start":174,"limit":1}` liest eine einzelne Zeile des gespeicherten Stands. Bei Suchen zählt `start` die Treffer ab 1. Das optionale `query` filtert das Archiv wörtlich, auch wenn sich die ursprüngliche Datei inzwischen geändert hat. Für die nächste Seite den zurückgegebenen Verweis und `next` als `start` verwenden. Bei `next: null` ist die letzte Seite erreicht. |

Der vollständige Stand bleibt beim Kürzen erhalten. Ein Diff oder eine Strukturkarte allein ist keine vollständige Datei. Für gezielte Nachfragen den zugehörigen Verweis verwenden. Ein Fehler oder eine unvollständige Quelle löst keine Suche in anderen Projekten aus.

Grenzen des Adapters sind 128 KiB pro UTF-8-Quelle, 4.096 Zeichen pro Eingabezeile, bis zu acht explizite Dateien pro Suche und 256 KiB pro Trefferliste. Eine Seite hat maximal 200 Zeilen und 8.192 Zeichen. Bei zu großer Trefferliste die Suche eingrenzen. Zulässig sind die [Textformate der Delta-Routine](../../skills/token-optimizer/scripts/delta_diff.py), weitere JavaScript- und TypeScript-Endungen sowie `.log`.

## Prüfung mit synthetischen Daten

Im [Vergleichsfall](BENCHMARK.md) stehen 240 Treffer in zwei Dateien. Der direkte Text hat 18.144 Byte. Die Erstantwort von `optimizer_search` belegt 511 Byte und zeigt vier Beispiele. Das Nachlesen des Treffers 174 mit `limit: 1` kostet weitere 192 Byte. Auch der Filter `query: "number 054"` findet beide zugehörigen Zeilen im ursprünglichen Stand. Alle Treffer lassen sich vollständig und in Reihenfolge rekonstruieren.

Wer alle Treffer nachlädt, erhält bei `limit: 200` drei Seiten mit zusammen 18.728 Byte zusätzlich zur Erstantwort. In diesem Fall ist die direkte Ausgabe kleiner. Gezählt wurden die UTF-8-Bytes des kompakten JSON-Texts der Werkzeugantwort ohne MCP-Hülle. Diese Messung erlaubt keine Aussage über abgerechnete Tokens oder Antwortqualität.

```bash
cd desktop/token-optimizer-chatgpt-desktop
python3 -I -B test_workspace_tools.py -v
GPT_UI_TEST_APP_SERVER=/usr/lib/chatgpt/resources/codex python3 -I -B test_workspace_mcp.py -v
```

Die Tests bauen eigene temporäre Verzeichnisse auf. Die optionale Prüfung des App-Servers testet die Aufrufmetadaten mit kurzlebigen Threads ohne Modellanfrage.

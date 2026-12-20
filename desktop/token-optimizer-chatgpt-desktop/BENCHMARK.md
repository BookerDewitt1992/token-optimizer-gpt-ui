# Was der Codex-Kompressor im Beispiel einspart und weglässt

Am 20.12.2026 ergaben drei Läufe mit Python 3.14.10, Git 2.56.1, GNU grep 3.12-modified und GNU coreutils 9.12 identische Größen. Für die Wiederholung im Repository genügt dieser Befehl.

```bash
python3 -I -B desktop/token-optimizer-chatgpt-desktop/benchmark.py
```

[benchmark.py](benchmark.py) startet jeden der vier fest vorgegebenen Lesebefehle einmal direkt und einmal über die echte Umschreibung und Ausführung in [codex_command_compress.py](../../skills/token-optimizer/scripts/codex_command_compress.py). Jedes Mal entstehen ein neues Testverzeichnis mit eigenem Git-Repository, zwei Textdateien mit je 120 Treffern und ein leeres Codex-Profil unter `/tmp`. Nach dem Lauf wird diese Testumgebung entfernt. Weder ein Modell noch ein installierter Hook ist erforderlich.

| Testfall | Bytes auf stdout, direkt → komprimiert | Zeilen, direkt → komprimiert | Was in der komprimierten Ansicht sichtbar bleibt |
|---|---:|---:|---|
| `git status` | 4.886 → 2.783 | 191 → 5 | Branch, 180 von 180 vorgemerkten Dateinamen, eine neue Datei und die beiden Gruppengrößen |
| `grep -n target red.txt blue.txt` | 18.144 → 851 | 240 → 10 | Beide Dateinamen und die Gesamtzahl. Nur 6 von 240 vollständigen Treffern bleiben direkt lesbar. |
| `wc -l red.txt` | 12 → 12 | 1 → 1 | Unverändert einschließlich Dateiname und Anzahl |
| `wc -l missing.txt` | 0 → 0 | 0 → 0 | Exitcode 1, unveränderter Fehlertext mit 43 Byte auf stderr |

Die Messung zählt die Archivverweise in der gekürzten Ansicht mit. Bei den beiden gekürzten Ausgaben prüft der Test, dass sich hinter dem Verweis die vollständige Ausgabe bytegleich mit den Zugriffsrechten `0600` befindet. Bei allen vier Fällen müssen Fehlerkanal und Rückgabecode erhalten bleiben. Abweichende Versionen der Systemprogramme können andere Textlängen liefern.

Die Suche spart hier viele Bytes, verbirgt aber **234 vollständige Treffer**. Wer einen davon zur Lösung braucht, muss das Archiv erneut lesen. Die Messung erfasst weder diesen Folgeaufwand noch die Güte einer Modellantwort. Der Fork nutzt intern eine [Tokenschätzung](../../skills/token-optimizer/scripts/token_estimate.py). Aus diesem Test lassen sich keine gemessenen Token-, Geld- oder Abolimit-Einsparungen ableiten.

## Projektwerkzeug aus Phase 3

[optimizer_search und optimizer_expand](WORKSPACE_TOOLS.md#prüfung-mit-synthetischen-daten) erlauben für dieselben beiden Dateien gezielten Zugriff auf alle 240 Treffer. Der Test prüft auch den Mehraufwand beim vollständigen Nachlesen.

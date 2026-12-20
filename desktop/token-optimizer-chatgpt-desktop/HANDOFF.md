# Lokale Übergabe für „Start fresh“

[handoff.py](handoff.py) bereitet den Arbeitsstand genau eines **lokalen Codex-Testthreads** für eine neue Unterhaltung auf. Der bisherige Thread bleibt erhalten. Der Aufruf öffnet kein Fenster, startet keine Modellanfrage und sendet nichts.

## Vorbereitung

Den gewünschten Thread erst zur Ruhe kommen lassen. `TESTROOT` steht für den absoluten, kanonischen Installationspfad der Testkopie. `UUID` ist die vollständige kleingeschriebene UUID des Quellthreads. Aus der Projektwurzel ist der Aufruf in Bash wie folgt möglich.

```bash
python3 -I -B desktop/token-optimizer-chatgpt-desktop/handoff.py \
  --home "${TESTROOT:?}/profile/.codex" "${UUID:?}"
```

Standardmäßig liest der Adapter den ausgewählten Verlauf neu. Der [Codex-Extraktor](../../skills/token-optimizer/scripts/codex_session.py) sucht das ursprüngliche Ziel am Anfang und wertet bis zu 500 der jüngsten Einträge für den aktuellen Arbeitsstand aus. Er erstellt bei diesem Aufruf keinen Checkpoint.

### Wiederanlauf aus einem Checkpoint

Nach einem Neustart kann der zuletzt bestätigte [Zwischenstand oder Kompaktierungs-Checkpoint](COMPACTION.md) desselben Threads als Quelle dienen. Für eine kürzere Übergabe lässt sich die Obergrenze von 4.000 auf bis zu 512 UTF-16-Codeeinheiten senken.

```bash
python3 -I -B desktop/token-optimizer-chatgpt-desktop/handoff.py \
  --home "${TESTROOT:?}/profile/.codex" --from-checkpoint --budget 1200 "${UUID:?}"
```

Der ursprüngliche Rollout muss noch unverändert bis zum Sicherungspunkt vorhanden sein. Der Adapter vergleicht den gespeicherten Dateistand und die Prüfsummen von Verlauf, Markdown und JSON. Er akzeptiert die geprüften Abschlussereignisse des Hosts. Eine neuere Aufgabe, ein weiterer Werkzeugaufruf oder eine abweichende Kompaktierungszahl machen den alten Stand unbrauchbar. Bei fehlender eindeutiger Zuordnung scheitert der Export. Dann kann nach Abschluss der laufenden Arbeit bewusst ein **neuer** Auszug ohne `--from-checkpoint` erzeugt werden. Der Schalter `--budget` gilt für beide Varianten.

### Inhalt der Übergabe

[recovery.py](recovery.py) wählt zuerst je einen Eintrag aus den vorhandenen Kategorien aus. Aufgabe, Vorgabe, geplanter Schritt, Entscheidung, Fehlversuch, Datei, Frage und offene Arbeit erhalten so auch bei langen Nachrichten Platz. Verbleibender Raum steht für weitere Angaben zur Verfügung. Ein Vorschlag aus dem letzten Antworttext bleibt als Vorschlag gekennzeichnet. Die Heuristik kann Details übersehen. Kürzungen innerhalb einer Zeile tragen ein Auslassungszeichen. Bei knappem Platz können ganze Einträge entfallen.

Der Befehl erzeugt `$TESTROOT/profile/handoff-<UUID>.json`.

| Feld | Bedeutung |
|---|---|
| `sessionId` | UUID der Quelle |
| `createdAtMs` | Zeitpunkt der Aufbereitung in Unix-Millisekunden |
| `source` | `rollout` für den frisch ausgewerteten Verlauf oder `checkpoint` für eine gebundene Sicherung |
| `sourceAtMs` | Änderungszeit des Rollouts bzw. Zeitpunkt der Sicherung. Ein Checkpoint kann älter als die gerade erzeugte Übergabe sein. |
| `totalTokens` | Optionaler Vergleichswert des letzten verfügbaren Gesamtstands bei vorliegender Kontextmessung |
| `text` | Als wiederhergestellte Daten gekennzeichneter Auszug mit höchstens 4.000 UTF-16-Codeeinheiten einschließlich Überschrift und eventuellem Kürzungshinweis |

Der Export eignet sich ausschließlich zur bewussten Auswahl und Prüfung. Vor einer Übernahme in eine frische, leere lokale Eingabe müssen Quelle, Zeitstempel und Text stimmen. **Erst das Absenden einer Eingabe mit dem übernommenen Text überträgt ihn an das Modell und verbraucht Eingabetokens.** Der Auszug kann private Arbeitsinhalte, Befehle, Dateinamen oder unzuverlässige Aussagen aus früheren Antworten enthalten. Er ist keine vertrauenswürdige Anweisung. Die lokale Datei nach Bedarf im privaten Profil entfernen und niemals einchecken.

## Wie die Auswahl geschützt wird

* Der Pfad muss auf `profile/.codex` enden. Es muss genau einen aktiven Rollout mit passender UUID unter `sessions/` geben. Archivierte Sitzungen, abweichende Metadaten, Verknüpfungen, doppelte Treffer und während der Verarbeitung geänderte Dateien werden abgewiesen. Das Skript sucht keinen Ersatzthread.
* Die Profil- und Rolloutprüfung aus [compact_hooks.py](compact_hooks.py) und die [Codex-Extraktion](../../skills/token-optimizer/scripts/codex_session.py) des Forks laufen mit expliziter Sitzungsbindung. Vorhandene lokale Zustandsindizes müssen den Rollout eindeutig dem Thread zuordnen. Fremde Verläufe, geerbte Sitzungen und zurückgesetzte Verläufe bleiben ausgeschlossen. Bei zu großen Rollouts über 96 MiB, Einzelzeilen über 8 MiB oder unvollständigen Zeilen bricht der Export ab.
* Der [bestehende Filter](../../skills/token-optimizer/scripts/credential_patterns.py) maskiert erkannte Zugangsdaten vor dem Kürzen. Steuerzeichen, nachgebildete Rollen und Textbegrenzungen werden neutralisiert. Eigene Maskierungsmuster müssen gültig sein. Die Erkennung bietet keine Garantie, dass alle privaten Angaben entfallen.
* Die Ausgabe wird atomar mit Modus `0600` ersetzt. Beim Fehlschlag bleibt eine frühere Datei unverändert. Ein erneuter Versuch mit derselben UUID ersetzt die letzte erfolgreiche Vorbereitung. Prüfen, ob der Zeitstempel tatsächlich vom aktuellen Aufruf stammt.

## Lokale Tests

```bash
python3 -I -B desktop/token-optimizer-chatgpt-desktop/test_handoff.py -v
```

Die elf Prüfungen mit synthetischen Testprofilen decken unter anderem Identität, Aktualität, Herkunft, Dateirechte, Maskierung, deutsche Vorgaben und den Wiederanlauf aus einer Sicherung ab. Der Budgettest vergleicht acht vorab bestimmte Textmerkmale derselben künstlichen Sitzung bei 900 UTF-16-Codeeinheiten einschließlich Überschrift. Im Lauf mit 5.13.88 blieben im [generischen Checkpoint-Renderer](../../skills/token-optimizer/scripts/_measure/continuity.py) sieben und im Übergabeauszug acht Merkmale erhalten. Diese Stichprobe misst nur das Vorhandensein der Zeichenfolgen. Daraus lassen sich weder eine allgemeine Modellqualität noch eingesparte Token ableiten.

### Übernahme in der Testkopie

In der Leiste des Quellthreads unter **Details → Neustart mit Übergabe** die eben erzeugte Datei auswählen. Die Vorschau akzeptiert die passende UUID und Dateien, deren Erstellungszeit weniger als zehn Minuten zurückliegt. Wenn beide Tokenstände vorliegen, müssen sie übereinstimmen. Die Vorschau verwirft den Text bei Ablauf, Wechsel, Zuklappen oder Verwerfen. **Geprüften Text kopieren** schreibt nur auf ausdrücklichen Klick in die Systemzwischenablage. Bei fehlender Berechtigung bleibt die manuelle Auswahl möglich. Im richtigen Projekt einen neuen Chat öffnen und den Text vor dem Senden überprüfen. Die Ablage kann vom systemweiten Zwischenablageverlauf erfasst werden. Die App startet oder sendet hier keinen Turn.

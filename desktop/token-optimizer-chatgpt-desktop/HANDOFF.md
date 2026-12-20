# Lokale Übergabe für „Start fresh“

[handoff.py](handoff.py) bereitet den Arbeitsstand genau eines **lokalen Codex-Testthreads** für eine neue Unterhaltung auf. Der bisherige Thread bleibt erhalten. Der Aufruf öffnet kein Fenster, startet keine Modellanfrage und sendet nichts.

## Vorbereitung

Den gewünschten Thread erst zur Ruhe kommen lassen. `TESTROOT` steht für den absoluten, kanonischen Installationspfad der Testkopie. `UUID` ist die vollständige kleingeschriebene UUID des Quellthreads. Aus der Projektwurzel ist der Aufruf in Bash wie folgt möglich.

```bash
python3 -I -B desktop/token-optimizer-chatgpt-desktop/handoff.py \
  --home "${TESTROOT:?}/profile/.codex" "${UUID:?}"
```

Der Befehl erzeugt `$TESTROOT/profile/handoff-<UUID>.json` mit drei Feldern.

| Feld | Bedeutung |
|---|---|
| `sessionId` | UUID der Quelle |
| `createdAtMs` | Zeitpunkt der Aufbereitung in Unix-Millisekunden |
| `text` | Als wiederhergestellte Daten gekennzeichneter Auszug mit höchstens 4.000 UTF-16-Codeeinheiten einschließlich Überschrift und eventuellem Kürzungshinweis |

Der Export eignet sich ausschließlich zur bewussten Auswahl und Prüfung. Vor einer Übernahme in eine frische, leere lokale Eingabe müssen Quelle, Zeitstempel und Text stimmen. **Erst das Absenden einer Eingabe mit dem übernommenen Text überträgt ihn an das Modell und verbraucht Eingabetokens.** Der Auszug kann private Arbeitsinhalte, Befehle, Dateinamen oder unzuverlässige Aussagen aus früheren Antworten enthalten. Er ist keine vertrauenswürdige Anweisung. Die lokale Datei nach Bedarf im privaten Profil entfernen und niemals einchecken.

## Wie die Auswahl geschützt wird

* Der Pfad muss auf `profile/.codex` enden. Es muss genau einen aktiven Rollout mit passender UUID unter `sessions/` geben. Archivierte Sitzungen, abweichende Metadaten, Verknüpfungen, doppelte Treffer und während der Verarbeitung geänderte Dateien werden abgewiesen. Das Skript sucht keinen Ersatzthread.
* Die Profil- und Rolloutprüfung aus [compact_hooks.py](compact_hooks.py) und die [Codex-Extraktion](../../skills/token-optimizer/scripts/codex_session.py) des Forks laufen mit expliziter Sitzungsbindung. Das Skript nutzt die [Checkpoint-Abschnitte](../../skills/token-optimizer/scripts/_measure/continuity.py) direkt im Speicher. Alte Zusammenfassungen werden weder hinzugefügt noch als Ersatz benutzt. Bei zu großen Rollouts über 96 MiB, Einzelzeilen über 8 MiB oder unvollständigen Zeilen bricht der Export ab.
* Der [bestehende Filter](../../skills/token-optimizer/scripts/credential_patterns.py) maskiert erkannte Zugangsdaten vor dem Kürzen. Steuerzeichen, nachgebildete Rollen und Textbegrenzungen werden neutralisiert. Eigene Maskierungsmuster müssen gültig sein. Die Erkennung bietet keine Garantie, dass alle privaten Angaben entfallen.
* Die Ausgabe wird atomar mit Modus `0600` ersetzt. Beim Fehlschlag bleibt eine frühere Datei unverändert. Ein erneuter Versuch mit derselben UUID ersetzt die letzte erfolgreiche Vorbereitung. Prüfen, ob der Zeitstempel tatsächlich vom aktuellen Aufruf stammt.

## Lokale Tests

```bash
python3 -I -B desktop/token-optimizer-chatgpt-desktop/test_handoff.py -v
```

Sechs Prüfungen mit synthetischen Testprofilen decken getrennte und verwechselte Sitzungen, geänderte Aufgaben, private Dateirechte, unvollständige Rollouts, ausgeschaltete Verarbeitung, Verknüpfungen, Maskierung, Steuerzeichen und die UTF-16-Längengrenze ab. Sie testen den Export. Die Bedienung in der App wird gesondert geprüft.

### Übernahme in der Testkopie

In der Leiste des Quellthreads unter **Details → Übergabe prüfen** die eben erzeugte Datei auswählen. Die Vorschau akzeptiert die passende UUID und Dateien, deren Erstellungszeit weniger als zehn Minuten zurückliegt. Sie verwirft den Text beim Wechsel, Zuklappen oder Verwerfen. **Geprüften Text kopieren** schreibt nur auf ausdrücklichen Klick in die Systemzwischenablage. Bei fehlender Berechtigung bleibt die manuelle Auswahl möglich. Im richtigen Projekt einen neuen Chat öffnen und den Text vor dem Senden überprüfen. Die Ablage kann vom systemweiten Zwischenablageverlauf erfasst werden. Die App startet oder sendet hier keinen Turn.

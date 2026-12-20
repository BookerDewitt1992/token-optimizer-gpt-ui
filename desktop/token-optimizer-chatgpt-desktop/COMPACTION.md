# Kompaktierung im separaten Testprofil

[compact_hooks.py](compact_hooks.py) exportiert eine Codex-Konfiguration zur Prüfung. Es verändert weder vorhandene Hook-Dateien noch die Codex-Einstellungen. Der Standardexport enthält nur `PreCompact` und `PostCompact`. Beide laufen synchron, starten keine Kompaktierung und geben keinen zusätzlichen Modellkontext aus. Die [Codex-Dokumentation](https://learn.chatgpt.com/docs/hooks) beschreibt, wann die Ereignisse eintreten und welche Hooks eine Freigabe erfordern.

## Export und Reichweite

Der folgende Bash-Befehl zeigt die Konfiguration an. `TESTROOT` muss auf den absoluten, kanonischen Pfad der Testkopie zeigen.

```bash
python3 -I -B desktop/token-optimizer-chatgpt-desktop/compact_hooks.py \
  --print-config --home "${TESTROOT:?}/profile/.codex"
```

Die Befehle enthalten den absoluten Interpreter- und Skriptpfad. `--script` kann beim Erstellen einer Kopie den endgültigen absoluten Pfad zu `compact_hooks.py` vorgeben. [metrics.py](metrics.py) und [recovery.py](recovery.py) müssen im selben Ordner liegen. Die Verzeichnisstruktur bis `../../skills/token-optimizer/scripts` muss erhalten bleiben.

* Die Vorschau allein aktiviert nichts. Die Einträge gehören nach Prüfung ausschließlich in das isolierte `$TESTROOT/profile/.codex/hooks.json`. Vorhandene Einträge erhalten und doppelte Registrierung vermeiden. Codex muss die Einträge selbst erkennen und nach der regulären Prüfung als vertrauenswürdig einstufen.
* Der Hook verlangt, dass `CODEX_HOME` dem exportierten Testpfad entspricht. Ohne gesetztes `CODEX_HOME` gilt `$HOME/.codex`. Der Pfad muss auf `profile/.codex` enden. Eine vorhandene Token-Optimizer-Konfiguration ohne bestätigtes `enterprise_consent_shown` verhindert die Verarbeitung.
* Das zusätzliche Exportargument **`--with-restore`** registriert auch `SessionStart` für `source=compact`. Dieser Modus sendet einen begrenzten Auszug des lokalen Checkpoints als zusätzlichen Kontext mit der nächsten Modellanfrage. Das kann private Sitzungsinhalte übertragen und zusätzliche Eingabetokens verbrauchen. Nur nach bewusster Auswahl nutzen. Ein bereits vorhandener `SessionStart`-Hook des Forks kann selbst eine Wiederherstellung auslösen. Beide Wege nicht parallel aktivieren.
* Zum Deaktivieren nur die hier erzeugten Einträge im Testprofil entfernen und Codex neu laden. Bereits angelegte Checkpoints und Messberichte bleiben lokal. Das Verzeichnis enthält Arbeitsinhalte und gehört nicht in Git.

## Phase 3 · Zwischenstände am Ende einer Antwort

Mit **`--with-progressive`** enthält der Export zusätzlich einen [Stop-Hook](https://learn.chatgpt.com/docs/hooks#stop). Er sichert bei steigender Kontextbelegung einen lokalen Zwischenstand. Er fordert keine weitere Antwort an, startet keine Kompaktierung und fügt dem Modellkontext nichts hinzu. Vor der Aktivierung prüfen, ob bereits ein anderer `Stop`-Hook Checkpoints schreibt.

**`--only-selected`** beschränkt alle exportierten Hooks auf eine bis vier verschiedene lokale Thread-UUIDs. Ohne diese Option gelten die Einträge für das ganze Testprofil. Die Auswahl erfolgt separat von der Messfreigabe der Vorschau. Die Eingabe hat dasselbe Format wie bei `smoke.py --watch-selected`, eine private JSON-Liste mit UUIDs in Kleinschreibung. Bei leerer, doppelter oder ungültiger Auswahl bricht der Export ab.

```bash
python3 -I -B desktop/token-optimizer-chatgpt-desktop/compact_hooks.py \
  --print-config --home "${TESTROOT:?}/profile/.codex" \
  --with-progressive --only-selected < "${AUSWAHL:?}"
```

`AUSWAHL` bezeichnet hier den Pfad zur privaten Liste. Dieser Befehl zeigt nur die Konfiguration. Die Hook-Befehle enthalten SHA-256-Vergleichswerte der ausgewählten IDs, die vor dem Zugriff auf den Verlauf geprüft werden. Sie bleiben bei einer späteren Registrierung in der lokalen Konfiguration erhalten. Änderungen an der Eingabedatei wirken sich erst nach erneutem Export und Austausch der Einträge aus. Die Auswahl ersetzt weder die Prüfung des Testprofils noch die Freigabe durch Codex.

Der Hook verwendet die [Stufen des Forks](../../skills/token-optimizer/scripts/measure.py) bei 20, 35, 50, 65 und 80 Prozent. Ein Sprung von 18 auf 52 Prozent erzeugt genau eine Sicherung für die 50-Prozent-Stufe. Bei einem Rückgang und erneutem Anstieg auf 52 Prozent bleibt es dabei. Nach einer erkannten Kompaktierung beginnt die Stufenfolge mit der nächsten verwertbaren Tokenmeldung erneut.

* Grundlage sind die letzte gemeldete Ein- und Ausgabe sowie die Fenstergröße für den passenden Turn. Eine kumulierte Tokensumme, die geschätzte Größe der Ersatzhistorie oder die Wiederholung der letzten Meldung vor der Kompaktierung reicht dafür nicht aus. Der Hook überspringt rekursive Aufrufe, fehlende oder abweichende Turn-IDs und unvollständige Verläufe. Bei verzögertem Schreiben kann eine Stufe deshalb erst bei einer späteren Antwort gesichert werden.
* Die [Sicherungsroutine des Forks](../../skills/token-optimizer/scripts/_measure/continuity.py) schreibt die Zwischenstände unter der tatsächlichen Thread-UUID. Die Dateien unterliegen den Aufbewahrungsregeln der Engine. Die Messung kann sie als Checkpoints zählen. Die optionale Wiederherstellung über `SessionStart` bleibt auf das geprüfte Kompaktierungspaar beschränkt.
* `desktop-progress-<UUID>.json` hält die höchste erfolgreich gespeicherte Stufe, die Anzahl der Kompaktierungen, die Dateikennung, die bisherige Länge und einen Vergleichswert über Anfang und Ende des gelesenen Bereichs fest. Die Prüfung erkennt unter anderem einen Dateiaustausch und eine Kürzung unter die gespeicherte Länge. Der Eintrag enthält keinen Nachrichtentext. Checkpoint und Fortschrittsdatei werden jeweils atomar geschrieben. Bei einem Prozessabbruch zwischen beiden Schreibvorgängen kann eine Stufe erneut gesichert werden.

## Ablauf und Grenzen

1. Der Hook akzeptiert nur einen aktiven Rollout unter `sessions/`. Die kanonische UUID aus dem Hook muss mit dem Dateinamen und allen `session_meta`-Datensätzen übereinstimmen. Fehlende, mehrdeutige oder verlinkte Pfade sowie zusammengefügte Verläufe verschiedener Threads werden verworfen. Ein globaler Rückgriff auf die neueste Sitzung entfällt.
2. Vor der Kompaktierung erstellt [compact_capture](../../skills/token-optimizer/scripts/_measure/continuity.py) einen Markdown-Checkpoint mit JSON-Begleitdatei in `$CODEX_HOME/token-optimizer/checkpoints/`. Die vorhandene [Codex-Extraktion](../../skills/token-optimizer/scripts/codex_session.py) und [Maskierung](../../skills/token-optimizer/scripts/credential_patterns.py) wirken auf lokale Arbeitsinhalte. Mustererkennung kann vertrauliche Inhalte übersehen. Eine defekte Maskierung verhindert die Übernahme. Oberhalb von 96 MiB verwendet der Fork einen inhaltsreduzierten Index. Für solche Rollouts überspringt der Hook die Sicherung.
3. Der Bericht `desktop-compact-<UUID>.json` speichert pro Sitzung das jüngste Paar. Dateisystemidentität, Sitzung, Turn und Auslöser müssen zusammenpassen. Erst wenn der [Codex-Parser](../../skills/token-optimizer/scripts/_measure/codex_quality.py) genau eine neue Kompaktierung erkennt, wird `after` gefüllt. Bei einer passenden PostCompact-Meldung vor dem Rollout-Eintrag bleibt `after` leer und `pending` wird gesetzt. Der nächste passende PostCompact- oder SessionStart-Aufruf prüft die tatsächliche Grenze erneut. Das Paar `compacted` und `context_compacted` zählt einmal. Der allgemeine Claude-Zähler würde hier unter Umständen einen weiteren Schritt addieren.
4. `context_source` kennzeichnet die Herkunft der Kontextgröße. `last_token_usage` setzt einen passenden Messwert mit Fenstergröße voraus. `replacement_estimate` bezeichnet eine Schätzung aus der Länge der Ersatzhistorie. Eine kumulierte Tokensumme allein liefert keine Kontextgröße. `resource_health` und `grade` bleiben ohne Nachrichten, Fenstergröße oder gemessene Kontextgröße unbekannt. Die Bewertung ist eine Heuristik. Die Differenz der Kontextgrößen gilt nicht als gesparte Nutzung.
5. Mit der optionalen Wiederherstellung wird der passende Checkpoint innerhalb von zehn Minuten höchstens einmal freigegeben. Die Sicherung erfasst neben der Dateikennung die Länge und die SHA-256-Prüfsumme des gesamten bisherigen Rollouts sowie getrennte Prüfsummen für das Markdown und die strukturierte JSON-Datei der Engine. Bei fehlender Zuordnung, verändertem Inhalt oder einer neuen Aufgabe entfällt die Übernahme. Die Prüfsummen schützen vor Verwechslung und Dateiveränderung. Wer alle privaten Dateien einschließlich der Zustandsdatei verändern kann, kann auch die Prüfsummen ersetzen.
6. Der [Wiederherstellungsadapter](recovery.py) wählt aus den strukturierten Angaben unter einem festen Budget von 4.000 UTF-16-Codeeinheiten einschließlich Kennzeichnung aus. Er nutzt die Maskierung und `_neutralize_recovered_body` des Forks. Aufgabe, Vorgaben, nächste Schritte, Entscheidungen, Fehler, bearbeitete Dateien und offene Fragen teilen sich den verfügbaren Platz. Die Zusammenfassung des Hosts bleibt unverändert. Der zusätzliche Kontext wird ausschließlich für `SessionStart` mit `source=compact` bereitgestellt. Für den bewussten manuellen Wiederanlauf gibt es [handoff.py --from-checkpoint](HANDOFF.md#wiederanlauf-aus-einem-checkpoint).

Im geprüften Codex-Build kann die manuelle Kompaktierung den nächsten Turn bereits eröffnet haben, wenn `SessionStart` eintrifft. Der Adapter erkennt die Zusammenfassung des Hosts vor dem Kompaktierungsmarker und die anschließenden Statusmeldungen. Beim manuellen Weg akzeptiert er zusätzlich den Beginn genau eines weiteren Turns vor dessen erster Eingabe. Bei der automatischen Kompaktierung traf die Wiederherstellung noch im laufenden Turn ein. Eine spätere Nachricht oder ein neuer Tool-Aufruf verhindert die Wiedergabe. Die Host-Zusammenfassung wird nicht in den Auszug kopiert.

Die Verarbeitung ist auf 20 Sekunden pro Ereignis beschränkt. Der Adapter sperrt die Daten pro Sitzung. Bei unbrauchbaren Eingaben oder Fehlern bleibt der Host handlungsfähig. Ein übersprungener Hook setzt keine Erfolgsmarkierung. Es gibt keinen automatischen Eingriff in Berechtigungen, Limits oder Modellwahl.

## Nachweis

```bash
GPT_UI_TEST_APP_SERVER=/usr/lib/chatgpt/resources/codex \
  python3 -I -B desktop/token-optimizer-chatgpt-desktop/test_compact_hooks.py -v
```

Die erweiterte Prüfung umfasst [20 Tests](test_compact_hooks.py). Ohne `GPT_UI_TEST_APP_SERVER` wird nur der Registrierungstest übersprungen.

Der Registrierungstest startet einen isolierten [App-Server über stdio](https://learn.chatgpt.com/docs/app-server), sendet `initialize`, `initialized` und `hooks/list` und prüft alle vier Einträge mit aktivem Auswahlfilter auf den Status `untrusted`. Keine Anmeldung, Freigabe oder Modellanfrage. Die anderen Tests rufen die exportierten Befehle direkt mit künstlichen Ereignissen auf. Sie prüfen unter anderem parallele Threads, gleichzeitige Zustellung, exakte Schwellen, Stufensprünge, den Neustart der Stufenfolge, die Thread-Auswahl, Opt-out, Manipulation, Maskierung und die einmalige Übergabe. Der zusätzliche [Hosttest](test_host_cycle.py) prüft beide Abläufe mit dem gebündelten Codex und einem lokalen Testanbieter im isolierten Netzwerk. Er bestätigte den Export nach dem Stop-Hook und die Übernahme von Ziel und Entscheidung in die Folgeanfrage. Das Verhalten im angemeldeten Desktop mit einem echten Modell bleibt offen.

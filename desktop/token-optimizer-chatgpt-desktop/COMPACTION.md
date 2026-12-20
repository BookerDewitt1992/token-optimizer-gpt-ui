# Kompaktierung im separaten Testprofil

[compact_hooks.py](compact_hooks.py) exportiert eine Codex-Konfiguration zur Prüfung. Es verändert weder vorhandene Hook-Dateien noch die Codex-Einstellungen. Der Standardexport enthält nur `PreCompact` und `PostCompact`. Beide laufen synchron, starten keine Kompaktierung und geben keinen zusätzlichen Modellkontext aus. Die [Codex-Dokumentation](https://learn.chatgpt.com/docs/hooks) beschreibt, wann die Ereignisse eintreten und welche Hooks eine Freigabe erfordern.

## Export und Reichweite

Der folgende Bash-Befehl zeigt die Konfiguration an. `TESTROOT` muss auf den absoluten, kanonischen Pfad der Testkopie zeigen.

```bash
python3 -I -B desktop/token-optimizer-chatgpt-desktop/compact_hooks.py \
  --print-config --home "${TESTROOT:?}/profile/.codex"
```

Die Befehle enthalten den absoluten Interpreter- und Skriptpfad. `--script` kann beim Erstellen einer Kopie den endgültigen absoluten Pfad zu `compact_hooks.py` vorgeben. Die Verzeichnisstruktur bis `../../skills/token-optimizer/scripts` muss erhalten bleiben.

* Die Vorschau allein aktiviert nichts. Die Einträge gehören nach Prüfung ausschließlich in das isolierte `$TESTROOT/profile/.codex/hooks.json`. Vorhandene Einträge erhalten und doppelte Registrierung vermeiden. Codex muss die Einträge selbst erkennen und nach der regulären Prüfung als vertrauenswürdig einstufen.
* Der Hook verlangt, dass `CODEX_HOME` dem exportierten Testpfad entspricht. Ohne gesetztes `CODEX_HOME` gilt `$HOME/.codex`. Der Pfad muss auf `profile/.codex` enden. Eine vorhandene Token-Optimizer-Konfiguration ohne bestätigtes `enterprise_consent_shown` verhindert die Verarbeitung.
* Das zusätzliche Exportargument **`--with-restore`** registriert auch `SessionStart` für `source=compact`. Dieser Modus sendet einen begrenzten Auszug des lokalen Checkpoints als zusätzlichen Kontext mit der nächsten Modellanfrage. Das kann private Sitzungsinhalte übertragen und zusätzliche Eingabetokens verbrauchen. Nur nach bewusster Auswahl nutzen. Ein bereits vorhandener `SessionStart`-Hook des Forks kann selbst eine Wiederherstellung auslösen. Beide Wege nicht parallel aktivieren.
* Zum Deaktivieren nur die hier erzeugten Einträge im Testprofil entfernen und Codex neu laden. Bereits angelegte Checkpoints und Messberichte bleiben lokal. Das Verzeichnis enthält Arbeitsinhalte und gehört nicht in Git.

## Ablauf und Grenzen

1. Der Hook akzeptiert nur einen aktiven Rollout unter `sessions/`. Die kanonische UUID aus dem Hook muss mit dem Dateinamen und dem ersten `session_meta`-Datensatz übereinstimmen. Fehlende, mehrdeutige oder verlinkte Pfade werden verworfen. Ein globaler Rückgriff auf die neueste Sitzung entfällt.
2. Vor der Kompaktierung erstellt [compact_capture](../../skills/token-optimizer/scripts/_measure/continuity.py) einen Markdown-Checkpoint mit JSON-Begleitdatei in `$CODEX_HOME/token-optimizer/checkpoints/`. Die vorhandene [Codex-Extraktion](../../skills/token-optimizer/scripts/codex_session.py) und [Maskierung](../../skills/token-optimizer/scripts/credential_patterns.py) wirken auf lokale Arbeitsinhalte. Mustererkennung kann vertrauliche Inhalte übersehen. Eine defekte Maskierung verhindert die Übernahme. Oberhalb von 96 MiB verwendet der Fork einen inhaltsreduzierten Index. Für solche Rollouts überspringt der Hook die Sicherung.
3. Der Bericht `desktop-compact-<UUID>.json` speichert pro Sitzung das jüngste Paar. Dateisystemidentität, Sitzung, Turn und Auslöser müssen zusammenpassen. Erst wenn der [Codex-Parser](../../skills/token-optimizer/scripts/_measure/codex_quality.py) genau eine neue Kompaktierung erkennt, wird `after` gefüllt. Ein verzögert geschriebener Rollout kann das Feld leer lassen. Das Paar `compacted` und `context_compacted` zählt einmal. Der allgemeine Claude-Zähler würde hier unter Umständen einen weiteren Schritt addieren.
4. `context_source` kennzeichnet die Herkunft der Kontextgröße. Nach einer Kompaktierung kann die Zahl aus der Länge der Ersatzhistorie geschätzt sein. `resource_health` und `grade` bleiben ohne Nachrichten, Fenstergröße oder Kontextgröße unbekannt. Die Bewertung ist eine Heuristik. Die Differenz der Kontextgrößen gilt nicht als gesparte Nutzung.
5. Mit der optionalen Wiederherstellung wird der passende Checkpoint innerhalb von zehn Minuten höchstens einmal freigegeben. Der Adapter prüft den Dateinamen, den gespeicherten SHA-256-Wert und die aktuelle Anzahl der Kompaktierungen. Er verwendet die Maskierung und die Schutzfunktion `_neutralize_recovered_body` des Forks und beschränkt den Text auf 4.000 Zeichen zuzüglich Kennzeichnung und möglichem Kürzungshinweis. Fremde Sitzungen, ältere Sicherungen sowie neue Starts oder normale Wiederaufnahmen erhalten diesen Auszug nicht.

Die Verarbeitung ist auf 20 Sekunden pro Ereignis beschränkt. Der Adapter sperrt die Daten pro Sitzung. Bei unbrauchbaren Eingaben oder Fehlern bleibt der Host handlungsfähig. Ein übersprungener Hook setzt keine Erfolgsmarkierung. Es gibt keinen automatischen Eingriff in Berechtigungen, Limits oder Modellwahl.

## Nachweis

```bash
GPT_UI_TEST_APP_SERVER=/usr/lib/chatgpt/resources/codex \
  python3 -I -B desktop/token-optimizer-chatgpt-desktop/test_compact_hooks.py -v
```

Am 20.12.2026 bestanden [alle acht Tests](test_compact_hooks.py) sowohl mit der gebündelten Runtime `0.179.0-alpha.5.1` als auch mit dem separat beobachteten App-Server-Binary `0.177.3`. Ohne `GPT_UI_TEST_APP_SERVER` wird nur der Registrierungstest übersprungen.

Der Registrierungstest startet je einen isolierten [App-Server über stdio](https://learn.chatgpt.com/docs/app-server), sendet `initialize`, `initialized` und `hooks/list` und prüft die drei Einträge auf den Status `untrusted`. Keine Anmeldung, Freigabe oder Modellanfrage. Die anderen Tests rufen die exportierten Befehle direkt mit künstlichen Ereignissen auf. Sie prüfen parallele Threads, Wiederholung, falsche Identität, Opt-out, Manipulation, Maskierung und die einmalige Übergabe. Das Verhalten bei einer realen automatischen Kompaktierung der angemeldeten Desktop-App bleibt offen.

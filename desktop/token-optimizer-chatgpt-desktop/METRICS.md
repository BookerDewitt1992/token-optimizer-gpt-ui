# Lokale Messdaten für die Statusleiste

Die Leiste unterscheidet den lokalen Codex-Thread vom normalen ChatGPT-Chat. Die zusätzliche Messdatei ist freiwillig. Sie enthält eine Thread-ID, gegebenenfalls den Git-Branch und aggregierte Messwerte. Behandle sie als privat. Die Messprozesse stellen keine Modellanfragen und starten weder einen Server noch einen Browser.

## Testprofil

Die folgenden Befehle verwenden das separate Testprofil aus [INSTALL_CHATGPT_DESKTOP.md](../../INSTALL_CHATGPT_DESKTOP.md). Im Repository die beiden Platzhalter durch den absoluten Pfad zum Testverzeichnis und die UUID des **aktuellen lokalen Codex-Threads im Testprofil** ersetzen. Die Beispiele verwenden Fish.

```fish
set lab /absoluter/pfad/token-optimizer-lab
set thread THREAD-UUID
set adapter desktop/token-optimizer-chatgpt-desktop
env HOME="$lab/profile" CODEX_HOME="$lab/profile/.codex" python3 -I -B "$adapter/metrics.py" "$thread"
env HOME="$lab/profile" CODEX_HOME="$lab/profile/.codex" python3 -I -B "$adapter/publish.py" "$thread"
```

Der zweite Prozess schreibt bei Änderungen genau einen aktuellen Stand in `$lab/profile/.codex/token-optimizer-ui/<UUID>.json`. Über das Qualitätssymbol der Statusleiste oder unter **Details → Messdatei verbinden** diese einzelne Datei auswählen. Die Auswahl erfordert keine Verzeichnisfreigabe. Ein Handle erlaubt der Leiste wiederholtes Lesen, solange die App dies unterstützt. Der einfache Dateiauswahldialog liefert nur einen einmaligen Stand. Bei Wechsel des Threads erneut auswählen. Treffen mehrere Änderungen während eines Lesevorgangs ein, liest der Adapter danach den jüngsten Stand erneut.

Mit `publish.py --once --quality UUID` wird stattdessen eine private `Tokenstand.json` direkt im Home des Testprofils angelegt. Eine vorhandene Datei bleibt unberührt. Die Einzeldatei bleibt auch nach dem Ende des Prozesses bestehen. Für beide Namen prüft die Leiste Zieldatei, Größe, Status und Identität des geöffneten Threads. Die Messdatei ist vom umfassenderen `dashboard.json` getrennt.

Strg+C beendet den Prozess. Er räumt bei normalem Ende, SIGINT, SIGTERM und SIGHUP eigene Dateien auf. Nach Stromausfall oder SIGKILL können private Dateien verbleiben. Der Ordner hat Modus `0700`, die Dateien `0600`. Ein exklusiver Lock je Thread gestattet parallele Sitzungen. Änderungen ersetzen die bisherige JSON-Datei atomar. Der Prozess überträgt keine Rollouts, Tool-Ausgaben, Zugangsdaten, Modellantworten, Pfade oder Kontodaten an den Renderer. Vor dem Ersetzen und Aufräumen vergleicht der laufende Export Dateikennung, Größe und Änderungszeit. Er lehnt zwischenzeitlich erkannte Fremdänderungen ab.

## Optionale Bewertung des lokalen Kontexts

Im Einzelfall kann die [Startoption](../../INSTALL_CHATGPT_DESKTOP.md#optionale-startbewertung-für-einen-freigegebenen-einzelchat) die bereits freigegebene Sitzung pro Start neu bewerten. Der Anker ist der SHA-256-Prüfwert der vollständigen privaten `Tokenstand.json`. Vor dem Öffnen prüft der Adapter den Anker, die eindeutige Dateizuordnung einschließlich archivierter Sitzungen und die vorhandenen SQLite-Indizes. Er vergleicht Thread und Startzeit im Sitzungsheader, prüft die Zuordnung nach der Berechnung erneut und liest keine weiteren Verläufe. Ein ungültiger Index oder fehlende erforderliche WAL-Begleitdateien führen zum Abbruch dieser Messung.

Die temporäre Vorschau erhält nur einen Vergleichswert für die Thread-ID, drei Vergleichszähler, den Messzeitpunkt und die Qualitätsfelder. Der Renderer entfernt das Metadatenfeld nach dem Einlesen. Der Startwert steht erst nach Abgleich der aktiven Thread-ID zur Verfügung. Beim Wechsel in einen leeren oder anderen Chat wird er dort nicht angezeigt.

Bei `metrics.py --quality UUID` oder `publish.py --quality UUID` verarbeitet die Engine auch die Inhalte des eindeutig zugeordneten lokalen Testverlaufs. Das erfordert eine bewusste Auswahl. Die Auswertung nutzt den [Codex-Parser](../../skills/token-optimizer/scripts/_measure/codex_quality.py) und [compute_quality_score](../../skills/token-optimizer/scripts/_measure/quality_archive.py). Sie startet weder Modellanfragen noch Hooks. Der Unterprozess erhält die schon geprüfte Datei über die Standardeingabe, ein unbenutzbares HOME und die explizite Fenstergröße. Er gibt ausschließlich die benötigten Auswertungsfelder zurück. Identität, Änderungsstand und Messbasis werden vor Übernahme des Ergebnisses geprüft. Die Qualitätsberechnung wird bei Änderungen höchstens einmal in zehn Sekunden neu ausgeführt. Fehlende Voraussetzungen, ein unvollständiger Verlauf oder eine Zeitüberschreitung lassen den Wert offen. Nach einem Modellwechsel wartet die Neuberechnung auf eine passende Tokenmeldung. Bei geänderter Thread-Zuordnung während der Berechnung entfällt der gesamte Stand. Gespeicherte Schätzungen behalten die Kennzeichnung „≈“, sofern die Vergleichskurve im Cache ausgewiesen ist.

Der [Kurvenwähler im Fork](../../skills/token-optimizer/scripts/_measure/audit.py) erkennt `gpt-6-astra`, verfehlt aber versionierte Bezeichnungen wie `gpt-6.3-astra`. Im separaten Messprozess wird der Familienname für solche Astra-Modelle vereinheitlicht. Die Engine verwendet dafür ihre unkalibrierte GPT-5.5-Vergleichskurve. Das Ergebnis trägt `curve: "astra-proxy"` und in der Leiste „≈“. Es beschreibt die geschätzte Ressourcennutzung des Kontexts. Die Modellantwort selbst wird dabei nicht auf Richtigkeit geprüft. Die reine Kontextbelastung im Dashboard orientiert sich unabhängig davon an den Schwellen 50, 70 und 80 Prozent aus `_degradation_band`.

## Laufende Bewertung des gebundenen Chats

Bei [Start mit --watch-quality](../../INSTALL_CHATGPT_DESKTOP.md#laufende-bewertung-des-gebundenen-testchats) übernimmt die Vorschau die Neubewertung automatisch. Sie prüft bei jedem Lesen den aktuellen Lauf, die Bindung und die Zuordnung der drei Vergleichszähler. Einzelheiten zur kurzlebigen, nur lesbaren App-Ressource stehen in der [Architektur](../../ARCHITECTURE.md#renderer). Der alternative Einzelprozess [watch_quality.py](watch_quality.py) braucht weiterhin die Auswahl seiner Datei im Fenster. Die Prüfung der Bindung und des einzigen Verlaufs erfolgt alle zwei Sekunden. Bei Änderungen wird eine zuvor ausgegebene Note zurückgezogen. Die Auswertung nutzt dieselbe Funktion wie die Startmessung und läuft höchstens einmal in zehn Sekunden. Dateien weiterer Threads werden nicht ausgewertet. Änderungen des Ankers, eine zweite Zuordnung oder ein Austausch des Verlaufs stoppen die Messung.

Die manuelle Variante im privaten Ordner `profile/token-optimizer-ui` ist vom Startanker und der regulären Messdatei unter `.codex` getrennt. Der Prozess aktualisiert `checkedAtMs` bei gleichbleibendem Stand alle zehn Sekunden und erhält den Zeitpunkt der Bewertung. Der Renderer akzeptiert die Note für weniger als 30 Sekunden seit der letzten Bestätigung. Neue Live-Zähler müssen zu Kontext, Fenster und Tokensumme passen. Die Datei überschreibt keine Live-Zähler. Nach Übernahme einer Messdatei kann das Trennen die Startnote nicht reaktivieren. Der [Test](test_watch_quality.py) nutzt eine synthetische Sitzung und prüft die Übergabe der Berechnung an den Renderer.

## Mehrere lokale Freigaben

Der [Auswahlmodus](../../INSTALL_CHATGPT_DESKTOP.md#getrennte-freigabe-für-mehrere-testchats) verarbeitet je freigegebener UUID einen einzelnen, eindeutig indexierten Verlauf. Bei identischen Tokenständen in zwei Chats entscheidet zusätzlich der Abgleich der Thread-ID. Ein Fehler oder eine veraltete Bestätigung verwirft die betroffene Bewertung. Beim Wechsel in einen nicht ausgewählten Thread liest die Leiste keinen automatischen Messwert. Die vorher freigegebenen Auswertungen laufen im Hintergrund bis zum Schließen der Vorschau weiter.

Beide laufenden Modi liefern zusätzlich `startedAtMs`, `toolCalls`, `compactions`, `checkpoints` und `checkpointAtMs`. Die Zeit und die beiden Zähler des Verlaufs stammen aus der geprüften Sitzung. Checkpoints werden anhand von Dateinamen und Metadaten ohne Inhaltszugriff gezählt und bei jeder Bestätigung erneut geprüft. Ein geprüftes leeres Verzeichnis ergibt 0. Bei fehlendem Verzeichnis bleibt die Zahl unbekannt. Die Leiste addiert keine überlappenden Zähler und verwirft die Zusatzwerte gemeinsam mit einer nicht mehr passenden Note.

## Optionale lokale Wiederaufnahme

**Tokenstände merken** aktiviert [history.mjs](history.mjs). Ohne diese Einstellung verbleiben Live-Daten im jeweiligen Fenster. Mit ihr speichert der Adapter bis zu 32 Thread-UUIDs, die Beobachtungszeit und sieben numerische Zähler im lokalen Webspeicher des Testprofils. Branches, Kontingente, Dateiinhalte und Qualitätsbewertungen sind ausgenommen. Einträge ab 24 Stunden werden beim nächsten Lese- oder Schreibzugriff verworfen. Abschalten oder ein vom Host gemeldeter Kontowechsel löscht die gespeicherten Zähler. Die Kennzeichnung „Stand“ verweist auf wiederverwendete Werte. Zeitlich neuere Beobachtungen und Kompaktierungen haben Vorrang. Gleichzeitige Schreibzugriffe auf dieselbe UUID sind keine transaktionale Synchronisation.

## Wochenlimit vor der ersten Nachricht

Der [Codex-App-Server](https://learn.chatgpt.com/docs/app-server) trennt den Abruf `account/rateLimits/read` von der Benachrichtigung `account/rateLimits/updated`. In der getesteten Desktop-Version kommt beim Wiederöffnen eines Threads zwar dessen Tokenstand an, die Mitteilung zum Kontingent kann bis zur nächsten Antwort ausbleiben. Eine passive Auswertung von Antworten allein konnte das im Testfenster nicht zuverlässig lösen.

Mit `smoke.py --wayland --online --read-limits` startet [quota.py](quota.py) deshalb einen kurzlebigen App-Server im selben isolierten Testprofil. Nach dem Handshake folgt genau ein lesender Abruf mit acht Sekunden Zeitbudget. Der Adapter bevorzugt `rateLimitsByLimitId.codex` und akzeptiert als Rückfall das passende einzelne `rateLimits`-Objekt. Er verwirft weitere Kontodaten. Nur Verbrauch, Reset und Beobachtungszeit gelangen je gültigem Fenster als Zahlen in ein inertes Metadatenfeld der temporären Vorschau. Die Leiste entnimmt das Feld einmal beim Start. Dabei lehnt sie über zwei Minuten alte Startdaten ab. Aktuelle Ereignisse ersetzen den Stand. Ein gemeldeter Kontowechsel verwirft ihn. Die Erweiterung sendet weder Prompts noch Anfragen zum Zurücksetzen des Limits.

## Auflösung und Aktualisierung

1. [metrics.py](metrics.py) erwartet eine kleingeschriebene UUID mit Bindestrichen. Das Profil liegt unter `HOME`, standardmäßig in `.codex`. Ungültige Überschreibungen führen zum Abbruch der Auflösung.
2. Ist eine passende `state_<N>.sqlite` vorhanden, nutzt der Adapter [codex_state._ro_connect](../../skills/token-optimizer/scripts/codex_state.py) mit `mode=ro` und beschränkt die SQL-Abfrage auf `threads.rollout_path` für genau diese Thread-ID. Ein Revert kann den Dateinamen ändern. Bei fehlenden WAL-Begleitdateien eines WAL-Profils, Sperrfehlern oder unzulässigen Pfaden bleiben die Werte unbekannt. Die Messung führt keine DB-Migration durch.
3. Ohne Zuordnung werden ausschließlich `sessions` und `archived_sessions` nach einem eindeutigen passenden UUID-Dateinamen durchsucht. Sowohl im Indexfall als auch bei der Dateisuche muss `session_meta.payload.id` zur UUID passen. `session_id` kann eine gemeinsame Wurzel mehrerer Threads sein. Siehe [Codex-Protokoll](https://github.com/openai/codex/blob/main/codex-rs/protocol/src/protocol.rs) und [Thread-Index](https://github.com/openai/codex/blob/main/codex-rs/state/src/runtime/threads.rs). Verknüpfungen, fremde Eigentümer, mehrfach verlinkte Dateien und FIFOs werden verworfen.
4. Der langlebige Prozess behält höchstens 16 Parserstände. Dateikennung, Größe, Änderungszeit sowie Prüfsummen von Anfang und Ende des bereits gelesenen Bereichs dienen der Erkennung von Austausch oder Kürzung. Bei normalem Anhängen liest er nur neue vollständige JSONL-Sätze. Ein Umschreiben in der Dateimitte bei gleichzeitigem Wachstum kann außerhalb der Prüfsummenbereiche unbemerkt bleiben.
5. Die Ausgabe von `metrics.py UUID` ist ein einzelnes JSON-Objekt. `metrics.py --stdio` verarbeitet pro Zeile genau eine Anfrage der Form `{"sessionId":"<UUID>"}`. `metrics.py --watch UUID` liefert den ersten Stand und danach Änderungen. Linux-inotify fasst Ereignisse über 150 ms zusammen. Eine erneute Prüfung erfolgt spätestens nach fünf Sekunden, bei fehlender Dateibeobachtung nach 1,5 Sekunden. [publish.py](publish.py) verwendet dieselbe Beobachtung.
6. Bei einer Lücke, übergroßen Zeile, vererbter Historie oder einem erforderlichen Sprung an das Dateiende erscheinen die laufenden Gesamtzähler der Tools und Kompaktierungen als unbekannt. Die Grenzen des [Codex-Adapters](../../skills/token-optimizer/scripts/codex_session.py) für große Dateien sind 96 MiB pro Lesevorgang und 8 MiB für den zuletzt eingelesenen Abschnitt. Einzelzeilen sind auf 16 MiB begrenzt.

## Messvertrag

Der Status lautet `ok`, `partial`, `missing`, `ambiguous`, `invalid` oder `unavailable`. Nur die ersten beiden Zustände dürfen für den passenden Thread in die Anzeige eingehen. Alle unbekannten Messwerte sind `null`. Zeiten mit der Endung `Ms` sind Millisekunden seit Unix-Epoche.

| Felder | Quelle und Aussage |
|---|---|
| `sessionId`, `startedAtMs`, `branch` | Thread-ID, Startzeit und Branch bei Aufzeichnung aus den Sitzungsmetadaten. Statische Prüfmuster des Forks filtern verdächtige Branch-Namen. Spätere Branchwechsel bleiben unbekannt. |
| `lastEventAtMs`, `working` | Zeitpunkt des letzten bekannten Ereignisses und Zustand nach Start, Ende oder Abbruch eines Turns. Das ist keine Prozessprüfung. Sitzungsalter schließt Pausen ein. |
| `totalTokens`, `inputTokens`, `outputTokens`, `cachedInputTokens`, `reasoningOutputTokens` | Letzter vom Host gemeldeter kumulativer Stand aus `total_token_usage`. Wiederholte Angaben werden nicht addiert. Cache-Treffer sind in der Eingabe enthalten, Reasoning in der Ausgabe. Bei positiver Eingabe und plausiblen Teilmengen ergibt sich die Trefferquote aus wiederverwendeter Eingabe geteilt durch Gesamteingabe. |
| `contextTokens`, `contextWindow`, `contextPercent` | Eingabe plus Ausgabe der letzten Anfrage aus `last_token_usage` oder deren Gesamtwert, bezogen auf `model_context_window`. Nach Kompaktierung bis zur nächsten belastbaren Angabe unbekannt. Diese Werte spiegeln den zuletzt gemeldeten Kontext, keinen internen automatischen Kompaktierungsschwellwert. |
| `fiveHour`, `week` | `percentUsed`, `resetsAtMs` und `observedAtMs` aus dem letzten Codex-Kontingent. Nur explizite Fenster über 300 bzw. 10.080 Minuten. Fehlt das kurze Fenster, entfällt dessen Anzeige. Der Adapter trifft keine Annahme über den Tarif. Werte über 100 % sind möglich. Ohne Resetzeit gilt als obere Altersgrenze die Fensterlänge. Die tatsächliche Resetzeit bleibt unbekannt. Siehe [App-Server-Dokumentation](https://learn.chatgpt.com/docs/app-server). |
| `toolCalls`, `compactions` | Rollout-Einträge `function_call` und `custom_tool_call` sowie `compacted` oder eigenständige `context_compacted`-Ereignisse. Ein unmittelbar folgendes Bestätigungsereignis zählt nur einmal, analog zu [codex_quality.py](../../skills/token-optimizer/scripts/_measure/codex_quality.py). |
| `quality` | Letzter gespeicherter Ressourcenwert aus [quality_archive.py](../../skills/token-optimizer/scripts/_measure/quality_archive.py) mit `score`, `grade`, `observedAtMs`. Auch ein passender neuerer [PostCompact-Bericht](COMPACTION.md) kommt infrage, wenn der Rollout seitdem unverändert ist. Dies bewertet die Kontextnutzung. Über die fachliche Richtigkeit einer Modellantwort sagt der Wert nichts aus. |
| `checkpoints`, `checkpointAtMs` | Anzahl nichtleerer threadbezogener Markdown-Sicherungen im Ordner `token-optimizer/checkpoints` und jüngste Dateiänderung. Der Adapter liest deren Inhalt nicht. Wiederherstellbarkeit erfordert eine separate Prüfung. |
| `estimatedSavings`, `measuredSavings` | Bei einem höchstens fünf Minuten alten, UUID-spezifischen [Status-Cache](../../skills/token-optimizer/scripts/_measure/status_bar_refresh.py) im Standard-Snapshot-Verzeichnis `_backups/token-optimizer/status-bar` wird `session_tokens` konservativ als Schätzung geführt. Reale Kompressionsvorgänge können [geschätzte Tokenzahlen](../../skills/token-optimizer/scripts/token_estimate.py) enthalten. Exakt gemessene Einsparungen bleiben ohne Nachweis unbekannt. |
| `recommendation`, `cacheExpiresAtMs` | Regelbasierter Hinweis auf hohe Kontextfüllung, Limitnähe oder niedrige Kontextqualität. Keine verifizierte Ablaufzeit im untersuchten Codex-Signal. Keine Keep-Warm-Anfragen. |

[events.mjs](events.mjs) verarbeitet im Renderer nur bekannte lokale Meldungen und explizit ausgewählte Messfelder. Meldungen eines fremden Fensters, eines anderen Ursprungs oder mit MessagePorts werden verworfen. Ereignisse dienen ausschließlich der Anzeige. Zähler ab Beobachtungsbeginn werden nie zu überlappenden Rollout-Zählern addiert. Für das Zusammenführen von Werten stehen der letzte Rollout-Zeitstempel sowie die Empfangszeiten der jeweiligen Live-Ereignisse zur Verfügung. Bei zeitversetztem Schreiben sind vorübergehende Abweichungen möglich.

## Reproduktion

```sh
python3 -I -B desktop/token-optimizer-chatgpt-desktop/test_metrics.py -v
python3 -I -B desktop/token-optimizer-chatgpt-desktop/test_watch_quality.py -v
python3 -I -B desktop/token-optimizer-chatgpt-desktop/test_quality_feed.py -v
python3 -I -B desktop/token-optimizer-chatgpt-desktop/test_approved_threads.py -v
node --test --test-isolation=none desktop/token-optimizer-chatgpt-desktop/test_{events,history,insights}.mjs
```

Die aktuellen Ergebnisse stehen im [Testbericht](../../TEST_REPORT.md). Die Tests erzeugen temporäre Profile mit synthetischen Rollouts, einem SQLite-Index und Optimizer-Dateien. Sie prüfen unter anderem parallel geöffnete Threads, Kompaktierung, Verwechslungsschutz, Streaming, Ersetzung beim Schreiben, Dateirechte, Aufräumen, ungültige Daten und den Übergang von der echten Python-CLI zum JS-Adapter. Die Zustellung im laufenden ChatGPT-Fenster ist getrennt nachzuweisen.

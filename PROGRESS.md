# Entwicklungsstand

## 20.12.2026 · Projektübernahme

Der Arbeitsordner hatte ein leeres Git-Repository. Der bereitgestellte Text wurde unverändert als PROJECT_CONTEXT.md übernommen. Basis ist `BookerDewitt1992/token-optimizer-gpt-ui` auf `5d84a557` (5.13.79). `origin` ist der Fork, `upstream` zeigt auf `alexgreensh/token-optimizer`. Lokaler Branch `feature/chatgpt-desktop`.

Die Umgebung hat sich seit der ursprünglichen Notiz geändert. CachyOS meldet `chatgpt-desktop 26.1215.40051-1` mit getrennter Host- und Renderer-ASAR. Die mitgelieferte CLI meldet `0.179.0-alpha.5.1`, die System-CLI `0.179.0`, die im PATH bevorzugte eigenständige CLI `0.153.4`. Lokales Node 26.15.0, npm 12.2.3 und Python 3.14.10. Die Versionsabfrage allein belegt nicht die Prozessauswahl der laufenden App.

## 20.12.2026 · Laufzeit und Messung

Die gezielte Prozessprüfung belegt für das laufende ChatGPT den npm-App-Server 0.177.3. Die Testkopie nutzt die mitgelieferte Version 0.179.0-alpha.5.1. Die generierten Protokollschemata bestätigen sowohl Kompaktierungsereignisse als auch threadbezogene Tokenwerte. Die Modellkontextgröße kann fehlen.

[Messadapter](desktop/token-optimizer-chatgpt-desktop/METRICS.md) und [Kompaktierung](desktop/token-optimizer-chatgpt-desktop/COMPACTION.md) sind implementiert. Beide App-Server erkennen den optionalen Hook-Export als ungeprüft. Es wurden keine Vertrauensentscheidungen getroffen. Die synthetischen Tests decken unter anderem Zuordnung, Integrität der Messdateien, getrennte Threads und kontextgebundene Wiederherstellung ab. Der [Benchmark](desktop/token-optimizer-chatgpt-desktop/BENCHMARK.md) zeigt den Informationsverlust bei verkürzten Suchergebnissen.

## 20.12.2026 · Desktop und Dashboard

Der getestete Build besitzt ein eigenes Rendererarchiv. Der neue Adapter nutzt für Codex das erste Portal im Composer, für normale ChatGPT-Chats ein separates Formular. Die Leiste sitzt im Dokumentfluss. Der [Hostbefund](desktop/token-optimizer-chatgpt-desktop/HOST_EVIDENCE.md) und die [Funktionsmatrix](FEATURE_PARITY.md) halten die Anker und Grenzen fest.

Beide App-Server erkennen die registrierten Einstiege des [Dashboards](desktop/token-optimizer-chatgpt-desktop/DASHBOARD.md). Der Offline-Modus des eingebetteten Berichts umfasst alle elf Ansichten. Die [Übergabe](desktop/token-optimizer-chatgpt-desktop/HANDOFF.md) bleibt vor dem Kopieren prüfbar. Die native Testkopie startet unter Wayland mit eigenem Profil. Ein angemeldeter Testthread war nicht verfügbar.

## 20.12.2026 · Geprüfte lokale Vorschau

**Aktueller Einstieg** ist [INSTALL_CHATGPT_DESKTOP.md](INSTALL_CHATGPT_DESKTOP.md). Die temporäre Testkopie liegt unter `/tmp/to-ui-verify/token-optimizer-lab`. Nach einer Bereinigung des temporären Dateisystems aus dem Branch neu erstellen. Marktplatz und Dashboard sind nur im Testprofil eingerichtet. Es wurden keine Nutzer-Hooks aktiviert. Die System-App, ihr Profil und die Remotes wurden nicht verändert.

Der erste native Komponententest zeigte, dass Owl keine weitere App-Seite als privilegierten Frame lädt. Die neue Dashboard-Komponente bleibt im bestehenden Dokument. Alle elf Ansichten, Messupdates und Layoutprüfungen liefen in der zusätzlichen kurzlebigen Owl-Kopie mit synthetischen Daten. Der [Testbericht](TEST_REPORT.md) hält die Resultate und die Grenzen fest.

## 20.12.2026 · Phase 1 im angemeldeten Testprofil

Für den manuellen Test wurde die separate Vorschau mit Netzwerk gestartet. Der Nutzer meldete sich selbst an. Sein erstes Bild zeigte in „New chat“ keine Leiste. Der Adapter erfasste nur `thread`. Er berücksichtigt jetzt auch `home`, beobachtet Größenänderungen und ignoriert dort vorbereitete Sitzungs-IDs. Die Aktion `update-renderer` erneuerte das geprüfte Abbild bei erhaltener Dashboard-Registrierung. Die Option `--ui-status` filtert die Ausgabe des manuellen Tests auf feste Zustandsmeldungen.

Der Nutzer bestätigte die Leiste über der Projektwahl, das Öffnen der Details und die Dateiauswahl im Dashboard. Nach einer selbst gesendeten Testanfrage erschienen die Kontext- und Wochenanzeige sowie Tokenwerte in einem lokalen Codex-Thread. Beim Wechsel in einen leeren Chat verschwand der Kontextwert und kehrte im ursprünglichen Thread wieder. Die Abnahme dieses Ablaufs ist bestanden. Screenshots, Nutzerdaten und Gesprächsinhalte bleiben außerhalb des Repositorys.

Die [Roadmap](ROADMAP.md) nennt die weiteren Prüfungen. Bei der Fortsetzung zuerst den Paketstand prüfen. Das Testprofil ist inzwischen angemeldet, für automatische Tests ausschließlich leere Profile verwenden. Keine Freigabe für eine produktive Installation, automatische Modellaufrufe oder Veröffentlichung.

## 20.12.2026 · Phase 2 · Messwerte und Wiederaufnahme

Die neue Ansicht **Dashboard → Dieser Chat** zeigt die Aufteilung der Token, Cache-Treffer, Kontextbelastung und Kontingente ohne Profilimport. Der Nutzer bestätigte die Ansicht im dunklen Design nach einem Neustart. Der vollständige Bericht mit elf Bereichen bleibt als **Profilbericht** erreichbar. Der optionale Schalter „Tokenstände merken“ speichert numerische Stände für bis zu 32 Threads im Testprofil. Zwei getrennte Browserfenster mit synthetischen Ereignissen bestätigten die Zuordnung.

Der Nutzer gab die lokale Auswertung genau eines Testthreads frei. Kontext- und Wochenanzeige stimmten mit dem Verlauf überein. Im privaten Testprofil liegt ein einmaliger Export `Tokenstand.json`. Die optionale Auswertung nutzt die Engine des Forks. Bei Astra kennzeichnet „≈“ die unkalibrierte Vergleichskurve. Ein erneuter Zugriff auf weitere Sitzungen oder eine Neuberechnung des gesamten Testprofils war dafür nicht erforderlich.

Beim ersten Neustart fehlte der Wochenwert bis zur nächsten Antwort. Passive Auswertung lieferte keinen verlässlichen Startwert. Der geprüfte [Startbefehl mit --read-limits](INSTALL_CHATGPT_DESKTOP.md) liest einmal die Kontingente des angemeldeten Testprofils über den mitgelieferten App-Server. Der Nutzer bestätigte die Wochenanzeige direkt nach dem Öffnen ohne neue Nachricht. Das Konto meldete kein 300-Minuten-Fenster. Dies gilt für den beobachteten Stand und ist keine Tarifregel.

Für die Fortsetzung den Start mit `--wayland --online --read-limits --ui-status` im bereits freigegebenen Testprofil verwenden. Die automatische Testsuite bleibt auf separaten, leeren Profilen. Noch offen sind die manuelle Abnahme der Qualitätsanzeige nach Dateiauswahl und parallele aktive Desktop-Threads.

## 20.12.2026 · Bestandsaufnahme vor dem Abgleich

Der [GitHub-Vergleich](https://github.com/alexgreensh/token-optimizer/compare/5d84a55795ebf55521c1e8eefe83d86c0b7c5525...356c23e4bc0ee90a4024466579c8efb8666c4254) und `git rev-list --left-right --count 5d84a557...356c23e4` ergaben vor dem Abgleich 0 eigene und 503 fehlende Commits. Der öffentliche Fork lag bei `5d84a557` (5.13.79, 24.11.), der Upstream bei `356c23e4` (5.13.88, 17.12.). Die Arbeiten bis zum Phase-2-Commit `182d5ccd` liegen ausschließlich auf dem lokalen Branch `feature/chatgpt-desktop`. Nur die Referenz `upstream/main` wurde abgerufen. Es gab weder einen Merge noch einen Push.

* Die [neue Leiste in 5.13.88](https://github.com/alexgreensh/token-optimizer/blob/356c23e4bc0ee90a4024466579c8efb8666c4254/CHANGELOG.md#51388---2026-12-17) betrifft Claude Desktop. Für [Codex Desktop](https://github.com/alexgreensh/token-optimizer/blob/356c23e4bc0ee90a4024466579c8efb8666c4254/docs-site/src/content/docs/install/codex-desktop.mdx) sind weiterhin gemeinsame Hooks mit der CLI und ein lokales Dashboard vorgesehen. Der [Konfigurationscode für die Terminal-Statuszeile](https://github.com/alexgreensh/token-optimizer/blob/356c23e4bc0ee90a4024466579c8efb8666c4254/skills/token-optimizer/scripts/codex_statusline.py) ist unverändert. Die [neue Wochenkarte](https://github.com/alexgreensh/token-optimizer/blob/356c23e4bc0ee90a4024466579c8efb8666c4254/skills/token-optimizer/assets/weekly_limit_card.js) schätzt gewonnene Nutzungszeit aus Einsparungen. Den aktuellen Verbrauch des Kontos liefert weiterhin der App-Server.
* Von 926 im Upstream geänderten Dateien änderten beide Seiten nur `.gitignore`. Die Vorschau mit `git merge-tree --trivial-merge 5d84a557 182d5ccd 356c23e4` zeigt dort einen Konflikt am Dateiende. Bei einer späteren Aktualisierung beide Regelgruppen erhalten. Die Dashboard-Vorlage erfüllt statisch weiterhin die 39 erwarteten Ersetzungen. Für einen Laufzeittest der aktualisierten Engine eine neue isolierte Kopie bauen. `update-adapter` allein erneuert die eingebettete Engine nicht.
* [Native Desktop-Funktionen und öffentliche Plugin-Schnittstellen](desktop/token-optimizer-chatgpt-desktop/HOST_EVIDENCE.md#eingabefeld-und-ereignisse) wurden erneut geprüft. Die eigene Leiste über dem Eingabefeld bleibt an die Testkopie gebunden.

## 20.12.2026 · Fork synchronisiert und Phase 2 fortgesetzt

Auf ausdrücklichen Wunsch wurde ausschließlich der öffentliche Branch [main](https://github.com/BookerDewitt1992/token-optimizer-gpt-ui/tree/356c23e4bc0ee90a4024466579c8efb8666c4254) per Fast-Forward um 503 Commits auf `356c23e4` aktualisiert. Der Vergleich mit `upstream/main` ergab anschließend 0 zu 0. Lokal enthält `feature/chatgpt-desktop` den Merge `12ec122a`. Beide Abschnitte in `.gitignore` blieben erhalten, alle 925 übrigen eingehenden Dateien entsprachen dem Original. Die Desktop-Änderungen wurden nicht veröffentlicht.

Der neue Versionsleser der Engine nutzt das lokale Codex-Manifest. Das Testpaket übernimmt dort nun 5.13.88 anstelle der alten Adapterkennung. Die separate Vorschau wurde mit gesichertem Profil neu aufgebaut und der lokale Marktplatz erneut registriert. Die installierte System-App blieb unverändert. Der [Testbericht](TEST_REPORT.md) enthält die Ergebnisse einschließlich der Prüfung des fehlgeschlagenen GitHub-Jobs.

In Phase 2 wurden Modellwechsel, Zuordnung und konkurrierende Dateizugriffe abgesichert. Ein zweites Fenster kann nach einer Kompaktierung den alten Kontextstand entwerten. Über die Qualitätsanzeige gelangt man direkt zur optionalen Messdatei in „Dieser Chat“. Die Datei bleibt an den aktiven Thread gebunden.

Der Nutzer zeigte nach dem Update eine Leiste ohne „Woche“, obwohl der Startabruf erfolgreich war. Die bisherige CSS-Regel versteckte im Kompaktmodus und bei wenig Platz alle zusätzlichen Anzeigen. Die Korrektur `4011ca4d` erhält die Kontingente samt Beschriftung. Die automatische Prüfung misst jetzt auch ihre sichtbaren Abmessungen. Die Testkopie wurde über `update-renderer` aktualisiert und mit dem bisherigen Testprofil neu geöffnet. Der Nutzer bestätigte anschließend, dass die Wochenanzeige sichtbar ist.

## 20.12.2026 · Optionale Qualitätsbewertung beim Öffnen

Der Nutzer gab die erneute lokale Auswertung nur für den bereits freigegebenen kurzen Testchat frei. Die Zuordnung wurde im privaten Testverzeichnis über `--bind-quality` an den Prüfwert des bisherigen Einzelstandes gebunden. Ein zweiter Verlauf oder eine geänderte Datei beendet die automatische Messung. Die Berechnung verwendet die Engine 5.13.88. Die Schätzung mit der GPT-5.5-Vergleichskurve bleibt bei Astra als „≈“ erkennbar. Für das eingerichtete Profil steht der Start mit `--wayland --online --read-limits --read-quality --ui-status` in der [Anleitung](INSTALL_CHATGPT_DESKTOP.md). Ein erneutes Binden ist dafür nicht nötig.

Der erste kombinierte Start lieferte nach dem Kontingentabruf keine Qualitätsbewertung. Der erneute Start mit der lokalen Auswertung zuerst und expliziten Profilpfaden bestätigte den Wochenstand und den sichtbaren Qualitätswert im aktiven Testthread. Die Messdatei musste dafür nicht manuell ausgewählt werden. Der [Testbericht](TEST_REPORT.md) beschreibt die Nachweise. Der Testchat ist für diese Startoption gebunden. Keine automatische Auswertung weiterer Verläufe.

## 20.12.2026 · Phase 2 · Erweiterte Leiste und laufende Bewertung

Die Testkopie auf Basis 5.13.88 hat eine mehrzeilige Statusleiste. Die Überschrift priorisiert Wartezustände und Warnungen. Liegen für diese Sitzung Einsparungen vor, bleiben Messwerte und Schätzungen getrennt. Andernfalls erscheint im normalen Modus die Tokensumme oder der aktuelle Status. In beiden Modi bleiben alle verfügbaren Anzeigen samt Cache-Trefferquote beschriftet. Der Nutzer zeigte die neue Kompaktansicht mit Kontext, markierter Qualitätsnote, Wochenlimit und Cache. Die Karten öffnen sich per Klick. Die Kontextkarte kann auf Wunsch den Befehl für eine manuelle Kompaktierung kopieren. Der Adapter sendet nichts ab. 13 Posen des originalen Maskottchens wurden mit synthetischen Ereignissen geprüft.

Die laufende Neubewertung wurde zusätzlich für genau den bereits gebundenen Testchat freigegeben. Der Prozess veröffentlicht im Testprofil eine private Datei unter `token-optimizer-ui/`. Für die Übernahme im Fenster muss die Datei einmalig über „Details → Messdatei verbinden“ gewählt werden. Ohne laufende Bestätigung verfällt die Note nach 30 Sekunden. Auch ein blockierter Lesezugriff verhindert keine neue Verbindung mehr. Der Profilbericht bietet separat eine unterstützungsabhängige Dateiverbindung für vorhandene Berichte.

Der Nutzer hat das selbstständige Schließen der separaten Testkopie erlaubt. Bei den Neustarts war das Vorschaufenster über die Identität des temporären App-Abbilds, des Testprofils und die Prozesskennung eindeutig zugeordnet. KDE erhielt eine reguläre Schließanfrage nur für dieses Fenster. Die produktive Anwendung blieb unberührt. Anschließend wurden Fenster und Einzelmessung wieder gestartet. Die [Anleitung](INSTALL_CHATGPT_DESKTOP.md) beschreibt beide Prozesse. Vor einem Update beide beenden. Ohne weitere ausdrückliche Freigabe weder andere Verläufe auswerten noch Modellanfragen auslösen oder das Profil zu einer Gesamtauswertung heranziehen.

Der [Testbericht](TEST_REPORT.md) enthält den Nachweis der Startwerte nach dem letzten Neustart sowie die Grenzen der Prüfung. Noch offen bleiben insbesondere der Dauerbetrieb der Dateiverbindung im echten Systemdialog und zwei gleichzeitig antwortende Desktop-Threads. Der Status der Benutzerauswahl ist getrennt von der erfolgreichen Bereitstellung zu beurteilen.

## 20.12.2026 · Qualität nach neuer Antwort und Layoutwechsel

Die Anzeige „? –“ trat mit ausgeschaltetem Kompaktmodus auf. Die drei Zähler im Nutzerbild entsprachen dem neuen laufenden Einzelstand, während die Startbewertung auf einer älteren Tokensumme beruhte. Die bisherige manuelle Verbindung war nicht aktiv. Der Firefox-Test bei 660 Pixeln trennt diese Fälle. Das Umschalten zwischen Layouts verändert den Messwert nicht. Veränderte Zähler entwerten die alte Note auch bei unverändert gerundetem Kontextanteil. Ein zusätzlicher Fehler mit älteren gespeicherten Zählern wurde behoben.

Der Nutzer hat die Verbindung der laufenden Messung für den bereits freigegebenen Chat beauftragt. Die Vorschau läuft nun mit [--watch-quality](INSTALL_CHATGPT_DESKTOP.md#laufende-bewertung-des-gebundenen-testchats). Die vorherige manuelle Veröffentlichung wurde beendet. Die neue Verbindung gehört zur Testkopie und endet mit ihr. Kein separater Start von `watch_quality.py` und keine Dateiauswahl nötig. Die gebundene Sitzung bleibt die einzige Quelle. Die laufende Bewertung darf ohne neue Freigabe auf keine weiteren Chats ausgedehnt werden.

Der [Testbericht](TEST_REPORT.md) dokumentiert den Offline-Wechsel, den angemeldeten Start und die erneute Bestätigung. Bei weiteren Starts auf die Meldungen `live quality visible` und `live quality refreshed` achten. Das Standalone-Verfahren bleibt eine Alternative.

## Abschluss Phase 2 · Gebundene Messungen

Die Testkopie kann mit `--watch-selected` eine ausdrückliche Auswahl von bis zu vier Testthreads getrennt bewerten. Der Modus prüft die lokale Zuordnung für jede ID. Der Verlust einer Quelle verwirft nur deren Messung. Die automatische Bewertung ergänzt Sitzungszeit, Tools, Kompaktierungen und Checkpoint-Metadaten. Die Einzelbindung mit `--watch-quality` bleibt auf genau einen Testchat beschränkt. Keine weiteren echten Verläufe ausgewertet.

Der Desktop-Test mit leerem Profil hat die Anzeige und den Wechsel einschließlich eines nicht ausgewählten dritten Threads geprüft. Die [Grenzen](KNOWN_LIMITATIONS.md) bei Cache-Ablauf und Einsparungen bestehen nach Prüfung der Schemata und der Schätzfunktion im Fork fort. Der nächste Entwicklungsschritt ist die optionale Sicherung vor und zwischen Kompaktierungen.

## Beginn Phase 3 · Zwischenstände und Kompaktierungsvergleich

Phase 2 ist in `beebd6b4` gesichert. Die Testkopie enthält nun die [Kontextkarte](INSTALL_CHATGPT_DESKTOP.md) mit den beiden beobachteten Belegungen und den [optionalen Checkpoint-Hook](desktop/token-optimizer-chatgpt-desktop/COMPACTION.md). Der Kompaktierungsbericht kennzeichnet gemeldete und aus der Ersatzhistorie geschätzte Kontextgrößen getrennt. Der Adapter kann die ausgewählten Threads für alle vier Hook-Arten bereits beim Export einschränken.

Beide Codex-Versionen erkannten die Konfiguration. Die synthetischen Abläufe und der native Offline-Test waren erfolgreich. Der [Testbericht](TEST_REPORT.md) enthält die Ergebnisse. Die angemeldete Testkopie ist wieder offen, mit Wochenstand und erneut bestätigter Note im freigegebenen Einzelchat. Die Mehrfachauswahl und die Checkpoint-Hooks sind dort aus. Für den nächsten Schritt gelten die [verbleibenden Abnahmetests](ROADMAP.md). Eine Freigabe zur laufenden Bewertung gestattet keine Speicherung von Arbeitsinhalten als Checkpoints.

## Abschluss Phase 3 · Testkopie

Aufbauend auf `11f6ce5d` kann der Adapter einen geprüften Zwischenstand für die [Übergabe](desktop/token-optimizer-chatgpt-desktop/HANDOFF.md) nutzen und nach einer Kompaktierung einmalig Kontext zurückgeben. Der [isolierte Hosttest](desktop/token-optimizer-chatgpt-desktop/HOST_CYCLE.md) zeigte, dass während der Kompaktierung vorläufige Zähler eintreffen. Die Leiste hält deshalb den letzten Wert vor Beginn fest und wartet auf die erste reguläre Folgemessung. Hinzu kommen Hinweise zu Fehlerserien, Kontextdruck und der Cache-Trefferquote.

Fünf [Projektwerkzeuge](desktop/token-optimizer-chatgpt-desktop/WORKSPACE_TOOLS.md) ermöglichen gezieltes Lesen und Nachladen. Projektzugriff und Sicherung von Arbeitsinhalten sind getrennt zu aktivieren. Beide bleiben in der angemeldeten Vorschau aus. Die laufende Bewertung bleibt an den freigegebenen Einzelchat gebunden. Der [Testbericht](TEST_REPORT.md) trennt den Hosttest mit künstlichen Antworten von der Anzeige im angemeldeten Fenster.

Die Freigabe für die Veröffentlichung gilt für den geprüften Branch `feature/chatgpt-desktop` auf dem Fork. Die [nächste Abnahme](ROADMAP.md) betrifft insbesondere den Betrieb mit realen Arbeitsinhalten und mehreren Chats. Die [Funktionsmatrix](FEATURE_PARITY.md) dokumentiert die verbleibenden Unterschiede zu Claude.

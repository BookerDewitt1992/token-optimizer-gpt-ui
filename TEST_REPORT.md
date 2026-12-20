# Testbericht vom 20.12.2026

## Abschluss Phase 3 · Testkopie

**188 verschiedene automatisierte Tests bestanden.** Die 141 Python-Tests und 47 Node-Tests umfassen den Installationszyklus und drei isolierte Durchläufe mit dem gebündelten Codex. Wiederholungen mit einer zweiten Laufzeit sind einmal gezählt. Browser, native Komponenten und die angemeldete Vorschau wurden zusätzlich geprüft.

| Prüfbereich | Anzahl | Ergebnis |
|---|---:|---|
| Messung, Einzelbindung, ausgewählte Threads, Qualitätsquelle | 35 + 6 + 8 + 6 | Vorläufige Zähler ohne Ein- und Ausgabe werden als solche erkannt. Die Zuordnung bleibt auf den ausgewählten Thread beschränkt. |
| Dashboard, Übergabe, Kontingent | 8 + 11 + 8 | Prüfsummen, Aktualität und Budget der Übergabe geprüft. Bei 900 UTF-16-Codeeinheiten blieben im [Vergleich](desktop/token-optimizer-chatgpt-desktop/HANDOFF.md) acht von acht vorgegebenen Textmerkmalen erhalten, zuvor sieben. |
| Hooks und Host | 20 + 3 | Bei absichtlich unvollständiger Zusammenfassung kam ohne Wiederherstellung eine von drei Angaben im Folgeaufruf an. Mit Wiederherstellung waren es bei manueller und automatischer Kompaktierung jeweils drei. |
| Projektwerkzeuge und MCP | 13 + 3 | Die beiden App-Server übermittelten die Thread-Zuordnung. Ein zweiter Thread ohne Freigabe erhielt keinen Zugriff. Alle 240 Treffer der [Vergleichssuche](desktop/token-optimizer-chatgpt-desktop/WORKSPACE_TOOLS.md) blieben abrufbar. Die Erstantwort umfasste 511 statt 18.144 Byte. Vollständiges Nachladen benötigte weitere 18.728 Byte. |
| Installation | 20 | Paketprüfung, Aktualisierung, Reparatur, installierte Projektwerkzeuge und Rücknahme mit Testabbild geprüft. |
| Ereignisse, Verlauf und Empfehlungen in Node | 47 | Vergleich vor und nach Kompaktierung, Verwerfen veralteter Daten, fehlgeschlagene Werkzeugaufrufe und Einbruch der Cache-Quote abgedeckt. |

Der [Hosttest](desktop/token-optimizer-chatgpt-desktop/HOST_CYCLE.md) nutzte den gebündelten Codex 0.179.0-alpha.5.1 und einen lokalen Anbieter mit vorgegebenen Antworten. Die Ereignisauswertung der Leiste verglich 40.000 mit 12.000 Kontexttoken. Die Differenz von 28.000 beschreibt die Belegung. Weder Kostenersparnis noch Antwortqualität eines Modells wurden gemessen.

### Wiederholung

In einer isolierten Testumgebung mit temporärem `HOME`, `CODEX_HOME` und Arbeitsverzeichnis für temporäre Dateien aus dem Adapterverzeichnis starten. Der Abbildtest benötigt mindestens 5 GB freien Platz. Für den Hosttest gelten die [Voraussetzungen zur Isolation](desktop/token-optimizer-chatgpt-desktop/HOST_CYCLE.md).

```bash
cd desktop/token-optimizer-chatgpt-desktop
node --test --test-isolation=none test_events.mjs test_history.mjs test_insights.mjs
export GPT_UI_TEST_APP_SERVER=/usr/lib/chatgpt/resources/codex
for suite in metrics watch_quality approved_threads quality_feed dashboard handoff quota compact_hooks workspace_tools workspace_mcp
do
  python3 -I -B "test_${suite}.py" -v || exit 1
done
GPT_UI_TEST_IMAGE=1 python3 -I -B test_install.py -v
GPT_UI_TEST_HOST_CYCLE=1 python3 -I -B test_host_cycle.py -v
```

Die Tests für Hook-Registrierung und MCP liefen zusätzlich mit Codex 0.177.3 über `GPT_UI_TEST_APP_SERVER`. Firefox 153 prüfte mit `test_band_ui.cjs` und `test_dashboard_ui.cjs` die Leiste bei 320 bis 910 Pixeln, die Übergabe bei geänderter Tokensumme, Warnungen und alle elf Berichtsansichten im Panel und über MCP. `smoke.py --components` bestätigte die Komponenten im isolierten Owl-Test-DOM. Das leere Offline-Profil enthielt keinen angemeldeten Composer.

Nach `update-adapter` und `diagnose` mit Paket 26.1215.40051-1 und Engine 5.13.88 meldete die angemeldete Vorschau den sichtbaren Composer, den Wochenstand und die erneut bestätigte Qualitätsnote im freigegebenen Einzelchat. Weder Checkpoint-Hooks noch Projektwerkzeuge wurden dort eingeschaltet. Die Tests haben keine Anfrage an ein echtes Modell gesendet.

## Frühere Prüfläufe

### Phase 3 · Zwischenstände und grafischer Vergleich

**155 verschiedene automatisierte Tests bestanden.** Die 96 Python-Tests aus dem Phase-2-Lauf einschließlich des Installationszyklus ergänzen 16 Kompaktierungstests und 43 Node-Tests. Der zweite Durchlauf der 16 Hook-Tests mit der anderen Codex-Version wird nicht doppelt gezählt. Browser und native Komponententests kommen separat hinzu.

* Der Test mit dem gebündelten Codex und der CLI 0.177.3 prüfte über `hooks/list` die vier gefilterten Einträge `PreCompact`, `PostCompact`, `SessionStart` und `Stop`. Sie blieben in beiden temporären Profilen `untrusted`. Die Tests für den Ablauf führten die exportierten Befehle mit synthetischen Eingaben aus. Der Messadapter erkannte alle drei von der Engine erzeugten Zwischenstände im Stufentest.
* Die Kontextkarte zeigt die letzte Live-Belegung vor und die erste neue nach einer Kompaktierung. Eine Wiederholung identischer Zähler darf die anschließende Qualitätsbewertung nicht blockieren. Der erste Umbau verwarf diese Meldung vollständig. Der bestehende Test erkannte das Problem. Die korrigierte Version überspringt nur den Vergleich. Weitere Tests prüfen Fensterwechsel, Zählerrückgang, Kontowechsel, fehlende Messungen und Zunahme der Belegung.
* Firefox 153.0 prüfte die Grafik bei 660 Pixeln Leistenbreite und den Umbruch bei 320 Pixeln Fensterbreite. Im synthetischen Beispiel sank die Belegung von 164.000 auf 42.000. Die Differenz von 122.000 floss nicht in die Ersparnis ein. Die elf Dashboard-Ansichten bestanden im eingebetteten und im MCP-Modus.
* In der separaten Offline-Kopie bestätigte `smoke.py --components` die Kontextkarte mit 5.000 und 2.000 Token, die Differenz von 3.000 und das Verwerfen der veralteten Qualitätsnote. Zusätzlich waren der lokale App-Server, die Leiste im Test-DOM und das Dashboard verfügbar.
* Nach `update-adapter` und `diagnose` startete die angemeldete Vorschau nur mit der bisherigen Einzelbindung. Der Renderer meldete `weekly gauge ready`, `thread in viewport`, `startup quality visible`, `live quality visible` und `live quality refreshed`. Keine Nachricht gesendet, keine reale Kompaktierung ausgelöst und keine Hooks für das angemeldete Profil eingerichtet.
## Phase 2 · Getrennte Freigaben und Sitzungszahlen

* **41 Node-Tests** für Ereignisse, Verlauf und Anzeige. Neue Fälle prüfen Sitzungssummen ohne Doppelzählung, fremde ID, unplausible Zeitangaben und Ablauf der Bestätigung.
* **96 Python-Tests außerhalb der Kompaktierungs-Hooks**. 34 Messung, 6 Einzelbindung, 8 Mehrfachauswahl, 6 automatische Verbindung, 8 Dashboard, 6 Übergabe, 8 Kontingent, 20 Installation einschließlich `GPT_UI_TEST_IMAGE=1`. Das Testabbild wurde mit `update-adapter` und `diagnose` gegen Paket 26.1215.40051-1 und Engine 5.13.88 geprüft.
* Zwei echte Berechnungen auf **synthetischen Verläufen** liefen gleichzeitig. Eine doppelte Datei für die erste ID entzog deren Wert. Die zweite ID blieb verfügbar. Ein anderer Test tauschte zwei signierte Datensätze aus. Beide wurden abgelehnt.
* Firefox 153.0 prüfte Darstellung, Chatwechsel, ablaufende Quellen, Live-Auswertung und alle elf Berichtsansichten. Der native Offline-Test `smoke.py --components` bestätigte im isolierten Owl-Test-DOM auch die neue Auswahl bei gleichen Tokenzählern. Nach dem Wechsel in einen dritten Chat ohne Freigabe und zurück stimmten Bewertung und Anzahl der Tools. Der leere Host selbst hatte keinen angemeldeten Composer. Kein Test mit mehreren echten Chats.

Die folgenden älteren Prüfläufe dokumentieren frühere Entwicklungsstände.

## Phase 2 · Qualitätsanzeige bei Layoutwechsel und neuer Antwort

**132 automatisierte Adaptertests bestanden** nach dem Stand `244ff004`. Node meldete 40, Python 92 erfolgreiche Tests. Der vollständige Installationszyklus blieb in diesem Lauf ausgelassen. Das reale Paket wurde mit `update-renderer` und `diagnose` geprüft. Es folgen die separaten UI-Prüfungen.

* Firefox 153.0 prüfte bei 660 Pixeln Breite beide Layouts mit passender Startbewertung, geändertem Zählerstand bei identischem gerundeten Kontextanteil und erneut verbundener Bewertung. Der Test für veraltete gespeicherte Zähler scheiterte vor der Korrektur. Mit der Korrektur bestehen die Tests.
* Im realen Owl-Renderer lieferte eine kurzlebige Offline-Kopie zwei synthetische Aktualisierungen. Nach Verwerfen der Startnote erschien die neue Bewertung ohne Dateiauswahl und blieb bei zweimaligem Umschalten erhalten. Das Überschreiben durch einen manuellen Einzelstand und die Rückkehr zur automatischen Verbindung funktionierten. Der Test lief in einem leeren Profil und prüfte auch alle elf Berichtsansichten.
* Im genehmigten Einzelchat zeigte der letzte Start nacheinander `startup quality visible`, `live quality visible` und `live quality refreshed`. Der Vergleich bestätigte alle drei Zähler des vom Nutzer gezeigten Stands und eine aktuelle Bestätigung mehr als 30 Sekunden nach der Bewertung. Es gab keinen weiteren Modellaufruf. Der Wechsel nach einer zusätzlichen realen Antwort wurde in diesem Lauf nicht ausgelöst.

## Phase 2 · Erweiterte Statusleiste und Dateiverbindungen

Für den integrierten Stand nach `12f479ea` bestanden **127 Adaptertests**. Die Zahl umfasst 33 Tests der Messung, sechs der laufenden Auswertung, acht des Dashboards, sechs der Übergabe, acht des Kontingentabrufs, acht der Hooks und 20 der Installation. Dazu kommen 23 Tests der Ereignisse, zwölf des Verlaufs und drei der Anzeigelogik. Der vollständige Installationslauf vor den Nachbesserungen am Wiederverbinden und Startabruf nutzte ein leeres Profil und die mitgelieferte Runtime. Im abschließenden Lauf wurde dieser eine speicherintensive Fall ausgelassen. Die aktualisierte Vorschau durchlief erneut Installation der Oberfläche, Diagnose und nativen Komponententest. Die zusätzlichen UI-Prüfungen sind separat ausgewiesen.

| Prüfung | Beobachtung |
|---|---|
| Firefox 153.0, Leiste | Wechsel von Chat und Fenster, sichtbare Kennzahlen bei 320 bis 910 Pixeln Fensterbreite, Leistenbreite 660 Pixel, Dark Mode, Bewegung, Umschalten zwischen Karten, Escape, Kontingentwarnung und Cache bestanden. Ein simulierter Zwischenablagezugriff kopierte ausschließlich `/compact`. Die Eingabe blieb erhalten. |
| Dateizugriff | Ein zusätzlich simulierter, dauerhaft ausstehender Lesezugriff lässt die Note zum Ablaufzeitpunkt verschwinden. Nach dem Trennen ist eine neue Auswahl im selben Chat möglich. Die verspätete Antwort der alten Verbindung darf keine neue Verbindung entsperren. |
| Firefox 153.0, Bericht | Elf Bereiche in der Komponente und im MCP-Dokument, lokale Dateiverbindung, Erhalt von Ansicht und Fokus, Schutz von Entwürfen, entzogene Berechtigung und verspätete Ergebnisse beim Schließen bestanden. Keine externen Anfragen. |
| Installation | Originalprüfungen, vollständiger Zyklus einschließlich Reparatur, Rücknahme und Deinstallation erfolgreich. `update-renderer` erneuerte das Testabbild mit vorhandener Dashboard-Registrierung. Der zweite Aufruf bestätigte denselben Stand. |
| Owl, getrennte Offline-Kopie | Beim ersten Start innerhalb der zusätzlichen Befehlssandbox endete der Prozess vor dem Renderer. Mit der vorgesehenen Bubblewrap-Isolation und leerem Profil bestanden die nativen Komponentenprüfungen. Cache, Qualität und Woche waren bei 320, 660 und 740 Pixeln messbar. Erklärungskarten, Fokus beim Wechsel zur Bewertung und alle elf Ansichten wurden mit synthetischen Daten geprüft. |
| Angemeldete Testkopie | Das Startprotokoll bestätigte Wochenstand und sichtbare Startbewertung. Das Nutzerbild zeigte in der dunklen Kompaktansicht Kontext, die mit „≈“ markierte Note, Woche, Cache, Dashboard und Details gleichzeitig. Der separat freigegebene Messprozess hat genau eine private, aktuelle Messdatei für den gebundenen Thread veröffentlicht. |

Beim ersten Neustart nach der Nachbesserung am Wiederverbinden meldete der Starter keinen eindeutigen Qualitätsstand. Die anschließende Prüfung bei geöffnetem Testprofil war erfolgreich. Der Starter wiederholt bei fehlendem Wert die unveränderte Prüfung einmal im Zeitfenster des bereits freigegebenen Kontingentabrufs. Die synthetischen Tests belegen die Reihenfolge, die Einschränkung auf beide Startoptionen und das Ausbleiben zusätzlicher Anfragen. Der nächste echte Start meldete Startbewertung, Kontingent, sichtbaren Thread und sichtbare Note. Welche der beiden Prüfungen dabei erfolgreich war, ist aus dem gefilterten Protokoll nicht ableitbar.

Die Angaben zur laufenden Bewertung unterscheiden die Veröffentlichung der Datei von ihrem Import im Fenster. Die automatische Testsuite hat keine Nachricht versendet, kein Benutzerprofil verwendet und keine kostenpflichtige Kompaktierung gestartet.

## Abgleich mit 5.13.88 am 20.12.2026

**Prüfstand** ist der lokale Merge `12ec122a` mit den nachfolgenden Adapteränderungen bis `15ac9565`. Öffentlicher Fork und Upstream stehen auf `356c23e4`. Die Tests der Engine liefen im temporären Archiv des Merges mit Leerzeichen im Pfad. Alle automatischen Prüfungen nutzten isolierte Profile.

| Prüfung | Ergebnis |
|---|---|
| Upstream-Auswahl, Python 3.14.10 und pytest 9.2.0 | 1.283 bestanden, 2 Untertests bestanden, 7 Windows- bzw. PowerShell-Fälle übersprungen. Die Auswahl der [Funktionsmatrix](FEATURE_PARITY.md) wurde um `tests/test_{baseline_proof,capacity_gain_dashboard,pilot_report_weekly_limit,quality_first_turn,weekly_limit_card}.py` ergänzt. |
| [Fehlgeschlagener Job im Original](https://github.com/alexgreensh/token-optimizer/actions/runs/50159386433/job/154678068797) | Der Claude-Hook gab dort keine JSON-Antwort aus. `tests/test_hook_wire_contract.py::test_posttooluse_bash_compresses_and_archives_on_the_wire` bestand separat je dreimal mit Python 3.12.16 und 3.14.10. Die gesamte Datei bestand lokal unter 3.12.16 mit 57 Tests und 2 ausgelassenen Cowork-Fällen. Ursache im GitHub-Lauf ungeklärt. |
| Claude-Desktop-Referenz | `npm test` bestand mit 17 Testdateien. |
| GPT-UI-Adapter | 110 verschiedene Python- und Node-Tests bestanden. Davon 33 zur Messung, 17 zu Ereignissen, 12 zum Verlauf, 7 zum Startabruf, 8 zu Hooks, 6 zur Übergabe, 8 zum Dashboard und 19 zum Installer. Die Hook-Suite lief mit beiden App-Servern. |
| Installation am geprüften Paket | Vollständiger Zyklus mit leerem Profil, Registrierung, Prüfungen, Rollback, Reparatur und Deinstallation. Der erzeugte Bericht enthält die Version des Codex-Manifests. Die Teilaktualisierung eines Abbilds mit anderer Engine-Version wird zurückgewiesen. |
| Firefox 153.0 | Alle elf Ansichten lokal und via MCP. Der Testprozess erhält die JSON-RPC-Anfrage nun über eine endliche Eingabedatei, damit die Sandbox das Dateiende zuverlässig signalisiert. Echte Datei-Handles im privaten Dateisystem des Testursprungs mit simuliertem Auswahldialog, erneutes Lesen nach dem Schreiben, parallele Änderungen, fehlerhafte Zuordnung und Kompaktierung aus einem anderen Fenster bestanden. |
| Kompaktansicht | Der bisherige Test prüfte das Vorhandensein der Zahl. CSS konnte sie trotzdem verbergen. Firefox prüft jetzt die Sichtbarkeit von Wert und Label bei verschiedenen Breiten. In der separaten Offline-Kopie von Owl waren die Abmessungen für „Woche“ bei 320, 660 und 740 Pixeln positiv. Klick auf Qualität, Fokus im Dialog, Trennen der Messdatei und Profilbericht bestanden mit synthetischen Daten. |
| Angemeldete Testkopie | Nach dem Neuaufbau und nach dem Austausch der Oberfläche meldete die Vorschau jeweils den Startwert für die Woche und einen sichtbaren Thread. Der Nutzer bestätigte anschließend die sichtbare Wochenzahl. Die Qualitätsanzeige ohne verbundene Messdatei blieb zunächst bei „?“. |

**Qualität beim Start.** Die native Offline-Kopie zeigt mit synthetischen Daten die markierte Bewertung erst nach Zuordnung des aktiven lokalen Threads an. Ein neuer Zählerstand entfernt die alte Bewertung. Fünf zusätzliche Python-Tests prüfen die Bindung an den Export, die Eindeutigkeit einschließlich der Archive, SQLite, Dateirechte und Sitzungswechsel. Die JS-Tests prüfen zusätzlich abweichende Zähler und Kontowechsel während des Abgleichs. Der erste gemeinsame Online-Start nach dem Abruf der Kontingente ergab keinen eindeutigen Qualitätsstand. Die korrigierte Reihenfolge prüft die Sitzung vor dem Start des separaten Kontingentprozesses.

Beim anschließenden Start mit explizitem `HOME` und `CODEX_HOME` des Testprofils erschienen nacheinander die Meldungen `Lokale Startbewertung ermittelt`, `Startkontingent empfangen`, `weekly gauge ready`, `thread in viewport` und `startup quality visible`. Der letzte Nachweis prüft ein verbundenes Element mit einem Wert statt „–“, positiver Breite und Höhe, vertikaler Überlappung mit dem Fenster und aktiver Sichtbarkeit. Der Test erfolgte ohne Dateidialog und ohne neue Nachricht. Das ist eine Rendererprüfung. Eine nachträgliche Sichtbestätigung der Note durch den Nutzer liegt noch nicht vor. Die geänderte Reihenfolge und die expliziten Profilpfade wurden zusammen getestet. Welche Änderung entscheidend war, ist damit nicht isoliert.

Der echte System-Dateidialog bei atomarem Dateiersatz und zwei parallel antwortende Desktop-Threads bleiben separate Prüffälle. Die Erweiterung hat keine automatische Nachricht gesendet. Die neu freigegebene Startauswertung war auf den einzigen gebundenen Testchat begrenzt.

## Frühere Prüfungen auf Basis von 5.13.79

In der angemeldeten Linux-Testkopie erschienen die Leiste, das Live-Dashboard und das Wochenlimit beim Start. Der Nutzer bestätigte den Wechsel zwischen bestehendem und leerem Chat. Der vollständige Profilbericht mit allen elf Ansichten wurde separat in Owl mit synthetischen Daten geprüft.

## Phase 2 im angemeldeten Testprofil

* Nach ausdrücklicher Freigabe wurde genau ein lokaler Testthread ausgewertet. Kontext und Wochenverbrauch stimmten mit der zuvor sichtbaren gerundeten Anzeige überein. Das 300-Minuten-Fenster fehlte wie vom Nutzer beschrieben. Der private Export enthielt die Kennzeichnung der unkalibrierten Astra-Schätzung. Der Export wurde lokal auf Inhalt und Dateirechte geprüft.
* Nach dem Neustart zeigte „Dieser Chat“ im dunklen Design die aktuellen Tokenwerte, die Aufteilung in neue und wiederverwendete Eingabe sowie Ausgabe, die Reasoning-Teilmenge und den Kontext. Der Wochenstand fehlte in der rein passiven Version bis zur nächsten Antwort. Der zusätzliche Empfänger für `mcp-response` allein löste dies im getesteten Desktop nicht.
* Die separate Abfrage `account/rateLimits/read` lieferte das Wochenfenster. Der anschließende Start über `--wayland --online --read-limits --ui-status` meldete den Empfang des Kontingents, die gefüllte Wochenanzeige und den sichtbaren Thread. Der Nutzer bestätigte die Prozentanzeige vor der ersten Nachricht. Die Erweiterung löste keine Modellanfrage aus.
* Der manuelle Import des privaten Qualitätswertes sowie zwei parallele, aktive Desktop-Threads sind nicht bestätigt. Die automatisierten Tests verwendeten dafür isolierte Daten.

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
| `test_metrics.py` | 23 bestanden | Explizite ID, parallele Verläufe, fehlende und manipulierte Dateien, SQLite-Zuordnung, Kompaktierung, Änderungssignale, Reasoning, Qualitätsheuristik, private Exporte |
| `test_events.mjs` | 14 bestanden | Filter, Kontowechsel, Teilstände, Startkontingente, Wochenfenster, Ablauf, Cache, Qualitätskennzeichnung, Duplikate, Python-JSON im Renderer |
| `test_history.mjs` | 8 bestanden | Opt-in, getrennte Threads, Wiederaufnahme, Ablauf nach 24 Stunden, Kompaktierung, Manipulation, Speicherfehler, Abschalten |
| `test_quota.py` | 7 bestanden | Lokale synthetische Protokollpartner, Limitwahl, Antwort-ID, Fehler, Zeitlimit, Prozessende und Begrenzung der Rückgabefelder |
| `test_compact_hooks.py` | 8 bestanden je Runtime | Synthetischer Kompaktierungszyklus, Wiederherstellung und echte Abfrage von `hooks/list`. Alle drei optionalen Hooks blieben `untrusted`. |
| `test_handoff.py` | 6 bestanden | Eindeutige Quelle, Fehlerfälle, Maskierung, Länge und Dateirechte |
| `test_dashboard.py` | 8 bestanden | Originalgenerator im Testprofil, JSON-Erkennung, CSP, MCP-Protokoll und Bereitstellung auf Klick |
| `test_install.py` | 15 bestanden | Paket, Prüfsummen, Fremdverzeichnis, Links, Sperre, Renderer- und Messadapter-Austausch, Startmetadaten, Netzwerkoption, Fehlerbehandlung, gefilterte Diagnose und vollständiger Lebenszyklus an echter Paketkopie |

Damit bestanden 1.180 ausgewählte bestehende Python-Tests aus der Bestandsaufnahme sowie 89 neue Python- und Node-Testfälle. Hinzu kommen die gesondert erfassten UI-Läufe. Der erste Lauf der Codex-Suite entdeckte genau einen Pfadfehler im Test selbst. Der Aufruf wird jetzt durch `shlex.split` zerlegt. Testauswahl und Referenzpfade stehen in der [Funktionsmatrix](FEATURE_PARITY.md).

## UI und Host

In Phase 2 prüfte Firefox zwei Fenster im selben leeren Profil, getrennte Thread-Zähler, Wiederaufnahme nach Neuladen und Abschalten der Speicherung. Simulierte Datei-Handles lieferten einen neuen Stand nach Austausch, einen Zugriffsverlust und ein verspätetes Ergebnis nach dem Threadwechsel. Die Leiste verwarf die veralteten Werte. Der native Test in Owl prüfte zusätzlich die Übergabe eines synthetischen Wochenwerts beim Start, die laufende Chatansicht, den Wechsel zum Profilbericht und das Einlesen der markierten Qualitätsbewertung. Ein erneuter Lauf zeigte ein Zeitproblem beim Schließen. Die Bereinigung erfolgt jetzt synchron beim Klick. Der abschließende Test bestand.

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
python3 -I -B test_watch_quality.py
python3 -I -B test_quality_feed.py
python3 -I -B test_approved_threads.py
python3 -I -B test_quota.py
python3 -I -B test_handoff.py
python3 -I -B test_dashboard.py
node --test --test-isolation=none test_events.mjs test_history.mjs test_insights.mjs
for binary in /usr/lib/chatgpt/resources/codex "$active"
    env GPT_UI_TEST_APP_SERVER="$binary" python3 -I -B test_compact_hooks.py
end
env GPT_UI_TEST_IMAGE=1 GPT_UI_TEST_APP_SERVER="$active" python3 -I -B test_install.py
python3 -I -B benchmark.py
node test_band_ui.cjs
node test_dashboard_ui.cjs
```

Der zweite Codex-Pfad ist der auf diesem Rechner beobachtete Pfad. Vor einem Lauf auf einem anderen System neu bestimmen. [Installationsanleitung](INSTALL_CHATGPT_DESKTOP.md) und [Roadmap](ROADMAP.md) beschreiben den nativen Test und die ausstehende Abnahme.

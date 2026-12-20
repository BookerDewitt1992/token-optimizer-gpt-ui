# Roadmap

## Erreicht am 20.12.2026

* Die [Projektgrundlage](PROJECT_CONTEXT.md) ist lokal gesichert. Die [Funktionsmatrix](FEATURE_PARITY.md) vergleicht den Fork mit den beiden tatsächlich relevanten Codex-Versionen.
* Der Testbuild enthält eine im Dokumentfluss montierte Statusleiste und das bestehende Dashboard als lokale Komponente. Der reguläre MCP-Weg ist als eigener Marktplatz verfügbar. Messung, Kompaktierungsprotokoll und Übergabe sind pro Thread getrennt.
* Die Installation und die Wiederherstellung des Originals sind gegen das reale CachyOS-Paket getestet. [TEST_REPORT.md](TEST_REPORT.md) trennt den Hoststart, die isolierte Komponentenprüfung und den angemeldeten Test.
* **Phase 1** im angemeldeten Codex-Fenster bestätigt „New chat“, Details, Dashboard-Dialog und Live-Werte in einem lokalen Thread. Der Wechsel zwischen diesem Thread und einem leeren Chat erhält die Zuordnung im selben Fenster.
* **Phase 2** ergänzt die Chat-Auswertung, den optionalen Tokenverlauf, die lokale Qualitätsheuristik und den Startabruf der Kontingente. Der Wochenstand erschien ohne neue Nachricht. Der Nutzer bestätigte die Anzeige im angemeldeten Fenster. Zwei parallele Browserfenster und simulierte Dateizugriffe sind automatisiert geprüft.
* Der öffentliche Fork ist mit Version 5.13.88 synchronisiert. Die aktualisierte Engine und das neue Dashboard sind in der getrennten Vorschau installiert. Der Kompaktmodus erhält die Wochenanzeige. Ein Klick auf das Qualitätssymbol öffnet den Bereich für die passende Messdatei. Die Tests decken auch die Kompaktierung in einem zweiten Fenster und erneutes Lesen mit einem Firefox-Datei-Handle ab. Der Nutzer hat „Woche“ in der aktualisierten Testkopie bestätigt. Für den ausdrücklich freigegebenen Einzelchat ist eine optionale Neubewertung beim Start eingerichtet. Der Renderer meldete nach dem Neustart den sichtbaren Qualitätswert im gebundenen Thread.
* **Phase 2, erweiterte Leiste**. Die aktuelle Oberfläche zeigt Kontext, Qualität, gemeldete Kontingente und Cache in beiden Ansichten. Per Klick lassen sich die aktuellen Werte in der Leiste erklären. Warnungen haben Vorrang vor Einsparungen. Die eingebettete Profilauswertung kann eine ausgewählte Datei bei Änderungen erneut lesen. Die laufende Bewertung des gebundenen Testchats ist mit `--watch-quality` an die Vorschau gekoppelt. Die automatische Übernahme und anschließende Bestätigung im angemeldeten Fenster sind geprüft.

## Abschluss Phase 2 · Testkopie

Die Leiste und die Chatansicht übernehmen Sitzungsalter, Tool-Aufrufe, Kompaktierungen und Checkpoints aus der passenden laufenden Messung. [Explizite Mehrfachauswahl](INSTALL_CHATGPT_DESKTOP.md#getrennte-freigabe-für-mehrere-testchats) und Einzelbindung sind eigenständige Modi. Zwei unabhängige Auswertungen und der Wechsel zwischen zwei ausgewählten und einem nicht ausgewählten Thread sind mit synthetischen Daten geprüft. Für die angemeldete Vorschau gilt nur die ursprüngliche Einzelbindung.

Cache-Ablauf und nachweislich vermiedene Modelltoken bleiben ohne verlässliche Quelle offen. Die [Funktionsmatrix](FEATURE_PARITY.md) und die [bekannten Grenzen](KNOWN_LIMITATIONS.md) trennen die erreichte Abdeckung von den verbleibenden Abnahmetests.

## Phase 3 · Entwicklungsumfang in der Testkopie abgeschlossen

Die Kontextkarte zeigt bei ausreichenden Live-Werten die Belegung vor und nach der Kompaktierung. Der optionale [Checkpoint-Export](desktop/token-optimizer-chatgpt-desktop/COMPACTION.md) ergänzt die automatischen Zwischenstände bei 20, 35, 50, 65 und 80 Prozent. Der Export kann alle Hooks auf einzeln freigegebene Testthreads beschränken. Der reine Registrierungstest auf zwei Codex-Versionen lässt alle Einträge zunächst ungeprüft. Die angemeldete Vorschau läuft weiterhin ohne aktivierte Hooks.

Der [Hosttest](desktop/token-optimizer-chatgpt-desktop/HOST_CYCLE.md) hat die Reihenfolge der Ereignisse sowie die Wiederherstellung nach manueller und automatischer Kompaktierung im gebündelten Codex geprüft. Der [Neustart mit Übergabe](desktop/token-optimizer-chatgpt-desktop/HANDOFF.md) nimmt einen geprüften Checkpoint oder den aktuellen Verlauf als Quelle. Die Leiste verwirft eine veraltete Vorschau. Die Übernahme in ein neues Gespräch bleibt eine bewusste Auswahl.

Die fünf [Projektwerkzeuge](desktop/token-optimizer-chatgpt-desktop/WORKSPACE_TOOLS.md) ermöglichen Delta Reads, Strukturkarten, gekürzte Suche, Ausgabezusammenfassungen und gezieltes Nachlesen. Sie sind über eine separate Projekt- und Chatfreigabe nutzbar. Die Leiste erkennt Fehlerserien und Einbrüche der Cache-Trefferquote. Die [Funktionsmatrix](FEATURE_PARITY.md) beschreibt die Grenzen automatischer Ersetzung und des Cache-Managements. Der Testbetrieb mit echten Arbeitsinhalten ist separat freizugeben.

## Nächster Abnahmeschritt

Weitere manuelle Tests erfolgen in der separaten Vorschau. Die erste Testanfrage hat der Nutzer selbst gesendet. Die Erweiterung startet keine Modellaufrufe.

1. In einem normalen ChatGPT-Chat die sichtbare Position und Trennung von Codex prüfen. Im Desktop bei kleinen Fenstern, neben weiteren Portalnutzern und bei Eingabefokus kontrollieren, dass die Leiste keine Bedienelemente verdeckt.
2. Mit zwei unterschiedlich belasteten Threads während des Streamings wechseln. Nur die zugehörigen Ereignisse dürfen die Threadwerte verändern. Kontowerte, Resetzeiten und Ausfall der Dateiquelle vergleichen. Die Zustellung im zweiten Fenster und nach Wiederaufnahme getrennt prüfen. Der parallele Test darf die Bindung des freigegebenen Einzelchats nicht erweitern. Mit zwei Verläufen entfällt der automatische Startwert für die Qualität.
3. Die Lebensdauer der Dateiverbindung bei einem echten atomaren Wechsel für Messdatei und Profilbericht prüfen. Der automatische Startwert ist im gebundenen Testchat bereits geprüft. Das Verhalten echter Datei-Handles nach atomarem Ersatz und die Wiederaufnahme bei aktiviertem lokalen Verlauf prüfen. Die globalen und gesprächsbezogenen MCP-Einstiege im angemeldeten Konto testen.
4. Nur nach separater Aktivierung der Hooks eine vom Host ausgelöste Kompaktierung beobachten und den tatsächlichen Ereignisablauf mit dem lokalen Vorher-Nachher-Protokoll abgleichen. Geschätzte und gemessene Daten getrennt bewerten. Kostenpflichtige Tests brauchen eine bewusste Auswahl.

## Weitere Entwicklung

* Eine freigegebene Schnittstelle für die Aktion im aktiven Thread prüfen. Bei eindeutiger Zuordnung Kontextbereinigung und Übergabe mit Rückmeldung nach Ausführung ergänzen. Keine automatische Übernahme in eine zufällig neue Sitzung.
* Zusätzliche Codex-Ereignisse für SessionEnd und Interrupt getrennt von den existierenden Runnern testen. Die Auswahl relevanter Treffer aus dem [Benchmark](desktop/token-optimizer-chatgpt-desktop/BENCHMARK.md) mit weiteren Dateiformaten und Projekten prüfen.
* Schreibende Dashboard-Funktionen erst nach einem eigenen Bedien- und Berechtigungsmodell für den konkreten Desktop-Kontext integrieren. Keep Warm bleibt von einer verlässlichen Cache-Quelle und ausdrücklicher Aktivierung abhängig.
* Bei einem App-Update Paket, Sicherheitsmechanismen, Renderermerkmale, Protokoll und vollständigen Testlauf erneut prüfen. Keine Veröffentlichung oder Weitergabe von Paketdateien.

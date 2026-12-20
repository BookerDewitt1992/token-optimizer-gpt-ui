# Roadmap

## Erreicht am 20.12.2026

* Die [Projektgrundlage](PROJECT_CONTEXT.md) ist lokal gesichert. Die [Funktionsmatrix](FEATURE_PARITY.md) vergleicht den Fork mit den beiden tatsächlich relevanten Codex-Versionen.
* Der Testbuild enthält eine im Dokumentfluss montierte Statusleiste und das bestehende Dashboard als lokale Komponente. Der reguläre MCP-Weg ist als eigener Marktplatz verfügbar. Messung, Kompaktierungsprotokoll und Übergabe sind pro Thread getrennt.
* Die Installation und die Wiederherstellung des Originals sind gegen das reale CachyOS-Paket getestet. [TEST_REPORT.md](TEST_REPORT.md) trennt den Hoststart, die isolierte Komponentenprüfung und die ausstehende Anmeldung.

## Nächster Abnahmeschritt

Für die Abnahme ist ein eigens angemeldeter Testthread in der separaten Vorschau nötig. Der Nutzer führt die reguläre Anmeldung selbst durch. Keine produktive Sitzung übernehmen. Erst danach lassen sich diese Punkte verlässlich abschließen.

1. Im normalen Chat und in zwei lokalen Codex-Threads die tatsächlichen Composer-Knoten, Höhe, Sichtbarkeit bei kleinen Fenstern und Eingabefokus prüfen. Die Leiste darf nicht in der Nachrichtenspalte schweben oder andere Portalnutzer verdrängen.
2. Mit zwei unterschiedlich belasteten Threads während des Streamings wechseln. Nur die zugehörigen Ereignisse dürfen die Threadwerte verändern. Kontowerte, Resetzeiten und Ausfall der Dateiquelle vergleichen. Die Zustellung im zweiten Fenster und nach Wiederaufnahme getrennt prüfen.
3. Konsistenz zwischen Messdatei und sichtbarer Leiste nachweisen. Datei-Handle nach atomarem Ersatz, Zugriffsverlust, Konto- und Threadwechsel prüfen. Die authentifizierte Desktop-Dateiauswahl und das Öffnen des globalen sowie des gesprächsbezogenen Dashboard-Eintrags testen.
4. Nur nach separater Aktivierung der Hooks eine vom Host ausgelöste Kompaktierung beobachten und den tatsächlichen Ereignisablauf mit dem lokalen Vorher-Nachher-Protokoll abgleichen. Geschätzte und gemessene Daten getrennt bewerten. Kostenpflichtige Tests brauchen eine bewusste Auswahl.

## Weitere Entwicklung

* Eine freigegebene Schnittstelle für die Aktion im aktiven Thread prüfen. Bei eindeutiger Zuordnung Kontextbereinigung und Übergabe mit Rückmeldung nach Ausführung ergänzen. Keine automatische Übernahme in eine zufällig neue Sitzung.
* Zusätzliche Codex-Ereignisse für SessionEnd und Interrupt getrennt von den existierenden Runnern testen. Bei der Kompression gezielt den Verlust relevanter Suchtreffer aus dem [Benchmark](desktop/token-optimizer-chatgpt-desktop/BENCHMARK.md) untersuchen.
* Schreibende Dashboard-Funktionen erst nach einem eigenen Bedien- und Berechtigungsmodell für den konkreten Desktop-Kontext integrieren. Keep Warm bleibt von einer verlässlichen Cache-Quelle und ausdrücklicher Aktivierung abhängig.
* Bei einem App-Update Paket, Sicherheitsmechanismen, Renderermerkmale, Protokoll und vollständigen Testlauf erneut prüfen. Keine Veröffentlichung oder Weitergabe von Paketdateien.

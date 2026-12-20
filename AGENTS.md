# Token Optimizer – GPT UI

Verbindliche Grundlage ist [PROJECT_CONTEXT.md](PROJECT_CONTEXT.md). Der dortige Systemstand vom November ist historisch. Bei einer Fortsetzung zuerst PROGRESS.md, ROADMAP.md, KNOWN_LIMITATIONS.md und TEST_REPORT.md lesen. Auf Deutsch kommunizieren.

- Im Fork auf `feature/chatgpt-desktop` arbeiten. Lokale, nachvollziehbare Commits. Keine Pushes, Releases oder Upstream-PRs ohne Freigabe. Lizenzdateien, Herkunft und Hinweise erhalten.
- Änderungen vorrangig in `desktop/token-optimizer-chatgpt-desktop/` halten. Bestehende Engine und reine Desktop-Logik nutzen. Plattformübergreifende Änderungen separat testen.
- Ausschließlich eigene Testprofile und Testkopien verwenden. Keine Änderungen an der installierten App, produktiven Konfigurationen oder Sitzungen ohne ausdrückliche Zustimmung. Keine Sicherheitsmechanismen umgehen. Bei unbekannter Paketversion oder abweichenden Prüfsummen abbrechen.
- Keine Secrets, Gesprächsinhalte, Datenbanken, App-Dateien, lokalen Profile oder erzeugten Dashboards einchecken. Mit synthetischen Testdaten und temporärem HOME und CODEX_HOME testen. Vor dem Commit die vorgemerkten Dateien einzeln prüfen.
- Lokale Codex-Threads eindeutig binden. Keine fremden Sitzungen als Ersatz, keine erfundenen Messwerte oder impliziten Modellanfragen. Eine Seitenansicht zählt nicht als Nachweis der Composer-Integration.
- Nach jeder Phase Fortschritt, offene Grenzen und reproduzierbare Prüfergebnisse aktualisieren.

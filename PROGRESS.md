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

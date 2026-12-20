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

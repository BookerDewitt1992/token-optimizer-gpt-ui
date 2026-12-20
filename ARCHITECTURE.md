# Architektur der ChatGPT-Testintegration

## Grenzen der Integration

[PROJECT_CONTEXT.md](PROJECT_CONTEXT.md) legt den privaten Entwicklungsauftrag fest. Der ChatGPT-Teil liegt unter [desktop/token-optimizer-chatgpt-desktop](desktop/token-optimizer-chatgpt-desktop/). Die Claude-Mod und die gemeinsamen Python-Module bleiben unverändert. Der Entwicklungsstand ist auf genau den in [HOST_EVIDENCE.md](desktop/token-optimizer-chatgpt-desktop/HOST_EVIDENCE.md) geprüften Linux-Build begrenzt.

| Quelle | Verarbeitung | Anzeige |
|---|---|---|
| Lokale App-Server-Ereignisse im Fenster | `events.mjs` filtert Herkunft, Fenster, Ports, Host und Meldungstyp. Die Antwort auf die Limitabfrage wird zusätzlich zur Aktualisierung verarbeitet. | Statusleiste und Chatansicht des Dashboards. Kontingente gelten für das Konto. |
| Explizite Thread-UUID im Testprofil | `metrics.py` liest den passenden Rollout, optionale SQLite-Zuordnung und vorhandene Optimizer-Dateien. `publish.py` hält einen privaten Export aktuell. | Die Leiste kann eine bewusst ausgewählte Messdatei einlesen. |
| Bericht der Codex-Engine | `install.py report` nutzt `measure.py` im Testprofil. `dashboard.py` extrahiert die JSON-Daten und prüft das Format. | Dashboard über die Leiste per Dateiauswahl oder über das MCP-Plugin per UI-Anforderung. |
| Kompaktierung durch den Host | Optionale Hooks in `compact_hooks.py` prüfen Quelle, Sitzung und Turn. | Ein lokaler Checkpoint und ein Vorher-Nachher-Protokoll. Wiederherstellung ist gesondert aktivierbar. |
| Ausdrücklich vorbereitete Übergabe | `handoff.py` liest einen eindeutigen Rollout, maskiert bekannte vertrauliche Muster und begrenzt den Text. | Die Vorschau lässt sich nach Prüfung kopieren. Der Nutzer bestimmt das Ziel und sendet selbst. |

## Renderer

[build.mjs](desktop/token-optimizer-chatgpt-desktop/build.mjs) bindet Formatierung und SVG-Maskottchen direkt aus dem Claude-Paket ein. [renderer_package.py](desktop/token-optimizer-chatgpt-desktop/renderer_package.py) erzeugt daraus zusammen mit dem Dashboard eine einzige lokale JavaScript-Ressource und fügt dem kopierten Einstieg eine externe Skriptreferenz hinzu. Die Erweiterung benötigt keine neuen IPC-Methoden, keine Änderung der Content Security Policy und keinen externen HTTP-Dienst.

Die [Leiste](desktop/token-optimizer-chatgpt-desktop/band.mjs) beobachtet den Dokumentbaum sowie Größenänderungen der möglichen Eingabebereiche. In Codex nutzt sie das erste vorgesehene Portal des eindeutig sichtbaren Eingabebereichs. In „New chat“ (`home`) ignoriert sie auch eine bereits vorbereitete ID. Erst im Gespräch (`thread`) darf eine gültige ID Messdaten zuordnen. In ChatGPT- und Work-Startformularen steht die Leiste als erstes Formularelement ohne lokale Thread-Werte. Bei uneindeutiger Auswahl zieht sie sich zurück.

Die Anwendung behält die Kontrolle über Texteingabe und Versand. Details, Kompaktmodus und Bewegung werden separat als Einstellungen gespeichert. Ein Threadwechsel verwirft Dateihandles und Übergabetext. Der Kontowechsel leert auch den Speicher der Messwerte.

Die Messung hält bis zu 32 Threads im Renderer und bis zu 16 Parserstände im Python-Prozess. Die beiden Wege haben keinen gemeinsamen Schreibzugriff. Hostereignisse dienen nur der Anzeige. Die Leiste verwendet keinen Zugriff auf die interne Electron-Bridge, authentifiziert sich nirgends und setzt keine Berechtigungen. Die manuell ausgewählte Messdatei ergänzt nur denselben Thread. Einzelheiten zur zeitlichen Zuordnung stehen in [METRICS.md](desktop/token-optimizer-chatgpt-desktop/METRICS.md).

Die optionale Startbewertung ist an den Prüfwert des explizit gewählten Exports im Ein-Thread-Testprofil gebunden. Der Starter prüft den lokalen Verlauf vor dem zusätzlichen App-Server für die Kontingente. So kann dessen Beendigung die Dateiprüfung des aktuellen Starts nicht beeinflussen. Die kurzlebige Vorschau erhält einen SHA-256-Vergleichswert für die Thread-ID, drei Vergleichszähler und die Bewertung. Ein während der Zuordnung erfolgter Kontowechsel verhindert die Übernahme. Die Bewertung gelangt weder in den lokalen Tokenverlauf noch ins dauerhafte App-Abbild.

Optional speichert [history.mjs](desktop/token-optimizer-chatgpt-desktop/history.mjs) den letzten numerischen Tokenstand pro Thread für bis zu 24 Stunden im Testprofil. Jedes Fenster reagiert auf Änderungen des lokalen Speichers. Übernommene Werte erhalten einen sichtbaren Herkunftshinweis. Kontingente, Dateiinhalte und Bewertungen bleiben außerhalb des Verlaufs. Die Einwilligung in die lokale Speicherung ist unabhängig von der optionalen Qualitätsberechnung in Python. Eine Kompaktierung ohne verfügbare Zähler hinterlegt bei aktiver Speicherung einen Zeitstempel mit leeren Zahlenfeldern. Damit verwerfen andere Fenster ältere Kontextstände. `localStorage` bietet keine Transaktion über parallele Lese- und Schreibvorgänge.

## Dashboard

[live.mjs](desktop/token-optimizer-chatgpt-desktop/live.mjs) zeigt in „Dieser Chat“ dieselben Messwerte wie die Leiste. Die Datenaufbereitung berechnet die neue Eingabe als Differenz aus Eingabe und Cache-Treffern und prüft vor der grafischen Aufteilung die Summen. Erst „Profilbericht“ lädt die Oberfläche für den übergreifenden Bericht. Schließen und Threadwechsel entfernen beide Ansichten aus dem Dokument.

Die [offiziellen Plugin-Erweiterungen](https://developers.openai.com/plugins/build/extensions) bieten einen globalen Einstieg und einen Tab im Gespräch. Der Installer erzeugt die Manifeste eines lokalen Marktplatzes. Die app-spezifischen Werkzeuge kommunizieren über stdio. Der Bericht gelangt bei explizitem Abruf in die UI-Metadaten. Es gibt keinen Tool-Rückgabewert mit Berichtstext für das Modell.

Der Leistenknopf öffnet das Dashboard innerhalb des bestehenden Fensters als Dialog. Owl beschränkt die Navigation zu zusätzlichen privilegierten `app:`-Frames. Deshalb portiert [panel.js](desktop/token-optimizer-chatgpt-desktop/panel.js) dieselbe lokale Vorlage auf eine Komponente im aktuellen Dokument. Das Skript hat einen eigenen DOM-Bereich, Navigation und Einstellungen. Die zusammengebauten HTML-Ausgaben durchlaufen beim Einfügen einen eingeschränkten Satz von Elementen und Attributen. Die aus Dateien gelesenen Daten werden niemals als JavaScript ausgeführt. Die Funktionen zum Schreiben über den Upstream-Daemon fehlen in dieser Ansicht. [DASHBOARD.md](desktop/token-optimizer-chatgpt-desktop/DASHBOARD.md) beschreibt beide Wege.

## Testkopie und Rückkehr zum Original

Der [Installer](desktop/token-optimizer-chatgpt-desktop/install.py) prüft Paket, Architektur, Build-Metadaten und fünf SHA-256-Werte. Nur eine separate Kopie erhält den neuen Renderer. Die Hostdateien einschließlich Preload, die Fuses, der Startpfad der Hauptanwendung und die lokalen Paketdateien bleiben unverändert. Beim neuen Renderer werden alle Dateien und Blöcke geprüft. Die lokale Prüfsummenliste dient der Erkennung von Änderungen und ersetzt keine Signatur. Im Falle einer Integritätsmeldung ist der Test abzubrechen.

Das Testverzeichnis trennt `image/` von `profile/`. Im ersten liegen Originalbackup des Renderers, App-Kopie, Marktplatz, Prüfmanifest und Hook-Vorschau. Das zweite gehört dem Nutzer und überlebt Reparatur, Rollback und Deinstallation. Eine Dateisperre trennt laufende Tests von Änderungen am Paket. Für neue Abbilder wird ein Zwischenverzeichnis verwendet. Der Installer erkennt fremde Dateien, übernimmt keine Benutzerkonfiguration und lädt keine automatischen Upgrades. Bei einem Host-Update ist eine neue Prüfung erforderlich. Das Testplugin übernimmt die Engine-Version des Codex-Manifests. Bei Abweichungen sind Teilupdates gesperrt. Der vollständige Neuaufbau und die Rücknahme bleiben möglich.

[smoke.py](desktop/token-optimizer-chatgpt-desktop/smoke.py) startet die App mit Bubblewrap. Die automatische Prüfung ist netzlos. Der Prozess sieht weder das normale Benutzerprofil noch den laufenden App-Prozessraum. Das Profil des Tests ohne Fenster ist flüchtig. Die Wayland-Vorschau hat Zugriff auf den eigenen Display-Socket und das separate Lab-Profil. Der Anwendungsverkehr bei einem manuell gewählten Online-Start unterliegt dem Verhalten der Desktop-App.

Der optionale Startabruf der Kontingente läuft im selben isolierten Profil mit der geprüften Codex-Runtime. Der Launcher übergibt zwei begrenzte numerische Datensätze über ein HTML-Metadatenfeld einer temporären, geprüften Kopie. Die Prüfsummen werden mit dem regulären Renderer-Build neu gebildet und geprüft. Konto-IDs, Anmeldedaten, Antworttexte und ungekürzte Protokollantworten gelangen nicht in diese Kopie. Der dauerhafte Renderer bleibt frei von Kontingentdaten. Die Zeitzone für die Reset-Anzeige stammt aus der schreibgeschützt verfügbaren Systemdatei `/etc/localtime`.

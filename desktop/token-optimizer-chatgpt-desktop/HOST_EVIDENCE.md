# Befund am Linux-Desktop

Stand 20.12.2026. Grundlage sind die lokal installierten Paketdateien und öffentliche Schnittstellen. Die statische Prüfung startete die App nicht und las weder Nutzerprofile noch Sitzungen. Sie kann weder die Gestaltung der laufenden App noch die Zustellung von Meldungen in einem bestimmten Fenster bestätigen.

## Paket und Runtime

* `pacman -Qi chatgpt-desktop` meldet das CachyOS-Paket `26.1215.40051-1` für x86_64. Es verpackt die offizielle Binärdatei neu, ersetzt `chatgpt-desktop-bin` und stellt den alten Namen bereit. Der Alias allein unterscheidet diese Pakete nicht.
* `/usr/bin/chatgpt` verweist auf `/usr/lib/chatgpt/codex-launcher`. Der Starter führt dort `ChatGPT` aus. `resources/linux-package-metadata.json`, `resources/owl-electron-app.json` und `version` belegen Marke ChatGPT, Produktionsbuild 26.1215.40051, Owl und Version 159.0.8154.113. Die Paketmetadaten in `resources/app.asar` nennen Build 44273.
* Die mitgelieferte `resources/codex` meldet `0.179.0-alpha.5.1`, die System-CLI `0.179.0`, die vorrangige CLI unter `~/.local/bin` dagegen `0.153.4`. Der Host berücksichtigt auch alternative CLI-Pfade, Host-Konfiguration und eine lokale Daemon-Option. Ein CLI-Aufruf über den Suchpfad belegt deshalb keine Version des laufenden App-Servers. Im isolierten Prozessraum der Dateiprüfung war kein Desktop-Prozessbaum sichtbar.

Die folgenden Pfade sind relativ zu `/usr/lib/chatgpt`. Die lokalen SHA-256-Werte dienen dem Wiedererkennen desselben Builds. Sie ersetzen die Signaturprüfung des Paketmanagers nicht.

| Datei | SHA-256 |
|---|---|
| `ChatGPT` | `0ad5250cb32d013ed4f1d02151c3966060e478abdd24014eee416faa254a68dd` |
| `codex-launcher` | `aab6b1105d7273443234e77412fbaa35ff9e04098ac63c2f73ae8e87afb43bd2` |
| `resources/codex` | `a0cf6db450c63382a7b403e7a099c0e1e039d5c920462a670bd8bdcb5b0c1ea4` |
| `resources/app.asar` | `0efe834c7d3d5befc3982b9334c54fe81cd73576d02142e574f028a45f564b37` |
| `resources/webview.asar` | `37e67606551fdd7cc35ec36567158dfd4fb684332c2797e765eeaa48234bfc2b` |

## Integrität und Isolation

Der Vergleich aller Dateiinhalte und Blöcke mit den SHA-256-Einträgen der beiden ASAR-Header ergab keine Abweichung. Das Hostarchiv hat 876 Dateien, davon 7 ausgelagert, mit 877 Blöcken. Das Rendererarchiv hat 15.328 Dateien mit 15.334 Blöcken. Die Größen betragen 29.890.561 und 442.650.801 Byte. In `.vite/build/early-bootstrap.js` des Hostarchivs wird das benachbarte `webview.asar` separat gefunden.

Die im ELF erkannte Electron-Fuse-Folge V1 ist `010011001`. [Index 4 und 5](https://github.com/electron/fuses/blob/main/src/config.ts) stehen für die eingebettete ASAR-Prüfung und das Laden der App aus ASAR. Beide sind gesetzt. [Electron dokumentiert](https://www.electronjs.org/docs/latest/tutorial/fuses) die eingebettete Inhaltsprüfung für macOS und Windows. Der [Upstream-Code](https://github.com/electron/electron/blob/main/shell/common/asar/archive.cc#L252-L274) beschränkt die Headerprüfung auf diese Plattformen. Die lokale Owl-Laufzeit enthält allgemeine ASAR-Prüfmeldungen. Für eine gesonderte Bindung des Renderer-Headers fand sich kein eindeutiger Nachweis. Daraus folgt keine Freigabe für Änderungen an Owl. Weder Fuses, Prüfungen, Signaturen, Preload noch Sicherheitsrichtlinien abschwächen. Bei einer Integritätsmeldung abbrechen.

Im Host-Chunk `early-bootstrap-134-6290eb278b386a54.js` sind für das Hauptfenster Kontextisolation und deaktivierte Node-Integration erkennbar. `preload.js` stellt eine interne Bridge bereit. Die CSP in `webview/index.html` erlaubt bei `frame-src` und `connect-src` keinen direkten Zugriff auf den lokalen Dashboard-HTTP-Port. Der [dokumentierte MCP-Weg](https://developers.openai.com/plugins/build/extensions) bietet Sidebar und Thread-Tab. Der Renderer enthält im Chunk `749749.9d244c1239.js` die Verarbeitung von `openai/ui`, `entrypoints` und `openai/settings`. Freischaltung, Installation und Funktion im jeweiligen Konto bleiben gesondert zu prüfen.

## Eingabefeld und Ereignisse

Die folgenden Befunde unter `webview/assets/async/` sind interne Hinweise für genau diese App-Version. Die [öffentliche Erweiterungsspezifikation](https://github.com/openai/mcp-extensions/blob/main/docs/spec.md) beschreibt Erwähnungen im Composer, jedoch keinen dauerhaft verfügbaren Platz für eine eigene Leiste darüber.

Die [Desktop-Befehle](https://learn.chatgpt.com/docs/reference/slash-commands) enthalten `/status` für Kontext und Kontingente. Die im [Changelog](https://learn.chatgpt.com/docs/changelog) für Codex CLI 0.178.0 angekündigten [MCP-Anbieter für `/statusline`](https://github.com/openai/codex/pull/66774) gestalten die Fußzeile im Terminal. Für ein Dashboard kommen die [offiziellen Plugin-Einstiege](https://developers.openai.com/plugins/build/extensions) in der Seitenleiste oder im Seitenbereich des Chats infrage.

| Fundstelle | Beobachtung und Konsequenz |
|---|---|
| `25888.01f75f6f69.js`, `632125.6dec7cd5b4.js`, `126466.c7be7d433a.js` | Unter „General“ ist die Option „Show context usage“ vorgesehen. Sie zeigt die Belegung aus der letzten Tokenmeldung und der Fenstergröße. Der Standardwert von `show-context-window-usage` ist aus. Der persönliche Schalter wurde weder abgefragt noch verändert. |
| `749749.9d244c1239.js` | Der Renderer erkennt für `_meta["openai/ui"].entrypoints` die Typen `deepLink`, `global`, `thread`, `settings` und `file`. Für das interne Portal oberhalb des Eingabefeldes war keine entsprechende Registrierung erkennbar. |
| `575193.c0f2e6faea.js`, `852606.f381242e0e.js`, `725967.af01a9c505.js` | Codex setzt `data-codex-composer-root` und übernimmt die Art der Ansicht als `data-composer-placement`. „New chat“ verwendet `home`, ein Gespräch `thread`. Das erste direkte Kind im fertig geladenen Eingabebereich ist ein `data-above-composer-portal`. Es kann im leeren Zustand per CSS versteckt sein. Die Sichtbarkeitsprüfung gilt dem äußeren Element. Die vorläufige Startansicht ohne Portal, Fortschritts- und Einrichtungsanzeigen bleiben unberührt. Nur `thread` kann eine `data-above-composer-conversation-id` zuordnen. |
| `783771.a9a4c9b79e.js`, `464366.8b48755208.js` | Der ChatGPT-Composer nutzt ein Formular mit `data-chatgpt-composer` und `data-composer-placement`. In Work Home kann das erste Attribut fehlen. Dort verlangt der Adapter `data-thread-find-composer="true"`, `home` und ein direktes Portal. Die gemeinsamen Merkmale `data-composer-body` und `data-composer-input` reichen zur Unterscheidung nicht. Beide Formulare liefern keinen Nachweis eines lokalen Codex-Threads. |
| Host `.vite/build/app-server-host.js` und Renderer `749749.9d244c1239.js` | Der App-Server-Host verpackt Benachrichtigungen in `mcp-notification`. Der Renderer verarbeitet Benachrichtigungen unter anderem als synthetisches DOM-Ereignis `message`. `thread/tokenUsage/updated` liefert die Zuordnung über `params.threadId`. `account/rateLimits/updated` gehört zum Konto. Die Weiterleitung kann je nach Fenster und Sitzung gefiltert sein. Vorhandene Methoden wie `thread/compact/start` belegen keine Plugin-Berechtigung. |

Für rein lesende Auswertungen müssen Fensterquelle, eigene Origin, lokaler Host, Nachrichtentyp, Methode und einzelne Datenfelder geprüft werden. Keine Port-Übergaben annehmen oder Rohmeldungen aufzeichnen. DOM-Ereignisse sind nachbildbar und berechtigen zu keiner Aktion. Bei Konto- oder Sitzungswechseln gelten alte Werte nicht weiter. Bei geänderten Versionen sind die Fundstellen neu zu verifizieren.

## Ergänzende Laufzeitprüfung

Im angemeldeten Testprofil zeigte die erste Codex-Startansicht noch keine Leiste. Nach Erweiterung des Selektors um `home` meldete die separate Wayland-Kopie `home in viewport`. Der Nutzer bestätigte die Leiste oberhalb der Projektwahl, das Öffnen der Details und die Dateiauswahl im Dashboard-Dialog. Im folgenden lokalen Thread zeigte die Leiste Live-Werte. Die Zuordnung blieb beim Wechsel zur Startansicht und zurück erhalten. Das Signal `chatgpt in viewport` belegt im selben Lauf auch ein erkanntes Formular. Es unterscheidet die Formularvarianten nicht und ersetzt keine Sichtprüfung.

Außerhalb des isolierten Prozessraums wurden ausschließlich die Namen der Programme, die Elternbeziehung und das Vorhandensein des festen Unterbefehls `app-server` geprüft. Ein direkter Kindprozess von ChatGPT war der npm-Build von `@openai/codex-linux-x64` in Version **0.177.3**. Es wurden keine Argumentlisten oder Umgebungsvariablen protokolliert. Das ist eine Momentaufnahme. Die isolierte Kopie meldete beim eigenen Start **0.179.0-alpha.5.1** und eine Verbindung zum lokalen App-Server.

In beiden Versionen lieferte eine Abfrage von `mcpServerStatus/list` mit einem separaten Profil den erwarteten lokalen Plugin-Namen, beide Werkzeuge mit Sichtbarkeit `app`, die Ressource und die Einträge `global` und `thread`. Der reguläre CLI-Installer akzeptierte den lokal erstellten Marktplatz. Die tatsächliche Anzeige der Menüpunkte im angemeldeten Konto bleibt offen.

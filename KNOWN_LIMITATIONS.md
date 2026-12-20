# Bekannte Grenzen

## Noch offen im angemeldeten Desktop

* Die Leiste ist in der angemeldeten Codex-Startansicht und einem lokalen Testthread sichtbar. Für den Wechsel zwischen beiden Ansichten ist die Zuordnung bestätigt. Der manuelle Test mit zwei aktiven Threads, parallelen Fenstern, laufender Antwort und nach einem Neustart steht noch aus. Die Messwerte im Renderer sind flüchtig.
* Der Dashboard-Dialog öffnete sich im angemeldeten Fenster bis zur Dateiauswahl. Dateiimport und alle elf Ansichten liefen in Owl mit synthetischen Daten. Der Import eines realen Berichts, Überlappungen mit anderen Portalnutzern und die optische Prüfung im normalen ChatGPT-Chat sind offen.
* Für die [offiziellen Erweiterungen](https://developers.openai.com/plugins/build/extensions) ist kein dauerhafter Steckplatz oberhalb des Eingabefeldes dokumentiert. Die internen DOM-Merkmale und Fensterereignisse können sich ändern. Die Leiste ist nur in der separaten, versionsgebundenen Testkopie enthalten. Die lokale Registrierung der MCP-Menüpunkte wurde über zwei App-Server verifiziert. Sichtbarkeit und Freischaltung im Konto sind offen.
* Normale ChatGPT-Chats erhalten keine lokalen Codex-Messungen. Bei mehreren gleichzeitig sichtbaren Eingabefeldern bleibt der Adapter vorsichtshalber inaktiv. Eine unbekannte Größe wird mit „–“ angezeigt. Einige frühe Hostmeldungen können beim Laden fehlen.

## Messung und Aktionen

* Der letzte gemeldete Tokenverbrauch ist eine Näherung für den Füllstand. Sitzungssummen, letzte Anfrage, wiederverwendete Eingabe und Kontingente sind unterschiedliche Größen. Die Cache-Laufzeit ist unbekannt. Keep Warm ist inaktiv. Die Schätzung der Sitzungsersparnis aus dem Optimizer ist keine Rechnungs- oder Abolimitmessung.
* Für zusätzliche Messdaten ist eine explizite Messdatei nötig. Dateiauswahl ohne dauerhaft nutzbares Handle ergibt einen Einzelstand. Ein Threadwechsel erfordert eine neue Auswahl. Die Statusleiste zeigt den zuletzt bekannten Git-Branch vom Start und live gezählte Tools erst ab Beobachtungsbeginn. Die Meldungen eines Kontos können in anderen Fenstern fehlen.
* Der Dashboard-Bericht ist ein profilweiter Stand. Die Anzeige kann filtern und Ansichten wechseln. Schreibende Daemon-Aktionen, automatische Neubildung und spätere Transkriptabfragen sind deaktiviert. Lokale Berichte und Übergaben können weiterhin private Inhalte enthalten. Vor einer Übernahme prüfen. Kopieren kann den Zwischenablageverlauf des Systems erreichen.
* Die Hooks sind als zu prüfende Konfiguration exportiert. Die automatischen Prüfläufe erteilten kein Vertrauen und starteten keine Modellanfrage. Das Anstoßen von Kompaktierung im laufenden Desktop, eine automatische Kontextübergabe in ein neues Gespräch sowie dynamisches Modellrouting sind offen. Die [Funktionsmatrix](FEATURE_PARITY.md) enthält weitere Unterschiede zur Claude-Mod, insbesondere bei der Ersetzung von Tool-Ausgaben.

## Betrieb

* Ausgelegt auf CachyOS x86_64 mit `chatgpt-desktop 26.1215.40051-1`. Bei einem anderen Build abbrechen. Das Testverfahren verändert keine Integritätsmechanismen. Für eine andere Owl-Version wird keine Verträglichkeit angenommen.
* Die grafische Vorschau bindet nur das Testprofil und den Wayland-Socket ein. Ein Browser-Login, Schlüsselbund, D-Bus-Dienste oder reguläre Projektpfade können fehlen. Die Internetverbindung ist standardmäßig aus. Der Host versucht beim Start eigene Netzwerkzugriffe, die im Offline-Test scheitern. Die Erweiterung fügt keine eigene Telemetrie hinzu.
* Unter `/tmp` kann Codex die Anlage seiner Hilfsprogramme ablehnen. Der App-Server und die geprüften Operationen liefen dennoch. Temporäre Abbilder verschwinden spätestens mit der Bereinigung des temporären Dateisystems. Ein dauerhaftes Testprofil sollte außerhalb von `/tmp` und Git angelegt werden.

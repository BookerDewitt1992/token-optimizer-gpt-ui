# Bekannte Grenzen

## Noch offen im angemeldeten Desktop

* Die Leiste ist in der angemeldeten Codex-Startansicht und im lokalen Testthread sichtbar. Wechsel und Neustart sind für diesen Thread bestätigt. Zwei aktive Desktop-Threads mit laufenden Antworten und parallelen Fenstern sind noch manuell zu prüfen. Die optionale lokale Wiederaufnahme wurde mit synthetischen Daten geprüft.
* „Dieser Chat“ wurde mit echten Messwerten im angemeldeten Fenster angezeigt. Dateiimport, die Qualitätsanzeige mit „≈“ und alle elf Bereiche des Profilberichts liefen in Owl mit synthetischen Daten. Der manuelle Import des privaten Einzelstands und eines Profilberichts, Überlappungen mit anderen Portalnutzern und die Sichtprüfung im normalen ChatGPT-Chat sind offen.
* Für die [offiziellen Erweiterungen](https://developers.openai.com/plugins/build/extensions) ist kein dauerhafter Steckplatz oberhalb des Eingabefeldes dokumentiert. Die internen DOM-Merkmale und Fensterereignisse können sich ändern. Die Leiste ist nur in der separaten, versionsgebundenen Testkopie enthalten. Die lokale Registrierung der MCP-Menüpunkte wurde über zwei App-Server verifiziert. Sichtbarkeit und Freischaltung im Konto sind offen.
* Normale ChatGPT-Chats erhalten keine lokalen Codex-Messungen. Bei mehreren gleichzeitig sichtbaren Eingabefeldern bleibt der Adapter vorsichtshalber inaktiv. Eine unbekannte Größe wird mit „–“ angezeigt. Einige frühe Hostmeldungen können beim Laden fehlen.

## Messung und Aktionen

* Der letzte gemeldete Tokenverbrauch ist eine Näherung für den Füllstand. Sitzungssummen, letzte Anfrage, wiederverwendete Eingabe und Kontingente sind unterschiedliche Größen. Die Cache-Laufzeit ist unbekannt. Keep Warm ist inaktiv. Die Schätzung der Sitzungsersparnis aus dem Optimizer ist keine Rechnungs- oder Abolimitmessung.
* Das Wochenlimit kann ohne `--read-limits` nach dem Neustart bis zur nächsten Hostmeldung fehlen. Der zusätzliche Abruf benötigt die Anmeldung im Testprofil. Er aktualisiert den Startwert einmal. Andere Fenster oder Geräte können danach weiteren Verbrauch erzeugen. Das kurze Fenster ist nur bei gemeldeten 300 Minuten sichtbar.
* Die optionale Qualitätsbewertung wertet genau den ausgewählten lokalen Verlauf aus. Für Astra fehlt dem Fork eine kalibrierte Kurve. Der markierte Schätzwert beruht auf einer GPT-5.5-Vergleichskurve. Ein einmaliger Dateiimport liefert keine automatische Neubewertung.
* Für zusätzliche Messdaten ist eine explizite Messdatei nötig. Dateiauswahl ohne dauerhaft nutzbares Handle ergibt einen Einzelstand. Ein Threadwechsel erfordert eine neue Auswahl. Die Statusleiste zeigt den zuletzt bekannten Git-Branch vom Start und live gezählte Tools erst ab Beobachtungsbeginn. Die Meldungen eines Kontos können in anderen Fenstern fehlen.
* Der Dashboard-Bericht ist ein profilweiter Stand. Die Anzeige kann filtern und Ansichten wechseln. Schreibende Daemon-Aktionen, automatische Neubildung und spätere Transkriptabfragen sind deaktiviert. Lokale Berichte und Übergaben können weiterhin private Inhalte enthalten. Vor einer Übernahme prüfen. Kopieren kann den Zwischenablageverlauf des Systems erreichen.
* Die Hooks sind als zu prüfende Konfiguration exportiert. Die automatischen Prüfläufe erteilten kein Vertrauen und starteten keine Modellanfrage. Das Anstoßen von Kompaktierung im laufenden Desktop, eine automatische Kontextübergabe in ein neues Gespräch sowie dynamisches Modellrouting sind offen. Die [Funktionsmatrix](FEATURE_PARITY.md) enthält weitere Unterschiede zur Claude-Mod, insbesondere bei der Ersetzung von Tool-Ausgaben.

## Betrieb

* Ausgelegt auf CachyOS x86_64 mit `chatgpt-desktop 26.1215.40051-1`. Bei einem anderen Build abbrechen. Das Testverfahren verändert keine Integritätsmechanismen. Für eine andere Owl-Version wird keine Verträglichkeit angenommen.
* Die grafische Vorschau bindet nur das Testprofil und den Wayland-Socket ein. Ein Browser-Login, Schlüsselbund, D-Bus-Dienste oder reguläre Projektpfade können fehlen. Die Internetverbindung ist standardmäßig aus. Der Host versucht beim Start eigene Netzwerkzugriffe, die im Offline-Test scheitern. Die Erweiterung fügt keine eigene Telemetrie hinzu.
* Unter `/tmp` kann Codex die Anlage seiner Hilfsprogramme ablehnen. Der App-Server und die geprüften Operationen liefen dennoch. Temporäre Abbilder verschwinden spätestens mit der Bereinigung des temporären Dateisystems. Ein dauerhaftes Testprofil sollte außerhalb von `/tmp` und Git angelegt werden.

# ChatGPT Desktop auf CachyOS testen

Die Vorschau verwendet die vorhandene ChatGPT-Anwendung aus einem separaten, privaten Verzeichnis. Sie ersetzt weder den Systemstarter noch die vorhandene Benutzerkonfiguration. Ohne Anmeldung startet der Host im Testprofil, es fehlt aber die bestätigte Ansicht eines laufenden Threads. Der [Testbericht](TEST_REPORT.md) und die [bekannten Grenzen](KNOWN_LIMITATIONS.md) beschreiben den Stand.

## Voraussetzungen

* Geprüftes x86_64-Paket `chatgpt-desktop 26.1215.40051-1` unter `/usr/lib/chatgpt`. Bei einem Update die Prüfung wiederholen und die Freigabe des neuen Builds abwarten. Prüfwerte keinesfalls ungeprüft übernehmen.
* Lokaler Git-Checkout des Forks mit System-Git, Python ab 3.11 und Node ab 24. Für den Start wird `/usr/bin/bwrap` benötigt. Die grafische Vorschau ist für eine lokale Wayland-Sitzung vorgesehen. Es wird kein `sudo` benötigt.
* Rund 2 GiB für das Testabbild. Für einen Austausch oder eine zusätzliche Testkopie etwa 5 GiB freien Platz einplanen. Das Testprofil und Exporte benötigen weiteren Platz. Die Abhängigkeiten für die Entwickler-UI-Tests stehen im [Testbericht](TEST_REPORT.md).

## Einrichtung in Fish

Alle Befehle ab Projektwurzel. Der erste Aufruf prüft die Systemdateien und den Build. Er richtet keine Kopie ein.

```fish
set adapter desktop/token-optimizer-chatgpt-desktop
set lab "$HOME/token-optimizer-lab"
python3 -I -B "$adapter/install.py" diagnose
python3 -I -B "$adapter/install.py" install --root "$lab"
python3 -I -B "$adapter/install.py" diagnose --root "$lab"
```

Der letzte Pfadteil muss `token-optimizer-lab` heißen. Der Elternordner muss bereits existieren. Der Installer erstellt das private Ziel mit Modus 0700 und verweigert fremde oder verlinkte Verzeichnisse. Installation im Projekt, System-App-Verzeichnis und normalen Codex-Profil ist gesperrt. Die erste Einrichtung schreibt ein Abbild und eine Prüfdatei. Eine wiederholte Installation eines identischen Abbilderstands schreibt das Abbild nicht neu.

Für die in dieser Entwicklungssitzung erzeugte **temporäre** Kopie lässt sich stattdessen der folgende Pfad verwenden, solange das temporäre Dateisystem sie enthält. Die Registrierung und der Bericht sind dort bereits vorhanden.

```fish
set adapter desktop/token-optimizer-chatgpt-desktop
set lab /tmp/to-ui-verify/token-optimizer-lab
python3 -I -B "$adapter/install.py" diagnose --root "$lab"
```

## Offline prüfen und starten

```fish
python3 -I -B "$adapter/smoke.py" --root "$lab"
python3 -I -B "$adapter/smoke.py" --components --root "$lab"
python3 -I -B "$adapter/smoke.py" --wayland --probe --root "$lab"
```

Die ersten beiden Prüfungen verwenden ein flüchtiges leeres Profil ohne Fenster und Netzwerk. `--components` baut eine zweite, kurzlebige Kopie mit einer isolierten Testfläche für die Leiste. Nur dort werden synthetische Ereignisse erzeugt. Die dritte Prüfung öffnet das Testfenster für 18 Sekunden mit dem eigenen Profil. Dafür ein leeres Testprofil verwenden. Der Bericht weist getrennt aus, ob der echte Composer vorhanden war.

Mit folgendem Befehl bleibt die Offline-Vorschau bis zum Schließen geöffnet.

```fish
python3 -I -B "$adapter/smoke.py" --wayland --root "$lab"
```

Für den angemeldeten Test ist eine **bewusste Freigabe des normalen Netzwerkverkehrs der Desktop-App** erforderlich. Nur dafür kann der letzte Befehl um `--online` ergänzt werden. Dann gelten die Netzwerkanfragen und die reguläre Anmeldung der App. Den produktiven Profilordner, Zugangsdaten, Cookies oder Datenbanken niemals in das Labor kopieren. Browser- und Schlüsselbundübergaben sind im isolierten Profil unbestätigt. Bei einer Integritätsmeldung sofort beenden. Die ausführbare Datei der Kopie nicht direkt starten, da dabei die Profiltrennung des Starters fehlen würde.

Für den manuellen Test gibt `--ui-status` nur vorgegebene Start- und Anzeigemeldungen aus. Der Starter filtert die Ausgabe im Speicher und legt dafür keine Protokolldatei an. Mit Freigabe für den angemeldeten Test lautet der Befehl

```fish
python3 -I -B "$adapter/smoke.py" --wayland --online --read-limits --ui-status --root "$lab"
```

Mit `--read-limits` ruft der Starter vor dem Öffnen einmal die Codex-Kontingente des angemeldeten Testprofils ab. Der Abruf benötigt Netzwerkzugriff und löst keine Modellanfrage aus. Ohne diese Option wartet die Leiste auf Daten aus dem Fenster oder einer Messdatei. Das Wochenlimit kann dann erst nach einer Antwort sichtbar werden. Wenn das Konto nur ein Wochenfenster meldet, entfällt die 5-Stunden-Anzeige.

Für den Startwert entsteht eine zusätzliche private, kurzlebige Kopie im Testverzeichnis. Sie benötigt rund 2 GiB Platz und wird beim regulären Beenden des Starters aufgeräumt. Die Kontingentdaten sind auf numerische Anteils- und Zeitangaben begrenzt. Ein fehlgeschlagener Abruf blockiert die Vorschau nicht. Bei normalen Online-Starts ohne `--read-limits` entfällt dieser zusätzliche Prozess.

In Codex unter „New chat“ erscheint die Leiste über „This computer“ und „Choose project“. Die Meldung `home in viewport` bestätigt die Lage des Elements im Fenster. `weekly gauge ready` bedeutet, dass der Adapter einen gültigen Wochenstand an die Anzeige übergeben hat. Ohne aktiven Thread bleiben dessen individuelle Messwerte unbekannt.

## Optionale Startbewertung für einen freigegebenen Einzelchat

Nur im separaten, privaten Labor und nur nach Freigabe für diesen Verlauf verwenden. Voraussetzung ist der [einmalige Export](#messdaten-und-übergaben) mit `--quality`. Im eingerichteten Einzelfall wurde die Bindung bereits vorgenommen. Der erste Befehl ist nur zur Ersteinrichtung gedacht, der zweite startet die Vorschau mit beiden optionalen Abrufen.

```fish
python3 -I -B "$adapter/smoke.py" --bind-quality --root "$lab"
env HOME="$lab/profile" CODEX_HOME="$lab/profile/.codex" python3 -I -B "$adapter/smoke.py" --wayland --online --read-limits --read-quality --ui-status --root "$lab"
```

`--bind-quality` prüft den bisherigen Export und die eindeutige Zuordnung. Es legt einmalig einen privaten Prüfwert in `$lab/.quality-anchor` an und überschreibt keine bestehende Bindung. `--read-quality` berechnet die Bewertung beim Start neu. Sie benötigt für sich genommen keine Netzwerkfreigabe. Ohne diesen Schalter findet keine Startauswertung statt. Falls der Stand zunächst fehlt, ist beim ohnehin angeforderten Kontingentabruf eine erneute lokale Prüfung möglich. Bei einer geänderten Exportdatei, einem weiteren Testthread oder unklarer Zuordnung entfällt sie. Die Datei enthält keine Berechtigung für weitere Sitzungen.

Die Anzeige „≈“ kennzeichnet eine Schätzung. Abweichende Live-Zähler, eine Kompaktierung oder ein Kontowechsel verwerfen die Startbewertung. Sie ist kein fortlaufender Zugriff auf den Chat. Für eine laufende lokale Messung bleibt die manuelle Auswahl möglich.

## Laufende Bewertung des gebundenen Testchats

**Automatisch verbinden**. Nur nach Freigabe für die laufende Auswertung genau dieses Chats. Bei geschlossener Vorschau und gestopptem separatem Messprozess aus der Projektwurzel starten. Die vorhandene Einzelbindung muss bereits geprüft sein.

```fish
set adapter desktop/token-optimizer-chatgpt-desktop
set lab /tmp/to-ui-verify/token-optimizer-lab
env HOME="$lab/profile" CODEX_HOME="$lab/profile/.codex" python3 -I -B "$adapter/smoke.py" --wayland --online --read-limits --read-quality --watch-quality --ui-status --root "$lab"
```

Der Schalter `--watch-quality` ergänzt die Startmessung. Es ist keine Dateiauswahl erforderlich. **Details** zeigt „Qualität automatisch verbunden“. Der Launcher meldet `live quality visible` für den sichtbaren Messwert und `live quality refreshed` nach einer weiteren Bestätigung. Neue Tokenwerte können die bisherige Note vorübergehend entwerten, bis die neue Bewertung passt. Die Leiste gleicht die exakten Zähler ab. Ein gerundeter Prozentwert allein reicht nicht aus. „Andere Messdatei wählen“ ist eine optionale Übersteuerung.

Beenden der Testkopie beendet auch die laufende Auswertung. Für die reine Startmessung beim nächsten Start `--watch-quality` weglassen. Bei unklarer Bindung startet der kombinierte Modus nicht. Bei einer zweiten Sitzung während des Betriebs stoppt die Messung. Ohne frische Bestätigung verfällt die laufende Note nach 30 Sekunden.

### Getrennte Freigabe für mehrere Testchats

`--watch-selected` liest **nur für diesen Start** eine private JSON-Liste mit einer bis vier ausdrücklich freigegebenen lokalen Thread-UUIDs über die Standardeingabe. Beispiel für das Format mit zwei fiktiven IDs ist `["00000000-0000-7000-8000-000000000001","00000000-0000-7000-8000-000000000002"]`. Die Datei gehört außerhalb von Git in ein privates Verzeichnis. Sie enthält ausschließlich die ausgewählten IDs, keine Nachrichten. Die Auswertung selbst verarbeitet die zugehörigen lokalen Verläufe. Keine automatische Auswahl anderer Chats. Die bisherige Einzelbindung erteilt dafür keine Freigabe.

```fish
set adapter desktop/token-optimizer-chatgpt-desktop
set lab /tmp/to-ui-verify/token-optimizer-lab
env HOME="$lab/profile" CODEX_HOME="$lab/profile/.codex" python3 -I -B "$adapter/smoke.py" --wayland --watch-selected --ui-status --root "$lab" < "$lab/auswahl.json"
```

Der Befehl läuft offline. Für das angemeldete Testfenster sind `--online` und für dessen Kontingente zusätzlich `--read-limits` optional. `--read-quality` und `--watch-quality` bleiben der bisherigen Einzelbindung vorbehalten. Die Auswahl wird beim Schließen verworfen. Die selbst angelegte Eingabedatei bleibt erhalten. Bei einem neuen Start ohne `--watch-selected` findet keine Auswertung dieser Liste statt.

Der Desktop öffnet zuerst seinen eigenen Zustandsindex. Danach beginnt die Prüfung. Bis zur ersten bestätigten Messung zeigt die Leiste „?“. Der jeweilige Verlauf muss vollständig, eindeutig im Testprofil indiziert und auswertbar sein. Bei einer widersprüchlichen Zuordnung endet die Messung dieses Chats. Eine neue Auswahl erfordert einen Neustart der Testkopie. Keine Hooks werden aktiviert.

### Alternative mit manueller Dateiauswahl

Nur nach zusätzlicher Freigabe zur laufenden Auswertung im Ein-Thread-Testprofil verwenden. Die Bindung vom Start bleibt erhalten. Während die Vorschau läuft, in einem zweiten Terminal aus dem Projektordner starten.

```fish
set adapter desktop/token-optimizer-chatgpt-desktop
set lab /tmp/to-ui-verify/token-optimizer-lab
env HOME="$lab/profile" CODEX_HOME="$lab/profile/.codex" python3 -I -B "$adapter/watch_quality.py" --root "$lab"
```

1. Im gebundenen Testchat **Details → Messdatei verbinden** öffnen. Unter `$lab/profile/token-optimizer-ui/` die einzige JSON-Datei auswählen. `Tokenstand.json` im übergeordneten Ordner ist der Anker der Startmessung und bleibt unverändert.
2. „Lokale Messdatei“ zeigt die Verbindung an. Bei einmaligem Import ohne dauerhaften Dateizugriff läuft der Wert nach höchstens 30 Sekunden ab. Nach einem Threadwechsel die Verbindung bei Bedarf erneut herstellen.
3. **Messdatei trennen** beendet das Lesen im Fenster. Den lokalen Messprozess im zweiten Terminal mit Strg+C beenden, auch vor einem Update. Er läuft unabhängig vom Fenster und entfernt beim normalen Beenden die eigene Messdatei. Ein zweiter Verlauf oder eine geänderte Bindung stoppt die Messung. Kein Autostart.

## Oberfläche und Messadapter aktualisieren

**Bei einer neuen Engine-Version** die gestoppte Testkopie neu aufbauen. Das lokale Plugin übernimmt die Version aus `.codex-plugin/plugin.json`. Diagnose, Start, Bericht und Teilupdates prüfen diese Version. Bei registriertem Dashboard vor dem Neuaufbau `dashboard-off` und anschließend `dashboard-on` verwenden. Der Ablauf für den Wechsel auf 5.13.88 erhält das separate Profil.

```fish
python3 -I -B "$adapter/install.py" dashboard-off --root "$lab"
python3 -I -B "$adapter/install.py" repair --root "$lab"
python3 -I -B "$adapter/install.py" diagnose --root "$lab"
python3 -I -B "$adapter/install.py" dashboard-on --root "$lab"
```

Bei geschlossener Vorschau und unverändertem Hostpaket und identischer Engine kann das installierte Testabbild seine Dashboard-Registrierung behalten. Der folgende Befehl prüft die vorhandene Vorschau samt Originalbackup und erneuert bei Bedarf nur das Rendererarchiv und dessen Eintrag in der Prüfsummenliste.

```fish
python3 -I -B "$adapter/install.py" update-renderer --root "$lab"
```

Die Aktion erhält Testprofil, Berichte, Hooks und Backend. Sie bricht bei laufender Vorschau, abweichender Version oder beschädigtem Abbild ab. Ein zweiter Lauf mit demselben Build ändert keine Datei.

Für geänderte Adaptermodule einschließlich der Wiederherstellung und der Projektwerkzeuge genügt bei identischer Engine `update-adapter`. Die Aktion erneuert auch das Rendererarchiv bei Bedarf und erhält die Dashboard-Registrierung.

```fish
python3 -I -B "$adapter/install.py" update-adapter --root "$lab"
```

## Dashboard

In einem lokalen Codex-Thread öffnet **Dashboard → Dieser Chat** die laufende Auswertung direkt. Sie benötigt keine Datei. Neben Hostwerten können die freigegebene lokale Bewertung oder eine manuell verbundene Messdatei die Anzeige ergänzen. Der Quellhinweis unterscheidet den Live-Stand, gespeicherte Zähler, die automatische Verbindung und eine Messdatei.

**Details → Kompakt** reduziert die Höhe. Cache und gemeldete Kontingente bleiben beschriftet und brechen bei Bedarf um. Ein 5-Stunden-Fenster erscheint nur bei einem entsprechenden Messwert. Ohne Kompaktmodus erscheint oberhalb der Messwerte eine zusätzliche Zeile mit der Tokensumme oder dem aktuellen Status. Warnungen und vorhandene Einsparungen erscheinen auch im Kompaktmodus.

Ein Klick auf eine Kennzahl öffnet ihre Erklärung. Erneut klicken oder bei Fokus in der Leiste Escape drücken, um sie zu schließen. **Qualität → Zur Qualitätsbewertung** öffnet die Dateiverbindung im Chat-Dashboard. **Kontext → /compact kopieren** schreibt bei verfügbarem Zwischenablagezugriff nur den [offiziellen Befehl](https://learn.chatgpt.com/docs/reference/slash-commands) in die Zwischenablage. Die Eingabe bleibt unangetastet. Vor dem manuellen Ausführen wichtige Details sichern. Eine Kompaktierung kann Tokens verbrauchen.

Nach einer Kompaktierung im selben Fenster zeigt **Kontext** die Belegung vor und nach dem Ereignis als Balken. Beide Werte müssen vom Host stammen und sich auf dieselbe Fenstergröße beziehen. Die erste neue Messung kann schon einen weiteren Prompt enthalten. Bei fehlenden Werten entfällt der Vergleich. Die Karte nennt auch den letzten Checkpoint, wenn die laufende Bewertung oder eine passende Messdatei dessen Zeitpunkt liefert.

Für die **gesamte Profilauswertung** bei geschlossener Testkopie die folgenden Befehle ausführen. Der Bericht kann Sitzungsdaten und Projektnamen aus dem Testprofil enthalten. Ein bereits registriertes Dashboard braucht keine erneute Registrierung.

```fish
python3 -I -B "$adapter/install.py" report --root "$lab"
python3 -I -B "$adapter/install.py" dashboard-on --root "$lab"
```

* **Leiste**. Unter **Dashboard → Profilbericht** die erzeugte Datei `$lab/profile/dashboard.json` auswählen. Ohne lokalen Thread öffnet sich die Profilauswahl direkt. Der Originalbericht unter `profile/.codex/_backups/token-optimizer/dashboard.html` dient als Datenquelle.
* **Menü**. Die gebündelte CLI registriert den lokalen Marktplatz und das Plugin im separaten Profil. Falls im Konto unterstützt, kann **Token Optimizer** in der Seitenleiste oder im Gespräch geöffnet werden. Erst **Lokalen Bericht anzeigen** fordert den Inhalt an. Die App entscheidet über die regulären Berechtigungen.
* **Aktualisierung**. „Einmal öffnen“ liest einen Stand. Bei unterstütztem Dateizugriff beobachtet „Datei verbinden“ Änderungen der ausgewählten `dashboard.json` im geöffneten Bericht. Trennen, Schließen und Threadwechsel beenden den Zugriff. Der Bericht muss separat erzeugt werden. Der Installer-Befehl `report` benötigt eine geschlossene Vorschau und einen beendeten Messprozess. Die [Dashboard-Dokumentation](desktop/token-optimizer-chatgpt-desktop/DASHBOARD.md) erklärt die Unterschiede.

## Messdaten und Übergaben

Unter **Details → Tokenstände merken** lässt sich die lokale Speicherung für bis zu 32 Threads einschalten. Die Einstellung ist anfangs aus. Gespeichert werden UUID, Zeitpunkt und numerische Live-Zähler. Stände ab 24 Stunden werden beim nächsten Zugriff verworfen. Abschalten löscht die gespeicherten Stände. Bei einem gemeldeten Kontowechsel leert der Adapter den Verlauf.

Die zusätzliche Messdatei ist optional. Nur die bestätigte UUID eines lokalen Testthreads einsetzen. Die Messung liest keine fremde Sitzung als Ersatz und sendet nichts an ein Modell. Für eine einmalige Auswertung einschließlich der lokalen Qualitätsheuristik im separaten Profil gilt

```fish
set thread THREAD-UUID
env HOME="$lab/profile" CODEX_HOME="$lab/profile/.codex" python3 -I -B "$adapter/publish.py" --once --quality "$thread"
```

Unter **Dashboard → Dieser Chat → Qualitätsbewertung → Messdatei verbinden** oder **Details → Messdatei verbinden** die Datei `$lab/profile/Tokenstand.json` wählen. Der Export bleibt privat im Testprofil erhalten. Eine vorhandene Datei wird nicht überschrieben. Vor dem nächsten einmaligen Export die eigene Datei umbenennen oder entfernen. Die ID in der Datei muss zum geöffneten Thread passen. „≈“ markiert eine Bewertung mit unkalibrierter Vergleichskurve.

Für laufende Aktualisierungen im eigenen Unterverzeichnis entfällt `--once`. Den Schalter `--quality` nur für die zusätzliche Auswertung des ausgewählten Verlaufs angeben.

```fish
set thread THREAD-UUID
env HOME="$lab/profile" CODEX_HOME="$lab/profile/.codex" python3 -I -B "$adapter/publish.py" "$thread"
```

In **Details → Messdatei verbinden** die Datei `$lab/profile/.codex/token-optimizer-ui/$thread.json` wählen. Das versteckte Verzeichnis lässt sich im Dateidialog häufig mit Strg+H einblenden. Strg+C beendet die Veröffentlichung. [METRICS.md](desktop/token-optimizer-chatgpt-desktop/METRICS.md) beschreibt den Einzelstand und die automatische Aktualisierung bei unterstützten Datei-Handles.

```fish
python3 -I -B "$adapter/handoff.py" --home "$lab/profile/.codex" "$thread"
```

Unter **Details → Neustart mit Übergabe** innerhalb von zehn Minuten `$lab/profile/handoff-$thread.json` wählen. Den Inhalt und das Zielprojekt selbst prüfen. Das Kopieren ist optional und schreibt in die Systemzwischenablage. [HANDOFF.md](desktop/token-optimizer-chatgpt-desktop/HANDOFF.md) erklärt die Grenzen. Erst das Absenden einer Eingabe mit dem Text verbraucht dafür zusätzliche Modell-Tokens.

Für den Wiederanlauf aus einem gesicherten Stand können die Optionen `--from-checkpoint` und `--budget 900` **vor** der Thread-ID an `handoff.py` übergeben werden. Ein fehlender oder veralteter Checkpoint führt zum Abbruch. Die Vorschau zeigt Quelle, Zeitpunkt und Länge des Auszugs. Bei widersprüchlicher Live-Tokensumme verwirft sie ihn.

**Hinweise in der Leiste** erscheinen nach drei aufeinanderfolgenden Fehlversuchen derselben Werkzeugart oder bei hohem Kontextdruck. „Vorschlag kopieren“ legt ausschließlich einen Vorschlag in die Zwischenablage. Unter „Cache“ stehen bei verfügbarer Messung die Quoten des letzten und vorletzten Aufrufs neben der Gesamtquote.

**Optionale Projektwerkzeuge** haben eine eigene [Einrichtung und Rücknahme](desktop/token-optimizer-chatgpt-desktop/WORKSPACE_TOOLS.md). `workspace-config` gibt nur den zu prüfenden TOML-Abschnitt für das gewählte Testprojekt und die ausgewählten Chats aus. Dieser Zugriff ist unabhängig von der Qualitätsmessung. Es werden keine Benutzerdateien in das Projekt kopiert.

**Hooks bleiben aus**, bis die reguläre Prüfung und Einrichtung im Testprofil erfolgt. In `$lab/image/hooks.review.json` liegt die Vorschau für PreCompact und PostCompact. [COMPACTION.md](desktop/token-optimizer-chatgpt-desktop/COMPACTION.md) beschreibt die optionalen Zwischenstände mit `--with-progressive`, die Einschränkung auf einzeln gewählte Chats mit `--only-selected` und die getrennte, potenziell Token verbrauchende Option zur Wiederherstellung. Das Aktualisieren des Adapters aktiviert keine dieser Funktionen. Eine Kompaktierung wird ausschließlich im Host angestoßen.

## Reparatur, Rollback und Deinstallation

Die Vorschau schließen. Falls eigene Hooks manuell aktiviert wurden, die Einträge im Testprofil vor dem Entfernen deaktivieren. Für Reparatur, Rollback und Deinstallation bei aktiver Registrierung zuerst `dashboard-off` ausführen. Die nächsten Befehle sind Einzelaktionen.

```fish
python3 -I -B "$adapter/install.py" dashboard-off --root "$lab"
python3 -I -B "$adapter/install.py" repair --root "$lab"
python3 -I -B "$adapter/install.py" rollback --root "$lab"
python3 -I -B "$adapter/install.py" uninstall --root "$lab"
```

| Aktion | Wirkung |
|---|---|
| `diagnose` | Prüft unterstützte Version, Paketdateien und lokale Buildfähigkeit. Mit `--root` zusätzlich die vollständige Prüfsummenliste des Testabbilds. |
| `repair` | Baut die Kopie auf Basis des geprüften Systempakets neu auf. Auch nach Backend-Änderungen verwenden. Das Dashboard anschließend bei Bedarf erneut registrieren. |
| `rollback` | Stellt die originale Rendererdatei aus dem lokal geprüften Backup in der Kopie wieder her. Der Vorschau-Starter akzeptiert nur den Modus `preview`. Die originale Anwendung ist jederzeit regulär über `chatgpt` startbar. |
| `uninstall` | Entfernt das geprüfte Abbild samt Backup. Testprofil und private Exporte bleiben erhalten. Unbekannte Dateien im Abbild lösen einen Abbruch aus. |

Bei einem neuen Host-Build bleiben Start und Installation gesperrt. Ein intaktes altes Testabbild kann weiterhin abgemeldet, zurückgesetzt und entfernt werden. Bei beschädigtem Abbild oder veränderten fremden Dateien zuerst die Diagnose prüfen. Es gibt keinen automatischen Eingriff in Pakete, Autostarts, globale Hooks oder Benutzerprofile.

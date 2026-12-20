# Lokaler Test der Codex-Hooks

[test_host_cycle.py](test_host_cycle.py) startet den mit dem geprüften CachyOS-Paket gelieferten Codex-App-Server. Jede Variante erhält einen eigenen Bubblewrap-Namensraum mit leerem Profil im Arbeitsspeicher. Nur dessen Loopback ist aktiv. Ein lokaler [Responses-Testprovider](https://learn.chatgpt.com/docs/config-file/config-reference) liefert drei vorgegebene Ereignisfolgen über HTTP. Es gibt keine Modellberechnung, Anmeldung oder Verbindung zum Benutzerprofil.

## Ausführung

Aus dem Fork mit temporärem `HOME` und `CODEX_HOME` starten. Linux muss für Bubblewrap die Einrichtung eines privaten Netzwerk-Namensraums erlauben.

```bash
GPT_UI_TEST_HOST_CYCLE=1 python3 -I -B desktop/token-optimizer-chatgpt-desktop/test_host_cycle.py -v
```

Der Test prüft zuerst das Paket samt Prüfsummen. Eine fehlende Isolation, ein geändertes Paket oder eine unerwartete Hook-Definition lässt den Lauf scheitern. Ohne die Umgebungsvariable überspringt das Testprogramm alle drei Fälle.

Die [Prüfung der Hook-Definitionen](https://learn.chatgpt.com/docs/hooks#review-and-trust-hooks) bleibt aktiv. Wie im [Testaufbau von Codex](https://github.com/openai/codex/blob/main/codex-rs/core/tests/common/hooks.rs#L40-L59) liest der Test die erkannten Definitionen und prüft jede gegen den erwarteten Befehl, den Pfad im Testabbild, die Quelle, den Ereignistyp, den Filter und die Laufzeitgrenze. Nur im flüchtigen Profil erhält jede geprüfte Definition ihren individuellen Vertrauenseintrag. Der zweite Prozess muss dieselben Zuordnungen und Prüfwerte bestätigen. Der Test erteilt keine Freigaben in einer vorhandenen Konfiguration.

## Ergebnisse auf 26.1215.40051-1

Nach dem ersten `Stop` war der progressive Checkpoint vorhanden und mit `handoff.py --from-checkpoint` als lokale Übergabe nutzbar. Die 40.000 synthetischen Token erreichten im tatsächlich gemeldeten Kontextfenster die 65-Prozent-Stufe. Der [App-Server](https://learn.chatgpt.com/docs/app-server) meldete bei beiden Arten der Kompaktierung `PreCompact`, Beginn und Abschluss des Kompaktierungselements und `PostCompact`. Im manuellen Fall folgte `SessionStart` zu Beginn des nächsten Turns. Im automatischen Fall lief es im selben Turn nach der Kompaktierung. Beide Varianten schlossen mit `Stop` ab.

| Testfall | Auslöser | Im letzten Aufruf des lokalen Providers erhalten |
|---|---|---|
| Kontrolle ohne Wiederherstellung | `thread/compact/start` | 1 von 3, nur die Aufgabe |
| Manuell mit Wiederherstellung | `thread/compact/start` | 3 von 3 |
| Automatisch mit Wiederherstellung | Kontextgrenze 32.000 | 3 von 3 |

Die Testantwort zur Kompaktierung lässt absichtlich die Entscheidung für grüne Räder und die Prüfung der Pedale weg. Der Test sucht nach der Aufgabe und beiden Details im tatsächlichen Folgeaufruf. Bei aktivierter Wiederherstellung müssen die drei Angaben auch unmittelbar in der Rückgabe des einmalig zugestellten Hooks stehen. Damit wird die Übergabe geprüft. Die Zahlen sind keine Aussage zur Antwortqualität eines Modells oder zu realen Einsparungen.

Dieser Nachweis betrifft die gebündelte Laufzeit und einen lokalen Testprovider. Das angemeldete Desktop-Fenster, eine entfernte serverseitige Kompaktierung und echte Nutzerdaten waren nicht Teil des Tests.

## Abgleich mit der grafischen Anzeige

Der Test übergibt die tatsächliche Abfolge der synthetischen Hostmeldungen an [Sessions](events.mjs), dieselbe Auswertung wie in der Leiste. Vor der Kompaktierung sind 40.000 Token belegt. Zwischen Beginn und Abschluss liefert der Host weitere Werte einschließlich einer Ersatzgröße ohne gemessene Ein- oder Ausgabe. Der Vergleich muss beim ersten regulären Folgeaufruf 40.000 und 12.000 zeigen. Eine Ersparnis wird daraus nicht berechnet.

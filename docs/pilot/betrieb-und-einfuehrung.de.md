# Betriebs- und Einführungsplan für den Kundenpilot

**Stand.** Der synthetische Referenzablauf wurde als Offline-Installation auf Linux amd64 geprüft. Für den beaufsichtigten Kundenpilot prüft die IT Installation und Wiederanlaufzeiten zusätzlich auf dem vorgesehenen Host. [Betriebsprobe](offline-rehearsal.md)

## Einführung in der Buchhaltung

| Schritt | Entscheidung und Nachweis |
| --- | --- |
| Vorbereitung | Geschäftsführung benennt Fachverantwortung, IT, Zuständige für Lieferantenstammdaten und Quarantäne sowie die Steuerberatung. Umfang, Beispieldaten, Freigaberegeln und Rückfallverfahren werden schriftlich vereinbart. |
| Vorschlagsbetrieb | Vorgeschlagen sind zehn Arbeitstage. Die Buchhaltung prüft jeden Vorschlag und arbeitet im bestehenden Verfahren weiter. Ein schriftlich genehmigter Testexport wird mit der Kanzlei abgeglichen. |
| Auswertung | Vergleichen Sie aktive Prüfzeit, Durchlaufzeit, Korrekturen, Sperrgründe und Fehlfreigaben mit der vereinbarten Ausgangslage. Stimmen Sie Änderungen an der Weiterleitung zur Prüfung anhand der Ergebnisse ab. |
| Fortsetzung | Die fachliche Freigabe bleibt für jeden Buchungsvorschlag erforderlich. Geschäftsführung und IT dokumentieren Fortsetzung, Stopp oder Rückfall und den jeweiligen Verantwortlichen. |

Der Prüfplatz verwendet deutsche Bezeichnungen, sichtbare Tastaturbedienung und verständliche Sperrgründe mit Bezug zur Belegstelle. Bei Bankdatenabweichung bleibt der Vorgang gesperrt, bis der dokumentierte Stammdatenprozess abgeschlossen ist.

Für die Kundenfreigabe hält der Sponsor die Standortentscheidungen und Messgrößen im internen Pilotprotokoll fest. Die Kanzlei dokumentiert den separaten Testimport und den Nachweis zum Originalbeleg. [Startfreigabe](kundenpilot.de.md#freigabe-vor-dem-start) · [Ausfüllvorlage](kundenpilot-protokoll.de.md) · [DATEV-Abnahme](datev-qualification.de.md)

## Störung und Wiederanlauf

| Ereignis | Maßnahme | Erfolgskriterium |
| --- | --- | --- |
| Beleg in Quarantäne | Die Buchhaltung meldet die Beleg-ID und den Sperrgrund an die zuständige IT. Nur die berechtigte Person darf eine erneute Prüfung über den Eingang anstoßen. Beleg-ID, Anlass, Zeitpunkt und Ergebnis dokumentieren. | Vorschau, Texterkennung, Modellverarbeitung und Export sind für diesen Beleg gesperrt. Eine erneute Verarbeitung setzt eine erfolgreiche aktuelle Sicherheitsprüfung voraus. |
| Dateiprüfung ausgefallen oder Signaturen veraltet | Betroffene Eingänge zurückstellen. IT prüft den Dienstzustand, die Signaturversion und den freigegebenen Offline-Aktualisierungsstand. Anschließend die Warteschlange kontrolliert erneut prüfen. | Zurückgestellte Belege bleiben mit Grund sichtbar. Nach Wiederanlauf wird jeder Eingang erneut geprüft und behält seine Belegreferenz. |
| Modell nicht erreichbar | PDFs und Scans für Wiederholung oder manuelle Prüfung vormerken. Den deterministischen Eingang weiterbetreiben, sofern seine Dienste verfügbar sind. | Wartende Belege bleiben sichtbar. Wiederholung erzeugt keine zweite Verarbeitung oder Buchungszeile. |
| Datenträger voll | Neue Eingänge mit sichtbarer Rückmeldung anhalten und den verfügbaren Speicher prüfen. Nach Freigabe des Speichers Eingangsquittungen, Originale und offene Vorgänge abgleichen. | Bereits bestätigte Eingänge und ausstehende Entscheidungen sind vollständig wiederherstellbar. |
| Monatsabschluss | Mit 500 synthetischen Belegen als Testlast auf dem vorgesehenen Host proben. Warteschlangenalter, Fehler, Durchsatz und Zeit bis zum Abbau messen. | Grenze für Warteschlangenalter und Eskalation vor dem Kundenpilot vereinbaren. |
| Offline-Aktualisierung | Prüfsummen und Versionen prüfen. Sicherung erstellen, Migration mit synthetischen Daten proben und Wiederanlauf testen. Beim Rückfall den dokumentierten kompatiblen Stand und den passenden Sicherungspunkt verwenden. | Originalprüfsummen, offene Freigaben, Ereignisse und Exportreferenzen sind nachvollziehbar. |

Die IT ergänzt je Szenario Verantwortliche, standortspezifische Befehle, erreichbare Sicherungspunkte und Beobachtungsdaten. Der Referenzlauf prüft Quarantäne, zurückgestellte Belege und den Wiederanlauf mit synthetischen Testdaten. [Sicherheitsentscheidung ADR 0006](../decisions/0006-untrusted-invoice-processing.md) · [Paket und Runbook #20](https://github.com/artemsemdev/erechnung-ai/issues/20) · [Betriebsprobe #27](https://github.com/artemsemdev/erechnung-ai/issues/27) · [Kundenpilot #33](https://github.com/artemsemdev/erechnung-ai/issues/33)

## Offline-Installation auf Linux

Für das Referenzprofil benötigen Sie einen Linux-Host mit Docker Engine und Compose v2, Python 3.11 oder neuer für die Paketprüfung sowie ausreichend Speicher für zwei Image-Stände und die Sicherungen. Die IT führt den Import auf einem freigegebenen Rechner aus. Archiv und äußere SHA-256-Datei stammen aus demselben geprüften GitHub-Release. Prüfen Sie die Archiv-Prüfsumme vor dem Entpacken. Das Manifest enthält Plattform, Quell-Commit, Image-IDs, Validatoren, Signaturstand und Modellreferenz. [Docker-Netzwerkmodi](https://docs.docker.com/compose/how-tos/networking/) · [CycloneDX mit Trivy](https://trivy.dev/docs/latest/guide/supply-chain/sbom/)

```sh
python3 offline_bundle.py verify .
docker image load --input images.tar.gz
export BUNDLE_VERSION=v0.1.0
export PILOT_STATE="$PWD/state"
export HOST_UID="$(id -u)" HOST_GID="$(id -g)"
export DOCKER_GID="$(stat -c %g /var/run/docker.sock)"
mkdir -m 700 "$PILOT_STATE"
docker compose config --quiet
```

Vergleichen Sie die geladenen Image-IDs mit `manifest.json`. Für den synthetischen Teststand erzeugt der folgende Befehl eine lokale Testkonfiguration samt zufälligen Anmeldedaten. Die Buchhaltung startet die Prüfung im Browser unter `http://127.0.0.1:8765`. Der Socket und seine Elterndatei liegen im privaten Zustandsordner. Die Anwendung und PostgreSQL laufen in separaten Netzwerknamensräumen mit `network_mode: none`. Der Host-Proxy nimmt nur Loopback-Verbindungen an und leitet sie an den lokalen Unix-Socket weiter.

```sh
docker compose run --no-deps --rm --entrypoint /app/.venv/bin/python \
  operator /opt/operations/offline_operations.py prepare
docker compose up -d --wait database review
curl --silent --output /dev/null --write-out '%{http_code}\n'   --unix-socket "$PILOT_STATE/review.sock" http://localhost/
python3 serve_review_socket.py "$PILOT_STATE/review.sock"
```

Eine Antwort `401` auf den unangemeldeten GET-Starttest bestätigt den Authentifizierungsweg. Das Skript `prepare` ist für den synthetischen Teststand. Für einen freigegebenen Standort richtet die IT `config/accounts.json` mit `create-review-accounts` ein und legt separat die freigegebenen Dateien `booking.json`, `datev.json` und `supplier-master.json` ab. Zugriff auf den PostgreSQL-Socket hat die freigegebene Compose-Gruppe. Der separate Prüfbefehl `screening` erhält den privilegierten Docker-Socket. Die Buchhaltungsoberfläche hat keinen Zugriff darauf. Rollen für Prüfplatz, Stammdaten und Host-Betrieb getrennt vergeben.

Die Paketversion enthält einen synthetischen Scanner-Prüfstand. Für Standortdaten beschafft und verifiziert die IT einen freigegebenen ClamAV-Datenstand auf einem verbundenen Freigaberechner. Dokumentieren Sie Quelle, Freigabe, Zeitpunkt, Dateinamen und SHA-256. Prüfen Sie das freigegebene Signaturpaket gegen das separat bezogene Prüfsummenmanifest und liefern Sie `snapshot.json` mit `synthetic: false`, `revision`, `updated_at` und den Datei-Hashes. Das freigegebene Scanner-Archiv gelangt über geprüftes Medium zum Offline-Host. Legen Sie daraus ein lokales Worker-Overlay an.

```sh
docker build --pull=false --network none \
  --build-context scanner=/pfad/zum/freigegebenen/signaturstand \
  --build-arg WORKER_BASE="erechnung-worker:$BUNDLE_VERSION" \
  --tag erechnung-worker:site-approved --file scanner.Dockerfile .
docker image inspect --format '{{.Id}}' erechnung-worker:site-approved
```

Die IT setzt bei `erechnung-ai process` die geprüfte lokale Image-ID ein. Bewahren Sie den vorherigen freigegebenen Stand für den Rückfall auf. Bei `SCANNER_STALE` oder `SCANNER_UNAVAILABLE` bleiben Belege zurückgestellt. Der Sicherheitsoperator veranlasst nach Aktualisierung einen erneuten Prüflauf. Dokumentieren Sie die pro Standort abgestimmte Signaturfrist und Löschfrist für zurückgestellte Belege. Der Standard arbeitet ohne Modell. Freigegebene optionale Gewichte und der Offline-Runtime-Container werden separat vorab per geprüftem Medium geladen und nur über den privaten Socket angeschlossen. [Runtime-Profil](../decisions/0007-local-vision-profile.md)

## Sicherung, Wiederherstellung und Rückfall

1. Die IT hält Eingang und Worker an und stoppt `review`. Die Buchhaltung bestätigt das letzte abgeglichene Exportprotokoll. Prüfen Sie freien Speicher und wählen Sie ein neues, privates Sicherungsverzeichnis.
2. Sichern Sie `state/pilot`, `state/outbound`, `state/config` und vorhandene fachliche Exportdateien. Erstellen Sie bei laufender Datenbank `docker compose exec -T database pg_dump -U erechnung -Fc erechnung > review.dump`. Sichern Sie Ordner und Dump gemeinsam. PostgreSQL enthält den Review-Verlauf, Exportreservierungen und die Checkpoint-Tabellen. SQLite enthält Originalbytes, Prüfzustände und ausgestellte PDFs. Authentifizierungsdateien gehören in die verschlüsselte Sicherung.
3. Erfassen Sie Version, Image-IDs, Sicherungszeit und Prüfsummen. Testen Sie die Wiederherstellung in einem frischen Compose-Projekt mit separatem `PILOT_STATE`. Laden Sie die zugehörigen Images und die gesicherten Ordner. Stellen Sie den Dump mit `docker compose exec -T database pg_restore --exit-on-error -U erechnung -d erechnung < review.dump` in der leeren Datenbank wieder her.
4. Prüfen Sie Originalhashes, offene Prüfungen, Quarantäne, Verlauf und identische Exportwiederholung gegen das Sicherungsprotokoll. Für ein Upgrade sichern Sie zuerst den alten Stand, testen die additive Datenbankinitialisierung in der neuen Instanz und schalten erst nach Prüfung um. Beim Rückfall starten Sie wieder die passende unveränderte Alt-Instanz mit ihrem freigegebenen Sicherungspunkt. Gleichen Sie alle zwischenzeitlichen Buchungsübergaben vor dem Umschalten manuell ab.

Die IT kontrolliert Sperrgründe, ältesten Eingang und Laufzeiten, ohne Belegtexte oder Bankdaten in die Protokolle aufzunehmen. Die SQLite-Tabelle `pilot_security_events` liefert Zeitpunkt und Entscheidung pro Beleg-ID. Erfassen Sie die Differenz zwischen Eingang und Bearbeitung sowie Fehlerzahlen je `reason`. Messen Sie Validator- und Modelllaufzeiten lokal nach Prozess und Profil. Orientieren Sie sich an der Aufnahmekapazität von 512 MiB für Originale, der gleich großen Grenze für veröffentlichte Worker-Ergebnisse und der Ereignisgrenze. Konkrete Speichersicherheit richtet sich nach dem Hostbudget, der privaten Sicherung und den Aufbewahrungsregeln. Der Betreiber legt die Eskalation beim Erreichen der Grenzen fest.

# Betriebs- und Einführungsplan für den Kundenpilot

**Stand.** Plan für einen beaufsichtigten Pilotbetrieb. Installation, Befehle und Wiederanlaufzeiten werden mit den freigegebenen Artefakten auf dem vorgesehenen Host geprüft.

## Einführung in der Buchhaltung

| Schritt | Entscheidung und Nachweis |
| --- | --- |
| Vorbereitung | Geschäftsführung benennt Fachverantwortung, IT, zuständige Person für Lieferantenstammdaten und Steuerberatung. Umfang, Beispieldaten, Freigaberegeln und Rückfallverfahren werden schriftlich vereinbart. |
| Vorschlagsbetrieb | Vorgeschlagen sind zehn Arbeitstage. Die Buchhaltung prüft jeden Vorschlag und arbeitet im bestehenden Verfahren weiter. Ein schriftlich genehmigter Testexport wird mit der Kanzlei abgeglichen. |
| Auswertung | Vergleichen Sie aktive Prüfzeit, Durchlaufzeit, Korrekturen, Sperrgründe und Fehlfreigaben mit der vereinbarten Ausgangslage. Stimmen Sie Änderungen an der Weiterleitung zur Prüfung anhand der Ergebnisse ab. |
| Fortsetzung | Die fachliche Freigabe bleibt für jeden Buchungsvorschlag erforderlich. Geschäftsführung und IT dokumentieren Fortsetzung, Stopp oder Rückfall und den jeweiligen Verantwortlichen. |

Der Prüfplatz verwendet deutsche Bezeichnungen, sichtbare Tastaturbedienung und verständliche Sperrgründe mit Bezug zur Belegstelle. Bei Bankdatenabweichung bleibt der Vorgang gesperrt, bis der dokumentierte Stammdatenprozess abgeschlossen ist.

## Störung und Wiederanlauf

| Ereignis | Maßnahme | Erfolgskriterium |
| --- | --- | --- |
| Modell nicht erreichbar | PDFs und Scans für Wiederholung oder manuelle Prüfung vormerken. Den deterministischen Eingang weiterbetreiben, sofern seine Dienste verfügbar sind. | Wartende Belege bleiben sichtbar. Wiederholung erzeugt keine zweite Verarbeitung oder Buchungszeile. |
| Datenträger voll | Neue Eingänge mit sichtbarer Rückmeldung anhalten und den verfügbaren Speicher prüfen. Nach Freigabe des Speichers Eingangsquittungen, Originale und offene Vorgänge abgleichen. | Bereits bestätigte Eingänge und ausstehende Entscheidungen sind vollständig wiederherstellbar. |
| Monatsabschluss | Mit 500 synthetischen Belegen als Testlast auf dem vorgesehenen Host proben. Warteschlangenalter, Fehler, Durchsatz und Zeit bis zum Abbau messen. | Grenze für Warteschlangenalter und Eskalation vor dem Kundenpilot vereinbaren. |
| Offline-Aktualisierung | Prüfsummen und Versionen prüfen. Sicherung erstellen, Migration mit synthetischen Daten proben und Wiederanlauf testen. Beim Rückfall den dokumentierten kompatiblen Stand und den passenden Sicherungspunkt verwenden. | Originalprüfsummen, offene Freigaben, Ereignisse und Exportreferenzen sind nachvollziehbar. |

Die IT ergänzt je Szenario Verantwortliche, Installations- und Wiederanlaufbefehle, erreichbare Sicherungspunkte und Beobachtungsdaten. [Paket und Runbook #20](https://github.com/artemsemdev/erechnung-ai/issues/20) · [Betriebsprobe #27](https://github.com/artemsemdev/erechnung-ai/issues/27) · [Kundenpilot #33](https://github.com/artemsemdev/erechnung-ai/issues/33)

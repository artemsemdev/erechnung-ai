# Beaufsichtigten Kundenpilot vorbereiten und entscheiden

**Aktueller Entscheid.** Der Start bleibt offen. Eine teilnehmende Firma, die schriftliche Freigabe und ein berechtigter DATEV-Testoperator sind bislang unbestätigt. Die zwei Discovery-Interviews liefern Hinweise für die Planung. Die v0.1.0-Probe belegt die technische Wiederholbarkeit mit Referenzdaten. [Discovery](../discovery/field-findings.md) · [Technische Probe](offline-rehearsal.md) · [Pilot #33](https://github.com/artemsemdev/erechnung-ai/issues/33)

## Freigabe vor dem Start

Der Sponsor und die fachlich Verantwortlichen füllen das [interne Pilotprotokoll](kundenpilot-protokoll.de.md) vor der Auswahl der Belege aus. Die IT führt auf dem vorgesehenen Host zuerst die synthetische Probe durch. Im Vorschlagsbetrieb bleibt der bisherige Arbeitsablauf führend. Jede Buchungsempfehlung benötigt eine fachliche Freigabe. Der Pilot hat keinen automatischen Buchungs- oder Zahlungspfad.

| Freigabe | Verantwortlich | Interner Nachweis |
| --- | --- | --- |
| Teilnahme und Umfang | Geschäftsführung oder bevollmächtigter Sponsor | Schriftliche Zustimmung, Zeitraum, erlaubte Dokumente, Prozessgrenzen, Abbruchrecht und Regel zur Veröffentlichung. |
| Fachliche Kontrollen | AP-Leitung und Steuerberatung | Anwendungsfälle, SKR und Steuerschlüssel, endgültige Freigaberolle, unabhängige Bestätigung geänderter Stammdaten und Rückfall auf den bisherigen Prozess. |
| Empfang und Rückverfolgung | Berechtigter DATEV-Testoperator und Steuerberatung | Produkt und Version, abgeglichener Testsatz, Hinweise und aufgelöste Referenz zum Original. [DATEV-Abnahme](datev-qualification.de.md) |
| Betrieb und Daten | IT und die für Datenverarbeitung benannte Rolle | Standortversion mit Image-IDs, freigegebene Ablage, Rollen, Netzgrenzen, Aufbewahrung, Quarantäne und Signaturstand. |
| Wiederanlauf | IT und AP-Leitung | Getesteter Sicherungspunkt, Wiederherstellungsprobe, Verantwortliche für Umschalten und Abgleich seit dem Sicherungspunkt. [Betriebsanleitung](betrieb-und-einfuehrung.de.md#sicherung-wiederherstellung-und-rückfall) · [Betriebsprobe](offline-rehearsal.md) |
| Verfahrensdokumentation | Fachverantwortung, IT und Steuerberatung | Ausgefüllte, standortspezifische Fassung mit Rollen, Datenpfad, Freigaben, Archiv und Störfällen. [Ausfüllvorlage](verfahrensdokumentation.de.md) |

Zum Start sind alle Freigaben erforderlich. Die Entscheidung zum DATEV-Pfad bezieht sich auf den geprüften Testbestand. Für eine spätere produktive Übergabe sind die produktionsspezifische Freigabe und der Abgleich der verantwortlichen Kanzlei erforderlich.

## Zehn Arbeitstage im Vorschlagsbetrieb

1. **Einweisung.** Die Buchhaltung übt mit synthetischen Belegen und nutzt den deutschen Prüfplatz. IT zeigt, wie ein Sperrgrund eskaliert wird. Die für Stammdaten benannte Person bestätigt Bankänderungen über einen unabhängig verifizierten Kanal. IT demonstriert die Rückkehr in den bisherigen Prozess.
2. **Basislinie festlegen.** Erfassen Sie vorab entweder einen festen historischen Zeitraum mit derselben Messdefinition oder eine prospektive manuelle Stichprobe. Vereinbaren Sie Aufnahmeregeln, Mindestfallzahl, Zeitfenster, erwartete Mischung und Ausschlussgründe vor dem Start. Erfassen Sie Baseline und Pilot nach denselben Lanes für XML/Hybrid, digitale PDFs und Scans. Notieren Sie die Unterschiede in Volumen und Fallmix.
3. **Vorschläge prüfen.** Die Buchhaltung gleicht alle Vorschläge mit dem Original ab, dokumentiert Korrekturen und führt den bestehenden Prozess weiter. Freigegebene Testübergaben gleicht die Kanzlei separat ab. IT überprüft täglich Blockierungen, Scannerfrische, offenen Rückstand und Störungen. Routing und Freigabegrenzen bleiben für das Messfenster fixiert. Eine Sicherheitskorrektur startet ein separat ausgewiesenes Messfenster.
4. **Entscheiden.** Am Ende beurteilen Sponsor, AP-Leitung, IT und Steuerberatung gemeinsam Durchlauf und Qualität gegen die vereinbarten Grenzen. Sie beschließen Fortsetzung, Unterbrechung oder Rückfall und geben jeder offenen Maßnahme einen Eigentümer und ein Datum.

| Kennzahl | Protokollierung und Nenner |
| --- | --- |
| Aktive Bearbeitungszeit | Minuten für Sichtung, Korrektur und Freigabe am Beleg. Unterbrechungen bleiben als Wartezeit erfasst. Berichten Sie Median und 90. Perzentil je Lane mit Zahl der gültig gemessenen Belege. |
| Durchlaufzeit | Von der angenommenen Eingangsquittung bis zur fachlichen Entscheidung. Berichten Sie abgeschlossene Belege und offene Fälle separat. |
| Prüfung und Korrekturen | Belege in manueller Prüfung, Belege mit mindestens einer Korrektur, Fehler je kritischem Feld und Fallzahl. Kritische Felder sind Betrag, IBAN, Steuerkennzeichen und Belegzuordnung im vereinbarten Umfang. |
| Sicherheit und Übergabe | Fallzahlen für Quarantäne, offene Sperren, doppelte Eingänge, gestoppte Bankänderungen, erkannte Fehlfreigaben, Testexporte und abgeglichene empfangene Zeilen. |
| Akzeptanz und Aufwand | Rückmeldungen der Buchhaltung mit Beispielsituation und Folge. Halten Sie kritische Bedienprobleme, IT-Aufwand und Rückfallereignisse fest. |

## Stopp und Rückfall

Unterbrechen Sie die Pilotverarbeitung bei Datenabfluss, fehlender Belegzuordnung, unberechtigter Freigabe oder Übergabe, ungeklärter Bankänderung im Freigabepfad oder einem Rückstand jenseits der standortspezifischen Grenze. AP nutzt den bisherigen Prozess. IT hält Eingang und Exporte an, sichert den Prüfstand und informiert die benannten Verantwortlichen. Vor dem Wiederanlauf gleicht die Kanzlei zwischenzeitliche Übergaben ab. Der Sponsor dokumentiert die erneute Freigabe mit den Fachverantwortlichen. [Wiederanlauf](betrieb-und-einfuehrung.de.md#störung-und-wiederanlauf)

Das interne Protokoll enthält Betriebs- und Buchungsdetails. Für das öffentliche Repository prüft der Sponsor eine getrennte Ergebniszusammenfassung. Freigabefähig sind nur genehmigte, ausreichend aggregierte Beobachtungen und die begründete Entscheidung. [M3-Scorecard mit synthetischen Ergebnissen](scorecard.md)

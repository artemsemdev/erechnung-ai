# Verfahrensdokumentation für den E-Rechnungsprozess

**Ausfüllvorlage.** Geltungsbereich [Unternehmen, Belegarten und Systeme] · Version [ ] · gültig ab [ ] · fachlich verantwortlich [ ] · technisch verantwortlich [ ] · Freigabe [Datum, Rolle]. Das Unternehmen gleicht die Vorlage mit dem tatsächlichen Verfahren ab und prüft sie mit der Steuerberatung vor dem Einsatz. [BMF GoBD, Rz. 151–155](https://usth.bundesfinanzministerium.de/ao/2026/Anhaenge/BMF-Schreiben-und-gleichlautende-Laendererlasse/Anhang-33/inhalt.html)

| Teil | Angaben, die das Unternehmen ergänzt |
| --- | --- |
| Allgemeine Beschreibung | Eingangskanäle, Belegarten, Prozessgrenzen, Übergaben und Verantwortliche. Zeichnen, wie ein Beleg vom Eingang über Prüfung und Freigabe zum Buchungsexport sowie zur Kanzlei gelangt. |
| Anwenderdokumentation | Prüfung am Original, Korrekturen, Freigabe, Ablehnung, Ausnahmefälle, Skonto und Dubletten. Für Bankänderungen den unabhängigen Prüfweg und die Zuständigkeit für Stammdaten erfassen. |
| Technische Systemdokumentation | Host, Anwendungen, eingesetzte Versionen, Systeme und Schnittstellen, Berechtigungen und Zugriffsgrenzen. Ablageorte für Original, eingebettete XML, Metadaten, Prüfergebnis und Buchungsreferenz dokumentieren. |
| Betriebsdokumentation | Überwachung, Störungserfassung, Sicherung und Wiederherstellung, Aktualisierung, Migration und Rückfall. Aufbewahrung, Löschung sowie Lesbarkeit und Datenzugriff mit Verweis auf die betriebliche Regelung erfassen. |

## Kontrollen und Nachweise

| Kontrolle | Zuständige Rolle | Nachweis und Ort |
| --- | --- | --- |
| Vollständiger Eingang und Zuordnung zum Original | [ ] | [Eingangsprotokoll, Prüfergebnis, Zuordnung zur Buchungszeile] |
| Dateiprüfung und Behandlung gesperrter Belege | [ ] | [Prüfstatus, Sperrgrund, Signaturstand, Quarantäneort, Zugriff und protokollierte erneute Prüfung] |
| Freigabe und geänderte Bankverbindung | [ ] | [Freigabeprotokoll, Stammdatenversion, Nachweis der unabhängigen Prüfung] |
| Export und Abgleich mit der Kanzlei | [ ] | [Buchungsstapel, Referenzen, Ergebnis der Abstimmung] |
| Wiederherstellung und Zugriff für eine Prüfung | [ ] | [Testdatum, wiederhergestellte Version, Nachweis der Lesbarkeit] |

## Versionierung

Für jede Änderung die Version, das Gültigkeitsdatum, den Anlass, die betroffenen Verfahrensschritte, die Prüfung und die Freigabe erfassen. Frühere Fassungen gemeinsam mit dem jeweils eingesetzten Systemstand nachvollziehbar aufbewahren. Beispielbelege, Protokolle und Betriebsdaten verbleiben in der freigegebenen Umgebung des Unternehmens.

## Anhang für den eingesetzten Stand

- Paket und Referenzhost erfassen. Version [ ] · Quell-Commit [ ] · Architektur [ ] · Name und SHA-256 des Freigabearchivs [ ] · Datum der Freigabe [ ].
- Belegschutz erfassen. Rechte für Originalspeicher [ ] · Prüfarbeitsplatz [ ] · Quarantäne [ ] · Lieferantenstammdaten [ ] · Wiederanlaufberechtigte [ ].
- Integrität erfassen. KoSIT- und Mustang-Regelstand [ ] · Scanner-Engine und separat verifizierte Signaturrevision [ ] · Aktualisierungsweg [ ] · Ablehnungs- und Rückfallprüfung [ ].
- Sicherung archivieren. Verantwortliche Person [ ] · Sicherungszeitpunkt [ ] · Datenbanken, Dokumente, Berechtigungsdateien und Exportreferenzen [ ] · Prüfsummen [ ] · Datum und Ergebnis des Wiederherstellungstests [ ].
- Ausgabe und Abgleich nachvollziehen. ERP-Importprofil [ ] · Format und Buchungskreis [ ] · Versionsnachweis der ausgestellten Rechnungen [ ] · Belegreferenz im EXTF [ ] · Importprotokoll der Kanzlei [ ]. [Betriebsanleitung](betrieb-und-einfuehrung.de.md#sicherung-wiederherstellung-und-rückfall)

# DATEV-Import im freigegebenen Testbestand abnehmen

**Stand.** Die technische EXTF-Ausgabe und der lokale Abgleich sind reproduzierbar. Die Fachabnahme wartet auf einen berechtigten DATEV-Operator, einen benannten Testbestand und ein abgeglichenes Importprotokoll. Die Freigabe gilt pro Produkt, Version, Importweg und geprüftem Buchungsfall. [Abnahme #26](https://github.com/artemsemdev/erechnung-ai/issues/26) · [DATEV-Format](https://developer.datev.de/de/file-formats/details/datev-format/format-description/booking-batch)

## Öffentlichen Prüffall lokal nachvollziehen

Das v0.1.0-Release enthält einen Buchungssatz mit 164,22 EUR im Soll, Konto `9901`, Gegenkonto `9911`, BU `0091`, Belegfeld 1 `SYN-M2-003`, Belegdatum 03.03.2026 und Kostenstelle `OFFICE`. Die Kontierung ist synthetisch. Der Originalbeleg ist `dev-scan.pdf` aus dem eingefrorenen M2-Korpus. Die EXTF-Datei hat SHA-256 `41b6d16f53745ed58b1a0f59a31b35a92c99e9039d5e0e64da7a688071194525`. [Release v0.1.0](https://github.com/artemsemdev/erechnung-ai/releases/tag/v0.1.0) · [Öffentliche Probe](../../samples/m4/datev-rehearsal-observation.json)

```sh
mkdir -p .local/m4-datev
gh release download v0.1.0 --repo artemsemdev/erechnung-ai \
  --pattern synthetic-extf.csv --dir .local/m4-datev
uv run --locked python scripts/reconcile_datev_import.py \
  .local/m4-datev/synthetic-extf.csv samples/m2/dev-scan.pdf \
  samples/m4/datev-rehearsal-observation.json
```

Das Ergebnis `matched` mit `evidence_kind: rehearsal` bestätigt den Prüffall und die Funktion des Abgleichs. Die Probe erfasst von Hand übernommene Referenzwerte aus dem Release. Sie liefert keine Betreiberbeobachtung aus DATEV.

## Testlauf im benannten DATEV-Produkt

1. Die Kanzlei benennt einen berechtigten Operator und einen isolierten Testbestand. Der Operator hält Produkt, Programmversion, Importweg, Buchungsperiode, Kontenrahmen und erlaubte Weitergabe fest. Der Testbestand und die Freigabe bleiben intern. Buchungen im produktiven Bestand sind für diese Freigabe gesperrt.
2. Der Operator prüft Berater- und Mandantennummer, Zeitraum, Kontenlänge, Konten und BU-Schlüssel gegen die freigegebene Testkonfiguration. Passt der öffentliche Satz, kann die Datei unter dem DATEV-Präfix `EXTF_` mit unveränderten Bytes bereitgestellt werden. Andernfalls erzeugt die Anwendung einen neuen synthetischen Satz mit freigegebenem Testprofil und Mapping. Protokollieren Sie Profilversion, Originalhash, Exporthash und den erwarteten Buchungssatz vor dem Import. [DATEV-Header](https://developer.datev.de/de/file-format/details/datev-format/format-description/header) · [DATEV-Beispieldatei](https://developer.datev.de/de/file-format/details/datev-format/format-description/sample-data)
3. Der Operator nutzt die Stapelverarbeitung des benannten Produkts. Er dokumentiert die Zahl angenommener Buchungssätze, erhaltene Stapel- und Satzreferenzen, Hinweise und Fehler. Vergleichen Sie Betrag, Soll/Haben, Währung, Konto, Gegenkonto, BU, Belegdatum, Belegfeld 1 und Kostenstelle mit dem Soll. Bei Fehlern, ungeklärten Hinweisen oder Abweichungen bleibt die Freigabe offen.
4. Vom erhaltenen Buchungssatz geht der Operator zurück zum Original. Bleibt die lokale Quittung in `Beleginfo` erhalten, gleicht er diese mit der Quittung des Originals ab. Sonst führt er ein freigegebenes lokales Register mit empfangener Stapel- und Satzreferenz, Belegfeld 1, lokaler Quittung sowie Original- und Exporthash. Er löst im Register eine erhaltene Satzreferenz auf und prüft das Original. Ein nativer Beleglink ist eine gesondert nachzuweisende Produkteigenschaft. [DATEV-Felder Beleglink und Beleginfo](https://developer.datev.de/de/file-formats/details/datev-format/format-description/booking-batch)
5. Legen Sie den beobachteten Satz in einer privaten Kopie der [JSON-Vorlage](../../samples/m4/datev-rehearsal-observation.json) ab. Verwenden Sie `datev_test` erst nach einem tatsächlichen Testlauf. Erfassen Sie die Programmversion, die Importfunktion, das Datum, die Operatorrolle und einen internen Verweis auf das Protokoll. Tragen Sie Fehler und Hinweise ein. Bei Hinweisen bedeutet `reviewed`, dass der Operator die Disposition im referenzierten Protokoll dokumentiert hat. Als `row_reference` dient die erhaltene Satzreferenz. `source_sha256` stammt aus der lokalen Quittung. `trace_method` beschreibt entweder die nachgewiesene `imported_beleginfo` oder das freigegebene `local_register`.
6. Führen Sie den lokalen Abgleich mit den tatsächlich importierten Bytes, dem aufgelösten Original und der privaten Beobachtung aus. Die Kanzlei prüft zusätzlich die Befugnis, den Testbestand und das Originalprotokoll. Halten Sie das fachliche Ergebnis, offene Abweichungen und den Geltungsbereich fest. Für GitHub genügt eine vom Betreiber freigegebene Zusammenfassung ohne Mandantendaten.

```sh
uv run --locked python scripts/reconcile_datev_import.py \
  /pfad/zur/privaten/EXTF_Buchungsstapel.csv /pfad/zum/aufgeloesten/original.pdf \
  /pfad/zur/privaten/import-beobachtung.json
```

Die lokale Prüfung vergleicht eine genehmigte EXTF-Zeile und Originalhash mit der protokollierten Beobachtung. Die Fachfreigabe bleibt beim benannten Operator und der Kanzlei. Bei Ablehnung bleiben Protokoll und Export-Hash erhalten. Vor einem erneuten Import klärt der Operator, ob im Testbestand bereits ein Satz angelegt wurde.

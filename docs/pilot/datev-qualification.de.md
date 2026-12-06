# EXTF lokal abgleichen und DATEV-Test vorbereiten

**Stand.** Der öffentliche EXTF-Abgleich ist abgeschlossen. Eine spätere Fachabnahme gilt für das im Test benannte Produkt, die Programmversion, den Importweg und den geprüften Buchungsfall. [Lokaler Nachweis #26](https://github.com/artemsemdev/erechnung-ai/issues/26) · [DATEV-Format](https://developer.datev.de/de/file-formats/details/datev-format/format-description/booking-batch)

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

Der wiederholte Lauf ergab `matched`, `matched_rows: 1` und `trace_method: local_register` für `evidence_kind: rehearsal`. Der Originalhash lautet `f9f098d4ece9176458f208a2dad1f4b4dfd750c0cb470a27fc2426e217039e1d`. Die vorbereitete Beobachtung ordnet die lokale Quittung aus `Beleginfo` dem Original zu. Als Negativkontrolle wurde der beobachtete Betrag auf `164.23` geändert. Der Abgleich endete mit Status 1 und meldete das Feld `amount`.

```sh
jq '.amount = "164.23"' samples/m4/datev-rehearsal-observation.json \
  > .local/m4-datev/wrong-amount.json
uv run --locked python scripts/reconcile_datev_import.py \
  .local/m4-datev/synthetic-extf.csv samples/m2/dev-scan.pdf \
  .local/m4-datev/wrong-amount.json
```

Die Werte stammen aus dem veröffentlichten Prüffall. Die Feldübereinstimmung und der lokale Originalhash bilden den Nachweis der Übung. Für eine DATEV-Kompatibilitätsaussage ist ein beobachteter Import erforderlich. [EXTF-Artefakt](https://github.com/artemsemdev/erechnung-ai/releases/download/v0.1.0/synthetic-extf.csv) · [Lokale Regressionstests](../../tests/test_datev_reconciliation.py)

## Testlauf bei einem künftigen Betreiber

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

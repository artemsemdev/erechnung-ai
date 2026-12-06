# Synthetic offline recovery rehearsal

Run the complete package smoke and replay on an isolated Docker host. This starts fresh Compose projects, loads the sealed image archive, runs the fixture scanner and removes the temporary project volumes. The output directory receives synthetic evidence only.

```sh
./smoke_offline_bundle.sh "$PWD" /absolute/private/path/rehearsal-evidence
```

| Scenario | What the rehearsal verifies |
| --- | --- |
| Load and isolate | The archive checksum and three local image IDs agree with the manifest. Review and PostgreSQL use network mode `none`. A separate probe has only loopback, cannot reach a documentation-network IP and sees no host fixture path. |
| Degraded dependencies | An expired synthetic signature snapshot defers an official structured invoice. Audited reprocessing on the fresh snapshot preserves the original digest. An unavailable private model socket routes a scanned fixture to review. |
| AP and outbound | The structured control reaches the KoSIT path. A screened raster is manually corrected and approved through the authenticated German UI. A held canary cannot be previewed or exported. The ERP command issues two independently validated XML/PDF/A-3 artifacts. |
| Store exhaustion | A dedicated 1 MiB tmpfs produces `SQLITE_FULL` during capture. Prior committed data survives the failed transaction, and a later bounded capture succeeds. |
| Month-end planning | Submit 500 distinct small synthetic controls. Measure intake, maximum queue age and drain throughput. The database and lease path are real. The completion driver is synthetic. The measurements characterize the queue and lease path on the named host. Full invoice-validation throughput remains a separate site capacity measurement. |
| Restore and rollback | Stop review and restore both the PostgreSQL dump and retained local stores into a separate project. Verify four original hashes, pending review, quarantine, checkpoint and audit counts, byte-identical EXTF replay with one membership, and both issued PDF hashes. Reject a bad configuration in the candidate instance and restart the original checkpoint. |

`offline-rehearsal.json` carries the observed image digests, scenario outcomes, host and timings. `synthetic-extf.csv` and two PDFs come from that same run. The replay is a scripted synthetic session. Client-specific migrations, scanner approval and importer reconciliation use separately authorized site procedures. [German operator guide](betrieb-und-einfuehrung.de.md) · [Acceptance plan](../acceptance.md)

The archive verifies the original worker digest on import. The replay renews an expired **synthetic** scanner snapshot with the bundled fixture generator and records the local derivative image ID. Production scanner freshness is enforced independently under the site procedure.

The retained Linux amd64 run restored four original hashes, seven graph checkpoints and five decision events. The repeated EXTF request returned identical bytes with one stored membership. All 500 queue controls settled under the simulated completion driver. The isolated disk probe recovered after a real SQLite full condition. [Run 47593796140](https://github.com/artemsemdev/erechnung-ai/actions/runs/47593796140) · [Retained measurements](../../samples/m3/evidence/offline-rehearsal.json)

# Interactive synthetic demo

Run the German review queue with screened reference documents, a disposable PostgreSQL database and real ZUGFeRD validation. The session binds the UI and database to loopback. The app uses the frozen fixture set and a synthetic scanner snapshot. The [offline release](v0.1.0-walkthrough.md) demonstrates the deployment and recovery profile.

## Start the session

Install Make, uv, Java 21 and Docker Engine with BuildKit. Use a Unix socket on the local Docker host. The first run downloads pinned validators and builds the worker and database images. Startup time includes generating and validating both outbound PDFs. Subsequent runs reuse Docker's build layers.

```sh
make demo
```

The terminal shows the queue URL, a link to each prepared scan and the private path containing the temporary `reviewer` password. Open the queue and use those credentials in the browser's sign-in dialog. Each run has fresh state in `.local/portfolio-demo-*` and automatically allocated loopback ports. Press Ctrl-C to stop the server and remove the database container. Synthetic outputs and the log stay in that session directory. The credential file is removed at shutdown.

## Walk through the case

1. In the queue, start the `STRUCTURED_VALIDATED` case. Its detail view shows the fields from the official KoSIT sample and their XML source paths.
2. Follow the **Scan** link from the terminal. The German detail screen shows the screened original beside the editable draft, with the published fixture values already entered. Verify them and select **Beleg freigeben**. Use **DATEV-Stapel herunterladen**. Both downloads for that approval contain the same EXTF bytes.
3. Follow the **Bank hold** link. The observed account in this synthetic scan differs from its separate supplier master entry. The reason shown is `BANK_ACCOUNT_MISMATCH`. Approval and export require a verified account.
4. Open the two files in `issued/` and `validated-issuance.json` in your session directory. The JSON reports container and XML validation for both issued invoices.

## Verify the flow automatically

```sh
make test-demo
```

The smoke uses the same server and data preparation. It checks the PNG preview and supplier-bank hold, approves the fixture through HTTP, compares two EXTF downloads, and verifies that a subsequent bank-master change blocks the already approved export. It also checks both outbound validation reports, then stops the session. [Repository checks](https://github.com/artemsemdev/erechnung-ai/actions/workflows/ci.yml)

On macOS arm64 with Docker Desktop and warm Docker layers, one measured start took 80.4 seconds from the launcher to the ready queue, including two live Mustang validations. GitHub Actions runs the automated smoke on Linux amd64. The host review server uses loopback HTTP. The worker runs in a restricted Linux container, and the published release contains the separate offline deployment topology. [Native Linux replay](v0.1.0-walkthrough.md)

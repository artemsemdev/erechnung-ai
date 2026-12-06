"""Serve the fixed synthetic portfolio on loopback with a disposable PostgreSQL."""

import argparse
import base64
import http.client
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path
from secrets import token_hex
from tempfile import mkdtemp
from time import perf_counter, sleep
from urllib.parse import urlencode

from offline_operations import prepare

from erechnung_ai.pilot.admission import AdmissionGate, Receipt, SecurityStatus
from erechnung_ai.pilot.worker import DockerProcess, process_receipt

SAMPLES = Path("samples").resolve()
VALIDATORS = Path(".local/validators").resolve()
PYTHON = sys.executable


def command(*args: str, env: dict[str, str] | None = None) -> str:
    return subprocess.check_output(args, text=True, timeout=600, env=env).strip()


def local_docker() -> tuple[Path, tuple[str, ...]]:
    endpoint = os.environ.get("DOCKER_HOST") or command(
        "docker", "context", "inspect", "--format", "{{.Endpoints.docker.Host}}"
    )
    path = Path(endpoint.removeprefix("unix://"))
    if not endpoint.startswith("unix://") or not path.is_socket():
        raise ValueError("The demo needs a local Docker Engine Unix socket.")
    return path, ("docker", "--host", endpoint)


@contextmanager
def review_database(docker: tuple[str, ...]) -> Iterator[str]:
    name = f"erechnung-demo-db-{token_hex(6)}"
    password = token_hex(24)
    image = command(
        *docker, "build", "--quiet", "-f", "deploy/offline/postgres.Dockerfile", "."
    )
    try:
        command(
            *docker,
            "run",
            "--detach",
            "--rm",
            "--name",
            name,
            "--tmpfs",
            "/var/lib/postgresql:rw,size=192m",
            "--publish",
            "127.0.0.1::5432",
            "--env",
            "POSTGRES_PASSWORD",
            image,
            env=dict(os.environ, POSTGRES_PASSWORD=password),
        )
        for _attempt in range(30):
            ready = subprocess.run(
                (*docker, "exec", name, "pg_isready", "-h", "127.0.0.1", "-q"),
                check=False,
                timeout=5,
            )
            if ready.returncode == 0:
                break
            sleep(1)
        else:
            raise ValueError("The disposable demo database did not start.")
        address = command(*docker, "port", name, "5432/tcp")
        if not re.fullmatch(r"127\.0\.0\.1:[0-9]+", address):
            raise ValueError("The demo database did not bind to loopback.")
        yield f"postgresql://postgres:{password}@{address}/postgres"
    finally:
        subprocess.run(
            (*docker, "rm", "--force", name),
            check=False,
            timeout=30,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )


class ReviewBrowser:
    def __init__(self, port: int, password: str) -> None:
        self.port = port
        encoded = base64.b64encode(f"reviewer:{password}".encode()).decode()
        self.headers = {"Authorization": f"Basic {encoded}"}

    def request(
        self, path: str, fields: dict[str, str] | None = None
    ) -> tuple[int, bytes]:
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            if fields is None:
                connection.request("GET", path, headers=self.headers)
            else:
                connection.request(
                    "POST",
                    path,
                    body=urlencode(fields),
                    headers={
                        **self.headers,
                        "Content-Type": "application/x-www-form-urlencoded",
                    },
                )
            response = connection.getresponse()
            return response.status, response.read()
        finally:
            connection.close()

    def form(self, page: str, action: str) -> dict[str, str]:
        status, content = self.request(page)
        form = re.search(
            rf'<form[^>]*action="{re.escape(action)}"[^>]*>(.*?)</form>',
            content.decode(),
            re.DOTALL,
        )
        if status != 200 or form is None:
            raise ValueError(
                f"The demo form {action.rsplit('/', maxsplit=1)[-1]} is unavailable."
            )
        return dict(
            re.findall(
                r'type="hidden" name="([a-z]+)" value="([A-Za-z0-9._-]+)"', form[1]
            )
        )


@contextmanager
def review_server(
    state: Path, dsn: str
) -> Iterator[tuple[ReviewBrowser, subprocess.Popen[bytes]]]:
    config = state / "config"
    login = config / "fixture-login.json"
    password: str = json.loads(login.read_bytes())["reviewer"]
    with socket.socket() as available:
        available.bind(("127.0.0.1", 0))
        port = int(available.getsockname()[1])
    browser = ReviewBrowser(port, password)
    with (state / "review.log").open("w") as log:
        server = subprocess.Popen(
            (
                PYTHON,
                "-m",
                "erechnung_ai",
                "serve-review",
                "--port",
                str(port),
                "--store",
                str(state / "admission.sqlite3"),
                "--accounts",
                str(config / "accounts.json"),
                "--booking-mapping",
                str(config / "booking.json"),
                "--supplier-master",
                str(config / "supplier-master.json"),
                "--datev-profile",
                str(config / "datev.json"),
            ),
            env=dict(os.environ, ERECHNUNG_REVIEW_DSN=dsn, LANGSMITH_TRACING="false"),
            stdout=log,
            stderr=log,
        )
        try:
            for _attempt in range(30):
                if server.poll() is not None:
                    break
                try:
                    if browser.request("/")[0] == 200 and server.poll() is None:
                        break
                except OSError:
                    pass
                sleep(1)
            else:
                raise ValueError(
                    f"The synthetic review server did not start. See {log.name}."
                )
            if server.poll() is not None:
                raise ValueError(
                    f"The synthetic review server stopped. See {log.name}."
                )
            yield browser, server
        finally:
            if server.poll() is None:
                server.terminate()
                try:
                    server.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    server.kill()
                    server.wait()
            login.unlink(missing_ok=True)


def admit_sample(
    gate: AdmissionGate, worker: DockerProcess, path: Path, digest: str, reason: str
) -> Receipt:
    if sha256(path.read_bytes()).hexdigest() != digest:
        raise ValueError(f"The published demo fixture {path.name} changed.")
    receipt = gate.submit(path.parent, path.name)
    if receipt.sha256 != digest:
        raise ValueError("The admitted fixture digest does not match the manifest.")
    ready = process_receipt(gate, receipt.id, worker)
    if (
        ready is None
        or ready.status != SecurityStatus.ADMITTED
        or ready.reason != reason
    ):
        result = ready.reason if ready else "NO_WORKER_RESULT"
        raise ValueError(
            f"The synthetic worker could not admit {path.name} ({result})."
        )
    return ready


def seed(state: Path, worker: DockerProcess) -> dict[str, Receipt]:
    gate = AdmissionGate(state / "admission.sqlite3")
    structured = "kosit/01.01a-INVOICE_ubl.xml"
    checksums = {
        name: checksum
        for checksum, name in (
            line.split() for line in (SAMPLES / "SHA256SUMS").read_text().splitlines()
        )
    }
    cases = json.loads((SAMPLES / "m2/manifest.json").read_text())["cases"]
    return {
        "structured": admit_sample(
            gate,
            worker,
            SAMPLES / structured,
            checksums[structured],
            "STRUCTURED_VALIDATED",
        ),
        **{
            case["id"]: admit_sample(
                gate,
                worker,
                SAMPLES / "m2" / case["file"],
                case["sha256"],
                "VISUAL_READY",
            )
            for case in cases
            if case["id"] in {"dev-scan", "hold-scan"}
        },
    }


def draft(browser: ReviewBrowser, receipt: Receipt, *, held: bool) -> str:
    detail = f"/belege/{receipt.id}"
    start = f"{detail}/start"
    if browser.request(start, browser.form("/", start))[0] != 303:
        raise ValueError("The synthetic scan could not enter review.")
    cases = json.loads((SAMPLES / "m2/manifest.json").read_text())["cases"]
    case = next(
        row for row in cases if row["id"] == ("hold-scan" if held else "dev-scan")
    )
    values = {key: entry["value"] for key, entry in case["fields"].items()}
    fields = {
        key: values[key]
        for key in ("invoice_id", "issue_date", "net", "tax", "gross", "iban")
    }
    fields.update(
        seller_name=values["supplier"],
        seller_vat="DE000000002" if held else "DE000000001",
        buyer_name="Demo GmbH",
        rate="19",
        payment="58",
        single_line="yes",
        reason="Werte aus dem freigegebenen Übungsbeleg geprüft",
    )
    save = f"{detail}/speichern"
    if browser.request(save, {**browser.form(detail, save), **fields})[0] != 303:
        raise ValueError("The demo could not save the checked fixture values.")
    return detail


def verify_review(browser: ReviewBrowser, good: str, held: str, state: Path) -> None:
    image_status, image = browser.request(f"{good}/vorschau/1.png")
    hold_status, notice = browser.request(held)
    if image_status != 200 or not image.startswith(b"\x89PNG"):
        raise ValueError("The review does not show the screened original preview.")
    if (
        hold_status != 200
        or b"BANK_ACCOUNT_MISMATCH" not in notice
        or f'action="{held}/freigeben"'.encode() in notice
    ):
        raise ValueError(
            "The mismatch fixture did not show a guarded supplier-bank hold."
        )
    approve = f"{good}/freigeben"
    if browser.request(approve, browser.form(good, approve))[0] != 303:
        raise ValueError("Review approval did not persist.")
    export = f"{good}/datev"
    status, content = browser.request(export, browser.form(good, export))
    if (
        status != 200
        or not content.startswith(b'"EXTF";700;21;')
        or browser.request(export, browser.form(good, export)) != (status, content)
    ):
        raise ValueError("The approved EXTF must replay byte for byte.")
    (state / "synthetic-extf.csv").write_bytes(content)
    before = browser.form(good, export)
    master = state / "config/supplier-master.json"
    previous = master.read_bytes()
    new = json.loads(previous)
    new["suppliers"]["vat:DE000000001"]["accounts"] = ["DE89370400440532013000"]
    master.write_text(json.dumps(new), encoding="utf-8")
    try:
        status, denial = browser.request(export, before)
        if status != 409 or b"BANK_ACCOUNT_MISMATCH" not in denial:
            raise ValueError(
                "An approved export must stop after the verified bank details change."
            )
    finally:
        master.write_bytes(previous)
    print("Bank hold verified. Approved EXTF replay is byte-identical.", flush=True)


def run_demo(state: Path, *, check: bool) -> None:
    started = perf_counter()
    docker_socket, docker = local_docker()
    print(f"Preparing local synthetic session in {state}", flush=True)
    worker_image = os.environ.get("ERECHNUNG_DEMO_WORKER_IMAGE") if check else None
    if worker_image is None:
        print("Preparing the restricted synthetic worker image.", flush=True)
        scanner = state / "scanner"
        command(PYTHON, "scripts/make_test_scanner_snapshot.py", str(scanner))
        worker_image = command(
            *docker,
            "build",
            "--quiet",
            "-f",
            "deploy/sandbox/Dockerfile",
            "--build-context",
            f"validators={VALIDATORS}",
            "--build-context",
            f"scanner={scanner}",
            ".",
        )
    prepare(state, SAMPLES)
    master = state / "config/supplier-master.json"
    data = json.loads(master.read_text())
    data["suppliers"]["vat:DE000000002"] = {"accounts": ["DE89370400440532013000"]}
    master.write_text(json.dumps(data), encoding="utf-8")
    receipts = seed(state, DockerProcess(docker_socket, worker_image, synthetic=True))
    issued = command(
        PYTHON,
        "-m",
        "erechnung_ai",
        "issue-erp",
        str(SAMPLES / "m3/outbound.csv"),
        "--erp-profile",
        str(SAMPLES / "m3/erp-profile.json"),
        "--validators",
        str(VALIDATORS),
        "--outbound-store",
        str(state / "outbound.db"),
        "--output",
        str(state / "issued"),
    )
    invoices = json.loads(issued)["invoices"]
    if len(invoices) != 2 or not all(
        item["validation"]["container_valid"] and item["validation"]["xml_valid"]
        for item in invoices
    ):
        raise ValueError("Both synthetic outbound invoices must pass validation.")
    (state / "validated-issuance.json").write_text(issued + "\n", encoding="utf-8")
    print("Starting the disposable PostgreSQL and review server.", flush=True)
    with review_database(docker) as dsn, review_server(state, dsn) as (browser, server):
        good = draft(browser, receipts["dev-scan"], held=False)
        hold = draft(browser, receipts["hold-scan"], held=True)
        if check:
            verify_review(browser, good, hold, state)
            return
        url = f"http://127.0.0.1:{browser.port}"
        metadata = {
            "url": url,
            "review": good,
            "hold": hold,
            "structured_receipt": receipts["structured"].id,
        }
        (state / "demo.json").write_text(json.dumps(metadata), encoding="utf-8")
        print(
            f"Ready in {perf_counter() - started:.1f} s\nQueue: {url}\nScan: {url}{good}\nBank hold: {url}{hold}",
            flush=True,
        )
        print(
            f"Sign in as reviewer. Local password: {state / 'config/fixture-login.json'}",
            flush=True,
        )
        print(
            f"Two validated ZUGFeRD files: {state / 'issued'}\nUse Ctrl-C to stop the session.",
            flush=True,
        )
        raise ValueError(f"The review server exited with status {server.wait()}.")


def interrupt(_signal: int, _frame: object) -> None:
    raise KeyboardInterrupt


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check", action="store_true", help="Run the synthetic smoke and exit."
    )
    args = parser.parse_args()
    if shutil.which("docker") is None or shutil.which("java") is None:
        parser.exit(1, "Install Docker Engine and Java 21 before starting the demo.\n")
    signal.signal(signal.SIGTERM, interrupt)
    Path(".local").mkdir(mode=0o700, exist_ok=True)
    state = Path(mkdtemp(prefix="portfolio-demo-", dir=".local")).resolve()
    try:
        run_demo(state, check=args.check)
    except KeyboardInterrupt:
        print(f"Stopped. Synthetic evidence is in {state}.")
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        parser.exit(1, f"The synthetic demo stopped: {error}\n")
    finally:
        (state / "config/fixture-login.json").unlink(missing_ok=True)


if __name__ == "__main__":
    main()

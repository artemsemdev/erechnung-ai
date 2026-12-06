"""Initialize an isolated synthetic replay or submit one packaged fixture."""

import argparse
import json
import os
import shutil
from hashlib import sha256
from pathlib import Path
from secrets import token_hex, token_urlsafe

from erechnung_ai.pilot.admission import AdmissionGate, Operator
from erechnung_ai.pilot.review_ui import ReviewUser
from erechnung_ai.pilot.serve import Accounts
from erechnung_ai.pilot.worker import DockerProcess, process_receipt

ROOT = Path("/opt/fixtures")


def _private(file: Path, value: str) -> None:
    fd = os.open(file, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(value + "\n")


def prepare(state: Path, fixtures: Path = ROOT) -> None:
    location = state / "config"
    location.mkdir(mode=0o700)
    reviewer, security = token_urlsafe(27), token_urlsafe(27)
    account = Accounts(
        signing_key=token_hex(32),
        users={
            "reviewer": ReviewUser.from_password(reviewer, "reviewer"),
            "security": ReviewUser.from_password(security, "security"),
        },
    )
    _private(location / "accounts.json", account.model_dump_json())
    _private(
        location / "fixture-login.json",
        json.dumps({"reviewer": reviewer, "security": security}),
    )
    shutil.copyfile(fixtures / "m2/booking-skr03.json", location / "booking.json")
    shutil.copyfile(
        fixtures / "m2/datev-profile.synthetic.json", location / "datev.json"
    )
    _private(
        location / "supplier-master.json",
        json.dumps(
            {
                "revision": "synthetic-offline-v1",
                "effective_from": "2020-01-01",
                "valid_through": "2099-12-31",
                "suppliers": {
                    "vat:DE000000001": {"accounts": ["DE79000000001234567890"]}
                },
            }
        ),
    )


def fixture(state: Path, name: str, image: str) -> None:
    if name in {"scan", "pending"}:
        path = ROOT / ("m2/dev-scan.pdf" if name == "scan" else "m2/hold-scan.pdf")
        data = json.loads((path.parent / "manifest.json").read_bytes())["cases"]
        expected = next(item["sha256"] for item in data if item["file"] == path.name)
    elif name == "canary":
        path = ROOT / "m2/security/scanner-canary.pdf"
        data = json.loads((path.parent / "manifest.json").read_bytes())["cases"]
        expected = next(item["sha256"] for item in data if item["file"] == path.name)
    else:
        path = ROOT / "kosit/01.01a-INVOICE_ubl.xml"
        expected = ""
    if expected and sha256(path.read_bytes()).hexdigest() != expected:
        raise SystemExit("The packaged fixture hash changed.")
    gate = AdmissionGate(state / "pilot/admission.sqlite3")
    receipt = gate.submit(path.parent, path.name)
    result = process_receipt(
        gate,
        receipt.id,
        DockerProcess(Path("/var/run/docker.sock"), image, synthetic=True),
    )
    active = result or gate.receipt(receipt.id)
    if active is None:
        raise SystemExit("The packaged fixture has no receipt.")
    print(active.model_dump_json())


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "fixture", "retry-fixture"))
    parser.add_argument("--state", type=Path, default=Path("/state"))
    parser.add_argument(
        "--fixture", choices=("structured", "scan", "pending", "canary")
    )
    parser.add_argument("--worker-image")
    parser.add_argument("--receipt")
    args = parser.parse_args()
    if args.action == "prepare":
        prepare(args.state)
    elif args.action == "retry-fixture":
        if not (args.receipt and args.worker_image):
            parser.error("Provide the fixture receipt and worker image.")
        gate = AdmissionGate(args.state / "pilot/admission.sqlite3")
        previous = gate.receipt(args.receipt)
        if previous is None:
            parser.error("Fixture receipt is missing.")
        gate.reprocess(
            previous.id,
            previous.generation,
            Operator(identifier="rehearsal", role="security"),
        )
        result = process_receipt(
            gate,
            previous.id,
            DockerProcess(
                Path("/var/run/docker.sock"), args.worker_image, synthetic=True
            ),
        )
        if result is None:
            raise SystemExit("Fixture retry was not processed.")
        print(result.model_dump_json())
    else:
        if not (args.fixture and args.worker_image):
            parser.error(
                "The fixture command needs a packaged fixture and worker image ID."
            )
        fixture(args.state, args.fixture, args.worker_image)


if __name__ == "__main__":
    main()

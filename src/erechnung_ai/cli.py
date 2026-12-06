"""A local file submission entry point for the structured intake slice."""

import argparse
import json
import re
import sqlite3
import sys
from pathlib import Path
from typing import Final

from pydantic import ValidationError

from .bank import SupplierMaster
from .classify import MAX_DOCUMENT_BYTES
from .intake import StructuredIntake
from .models import Disposition
from .outbound.erp import ErpError, read_erp
from .pilot.admission import (
    AdmissionGate,
    AdmissionPolicy,
    CapacityReached,
    DocumentEnvelope,
    SecurityStatus,
    StaleWork,
)
from .pilot.extraction import ExtractionStatus, extract_text
from .pilot.inference import UnixOllama, model_for_receipt
from .pilot.worker import DockerProcess, WorkerReport, process_receipt
from .store import IntakeStore
from .validators import JavaValidator

EXIT_CODES: Final = {
    Disposition.ACCEPTED: 0,
    Disposition.NEEDS_REVIEW: 2,
    Disposition.BLOCKED: 3,
    Disposition.UNSUPPORTED: 4,
}
SECURITY_EXIT_CODES: Final = {
    SecurityStatus.ADMITTED: 0,
    SecurityStatus.QUARANTINED: 3,
    SecurityStatus.UNSUPPORTED: 4,
    SecurityStatus.DEFERRED: 2,
    SecurityStatus.REVIEW_REQUIRED: 2,
}


def _source_label(value: str) -> str:
    if not re.fullmatch(r"[a-zA-Z0-9._-]{1,64}", value):
        raise argparse.ArgumentTypeError(
            "Use a source label of 1–64 letters, digits, dots or dashes."
        )
    return value


def _positive_timeout(value: str) -> float:
    try:
        timeout = float(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError("Use a timeout in seconds.") from error
    if not 0 < timeout <= 120:
        raise argparse.ArgumentTypeError(
            "Use a timeout of more than 0 and at most 120 seconds."
        )
    return timeout


def _report_error(code: str, message: str) -> int:
    print(
        json.dumps({"schema_version": 1, "error": {"code": code, "message": message}}),
        file=sys.stderr,
    )
    return 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="erechnung-ai")
    actions = parser.add_subparsers(dest="action", required=True)
    erp = actions.add_parser("map-erp", help="Validate and map one ERP CSV batch.")
    erp.add_argument("csv", type=Path)
    erp.add_argument("--erp-profile", type=Path, required=True)
    outbound = actions.add_parser(
        "issue-erp", help="Issue verified outbound ZUGFeRD from a local batch."
    )
    outbound.add_argument("csv", type=Path)
    outbound.add_argument("--erp-profile", type=Path, required=True)
    outbound.add_argument("--validators", type=Path, default=Path(".local/validators"))
    outbound.add_argument(
        "--outbound-store", type=Path, default=Path(".local/outbound/state.db")
    )
    outbound.add_argument("--output", type=Path, required=True)
    ingest = actions.add_parser("ingest", help="Submit one local invoice file.")
    ingest.add_argument("invoice", type=Path)
    ingest.add_argument(
        "--store", type=Path, default=Path(".local/intake/invoices.sqlite3")
    )
    ingest.add_argument("--validators", type=Path, default=Path(".local/validators"))
    ingest.add_argument("--supplier-master", type=Path)
    ingest.add_argument("--source", type=_source_label, default="drop-folder")
    ingest.add_argument("--validator-timeout", type=_positive_timeout, default=30.0)
    admit = actions.add_parser(
        "admit", help="Capture one invoice for screened pilot intake."
    )
    admit.add_argument("filename", help="A file name inside the configured spool.")
    admit.add_argument("--spool", type=Path, required=True)
    admit.add_argument(
        "--store", type=Path, default=Path(".local/pilot/admission.sqlite3")
    )
    admit.add_argument("--policy-version", default="m2-v1")
    admit.add_argument(
        "--claimed-type", type=DocumentEnvelope, choices=list(DocumentEnvelope)
    )
    process = actions.add_parser(
        "process", help="Screen and process one admitted pilot receipt."
    )
    process.add_argument("receipt")
    process.add_argument(
        "--store", type=Path, default=Path(".local/pilot/admission.sqlite3")
    )
    process.add_argument("--policy-version", default="m2-v1")
    process.add_argument(
        "--image", required=True, help="Local Docker image ID, in sha256 form."
    )
    process.add_argument(
        "--docker-socket", type=Path, default=Path("/var/run/docker.sock")
    )
    extract = actions.add_parser(
        "extract-text", help="Propose fields from screened digital text."
    )
    extract.add_argument("receipt")
    extract.add_argument(
        "--store", type=Path, default=Path(".local/pilot/admission.sqlite3")
    )
    extract.add_argument("--policy-version", default="m2-v1")
    visual = actions.add_parser(
        "extract-visual", help="Propose fields through the private visual model."
    )
    visual.add_argument("receipt")
    visual.add_argument(
        "--store", type=Path, default=Path(".local/pilot/admission.sqlite3")
    )
    visual.add_argument("--policy-version", default="m2-v1")
    visual.add_argument("--inference-socket", type=Path, required=True)
    visual.add_argument("--model", required=True)
    visual.add_argument("--model-digest", required=True)
    accounts = actions.add_parser(
        "create-review-accounts", help="Provision two local AP pilot accounts."
    )
    accounts.add_argument("--output", type=Path, required=True)
    accounts.add_argument("--reviewer", type=_source_label, required=True)
    accounts.add_argument("--operator", type=_source_label, required=True)
    review = actions.add_parser("serve-review", help="Start the local AP review UI.")
    review.add_argument(
        "--store", type=Path, default=Path(".local/pilot/admission.sqlite3")
    )
    review.add_argument("--accounts", type=Path, required=True)
    review.add_argument("--booking-mapping", type=Path, required=True)
    review.add_argument("--supplier-master", type=Path)
    review.add_argument("--policy-version", default="m2-v1")
    review.add_argument("--port", type=int, default=8765)
    review.add_argument("--inference-socket", type=Path)
    review.add_argument("--model")
    review.add_argument("--model-digest")
    review.add_argument("--datev-profile", type=Path)
    review.add_argument("--unix-socket", type=Path)
    args = parser.parse_args(argv)

    if args.action in {"map-erp", "issue-erp"}:
        try:
            batch = read_erp(args.csv, args.erp_profile)
        except ErpError as error:
            return _report_error(error.code, f"Row {error.row}, field {error.field}.")
        except OSError:
            return _report_error(
                "ERP_READ_FAILED", "Could not read the local ERP inputs."
            )
        if args.action == "issue-erp":
            from .outbound.release import MustangBuilder, OutboundFailure, OutboundStore

            try:
                store = OutboundStore(args.outbound_store)
                builder = MustangBuilder(args.validators)
                validator = JavaValidator(args.validators, timeout=90.0)
                receipts = [
                    store.issue(entry, builder, validator, args.output)
                    for entry in batch
                ]
            except OutboundFailure as error:
                return _report_error(
                    error.code, "The outbound destination is unavailable."
                )
            except (OSError, sqlite3.Error):
                return _report_error(
                    "OUTBOUND_IO_FAILED", "Could not complete local issuance."
                )
            print(
                json.dumps(
                    {
                        "schema_version": 1,
                        "invoices": [
                            entry.model_dump(mode="json") for entry in receipts
                        ],
                    }
                )
            )
            return 0 if all(entry.status == "issued" for entry in receipts) else 3
        print(
            json.dumps(
                {
                    "schema_version": 1,
                    "invoices": [entry.model_dump(mode="json") for entry in batch],
                },
                ensure_ascii=False,
            )
        )
        return 0

    if args.action in {"create-review-accounts", "serve-review"}:
        try:
            from .pilot.serve import provision_accounts, serve
        except ImportError:
            return _report_error("REVIEW_EXTRA_MISSING", "Install the review extra.")
        try:
            if args.action == "create-review-accounts":
                provision_accounts(args.output, args.reviewer, args.operator)
            else:
                options = (args.inference_socket, args.model, args.model_digest)
                if any(options) and not all(options):
                    raise ValueError("Provide the complete inference profile.")
                runtime = UnixOllama(*options) if all(options) else None
                serve(
                    args.store,
                    args.booking_mapping,
                    args.accounts,
                    args.supplier_master,
                    version=args.policy_version,
                    port=args.port,
                    runtime=runtime,
                    datev_path=args.datev_profile,
                    unix_socket=args.unix_socket,
                )
        except (OSError, ValueError):
            return _report_error(
                "REVIEW_CONFIG_INVALID", "Check the local pilot configuration."
            )
        return 0

    if args.action in {"admit", "process", "extract-text", "extract-visual"}:
        try:
            gate = AdmissionGate(
                args.store, AdmissionPolicy(version=args.policy_version)
            )
            if args.action == "admit":
                receipt = gate.submit(
                    args.spool, args.filename, claimed=args.claimed_type
                )
            elif args.action in {"extract-text", "extract-visual"}:
                if args.action == "extract-visual":
                    draft = model_for_receipt(
                        gate,
                        args.receipt,
                        UnixOllama(
                            args.inference_socket, args.model, args.model_digest
                        ),
                    )
                else:
                    output = gate.output(args.receipt)
                    draft = (
                        extract_text(WorkerReport.model_validate_json(output))
                        if output
                        else None
                    )
                if draft is None:
                    return _report_error(
                        "EXTRACTION_NOT_AVAILABLE",
                        "A current screened visual result is required.",
                    )
                print(draft.model_dump_json())
                return 0 if draft.status == ExtractionStatus.READY_FOR_REVIEW else 2
            else:
                processed = process_receipt(
                    gate, args.receipt, DockerProcess(args.docker_socket, args.image)
                )
                if processed is None:
                    return _report_error(
                        "RECEIPT_NOT_AVAILABLE",
                        "The receipt is not eligible for new processing.",
                    )
                receipt = processed
        except CapacityReached:
            return _report_error(
                "AUDIT_CAPACITY_REACHED", "The intake audit is at capacity."
            )
        except ValueError:
            return _report_error(
                "PILOT_CONFIG_INVALID", "Use a valid pilot configuration."
            )
        except KeyError:
            return _report_error(
                "RECEIPT_UNKNOWN", "The admission receipt was not found."
            )
        except StaleWork:
            return _report_error(
                "RECEIPT_STALE", "The active receipt revision changed."
            )
        except (OSError, sqlite3.Error):
            return _report_error(
                "ADMISSION_IO_FAILED", "Could not record the pilot intake decision."
            )
        print(receipt.model_dump_json())
        return SECURITY_EXIT_CODES[receipt.status]

    try:
        if not args.invoice.is_file():
            raise OSError("Not a regular file.")
        with args.invoice.open("rb") as stream:
            payload = stream.read(MAX_DOCUMENT_BYTES + 1)
    except OSError:
        return _report_error("READ_FAILED", "Could not read the selected invoice file.")
    if len(payload) > MAX_DOCUMENT_BYTES:
        return _report_error(
            "DOCUMENT_TOO_LARGE", "The selected file exceeds the intake limit."
        )

    try:
        master = (
            SupplierMaster.model_validate_json(args.supplier_master.read_bytes())
            if args.supplier_master is not None
            else None
        )
    except (OSError, ValidationError):
        return _report_error(
            "SUPPLIER_MASTER_INVALID", "Could not load a valid supplier master."
        )

    try:
        service = StructuredIntake(
            IntakeStore(args.store),
            JavaValidator(args.validators, timeout=args.validator_timeout),
            master,
        )
        result = service.ingest(payload, args.source)
    except (OSError, sqlite3.Error):
        return _report_error(
            "INTAKE_IO_FAILED", "Could not complete local intake storage."
        )
    print(result.model_dump_json())
    return EXIT_CODES[result.disposition]

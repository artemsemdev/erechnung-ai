"""Local pilot HTTP entry point and explicit operator account provisioning."""

import os
import stat
from getpass import getpass
from pathlib import Path
from secrets import token_hex

import uvicorn
from pydantic import Field

from ..bank import SupplierMaster
from ..models import Contract
from .admission import AdmissionGate, AdmissionPolicy
from .booking import BookingMapping
from .datev import DatevProfile
from .inference import UnixOllama
from .review import ReviewRepository, ReviewWorkflow
from .review_ui import ReviewConfig, ReviewUser, create_app


class Accounts(Contract):
    signing_key: str = Field(pattern=r"^[0-9a-f]{64}$")
    users: dict[str, ReviewUser] = Field(min_length=1, max_length=50)


def provision_accounts(destination: Path, reviewer: str, operator: str) -> None:
    if reviewer == operator:
        raise ValueError("Use distinct reviewer and security operator identities.")
    data = Accounts(
        signing_key=token_hex(32),
        users={
            reviewer: ReviewUser.from_password(
                getpass(f"Password for {reviewer}: "), "reviewer"
            ),
            operator: ReviewUser.from_password(
                getpass(f"Password for {operator}: "), "security"
            ),
        },
    )
    destination.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd = os.open(destination, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(data.model_dump_json())
        handle.write("\n")


def serve(
    store: Path,
    booking: Path,
    accounts_path: Path,
    master_path: Path | None,
    *,
    version: str,
    port: int,
    runtime: UnixOllama | None,
    datev_path: Path | None = None,
    unix_socket: Path | None = None,
) -> None:
    dsn = os.environ.get("ERECHNUNG_REVIEW_DSN")
    if not dsn:
        raise ValueError(
            "Set the local review database connection in ERECHNUNG_REVIEW_DSN."
        )
    if not 1 <= port <= 65535 or accounts_path.stat().st_mode & 0o077:
        raise ValueError("Use a valid port and a private accounts file.")
    accounts = Accounts.model_validate_json(accounts_path.read_bytes())
    mapping = BookingMapping.model_validate_json(booking.read_bytes())
    datev = (
        DatevProfile.model_validate_json(datev_path.read_bytes())
        if datev_path
        else None
    )

    def supplier_master() -> SupplierMaster | None:
        if master_path is None:
            return None
        try:
            return SupplierMaster.model_validate_json(master_path.read_bytes())
        except (OSError, ValueError):
            return None

    gate = AdmissionGate(store, AdmissionPolicy(version=version))
    repository, graph = ReviewRepository(dsn), ReviewWorkflow(dsn)
    repository.setup()
    graph.setup()
    app = create_app(
        gate,
        repository,
        graph,
        ReviewConfig(
            accounts.users,
            bytes.fromhex(accounts.signing_key),
            mapping,
            supplier_master,
            runtime,
            datev,
        ),
    )
    if unix_socket is not None:
        if not unix_socket.is_absolute() or unix_socket.parent.stat().st_mode & 0o077:
            raise ValueError("Use a socket in an absolute private directory.")
        if unix_socket.exists() and not stat.S_ISSOCK(unix_socket.lstat().st_mode):
            raise ValueError("The Unix socket path is occupied.")
        uvicorn.run(app, uds=str(unix_socket), proxy_headers=False, access_log=False)
    else:
        uvicorn.run(
            app, host="127.0.0.1", port=port, proxy_headers=False, access_log=False
        )

"""Exercise the full synthetic AP and recovery flow against an imported bundle."""

import argparse
import base64
import http.client
import json
import os
import platform
import re
import shutil
import socket
import subprocess
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter, sleep
from typing import Any
from urllib.parse import urlencode


class LocalHttp(http.client.HTTPConnection):
    def __init__(self, path: Path) -> None:
        super().__init__("localhost", timeout=30)
        self.path = path

    def connect(self) -> None:
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect(str(self.path))


def _command(
    *command: str, data: bytes | None = None, env: dict[str, str] | None = None
) -> bytes:
    return subprocess.run(
        command, input=data, stdout=subprocess.PIPE, timeout=360, check=True, env=env
    ).stdout


class Stack:
    def __init__(self, bundle: Path, state: Path, project: str) -> None:
        self.state = state
        self.command = (
            "docker",
            "compose",
            "--file",
            str(bundle / "compose.yml"),
            "--project-name",
            project,
        )
        self.env = dict(os.environ, PILOT_STATE=str(state))

    def run(self, *args: str, data: bytes | None = None) -> bytes:
        return _command(*self.command, *args, data=data, env=self.env)

    def operator(
        self, script: str, *args: str, service: str = "operator"
    ) -> dict[str, Any]:
        output = self.run(
            "run",
            "--no-deps",
            "--rm",
            "-T",
            "--entrypoint",
            "/app/.venv/bin/python",
            service,
            f"/opt/operations/{script}",
            *args,
        )
        result: dict[str, Any] = json.loads(output)
        return result

    def fixture(self, name: str, image: str) -> dict[str, Any]:
        return self.operator(
            "offline_operations.py",
            "fixture",
            "--fixture",
            name,
            "--worker-image",
            image,
            service="screening",
        )

    def sql(self, query: str) -> int:
        return int(
            self.run(
                "exec",
                "-T",
                "database",
                "psql",
                "-U",
                "erechnung",
                "-d",
                "erechnung",
                "-At",
                "-c",
                query,
            )
        )

    def request(
        self, path: str, fields: dict[str, str] | None = None
    ) -> tuple[int, bytes]:
        credentials = json.loads(
            (self.state / "config/fixture-login.json").read_bytes()
        )
        token = base64.b64encode(
            f"reviewer:{credentials['reviewer']}".encode()
        ).decode()
        connection = LocalHttp(self.state / "review.sock")
        try:
            connection.request(
                "POST" if fields is not None else "GET",
                path,
                urlencode(fields) if fields is not None else None,
                {
                    "Authorization": f"Basic {token}",
                    "Content-Type": "application/x-www-form-urlencoded",
                },
            )
            response = connection.getresponse()
            return response.status, response.read(4 * 1024 * 1024)
        finally:
            connection.close()

    def wait(self) -> None:
        for _attempt in range(30):
            try:
                status, _ = self.request("/")
                if status == 200:
                    return
            except OSError:
                pass
            sleep(1)
        raise ValueError("The restored authenticated queue is unavailable.")

    def submit(self, page: str, action: str, **fields: str) -> tuple[int, bytes]:
        status, content = self.request(page)
        assert status == 200
        form = re.search(
            rf'<form[^>]*action="{re.escape(action)}"[^>]*>(.*?)</form>',
            content.decode(),
            re.DOTALL,
        )
        assert form is not None, action
        token = re.search(r'name="csrf" value="([A-Za-z0-9._-]+)"', form[1])
        assert token is not None
        return self.request(action, {"csrf": token[1], **fields})


def _review(stack: Stack, receipt: str) -> bytes:
    detail = f"/belege/{receipt}"
    assert stack.submit("/", f"{detail}/start", generation="1")[0] == 303
    assert stack.request(f"{detail}/vorschau/1.png")[1].startswith(b"\x89PNG")
    assert (
        stack.submit(
            detail,
            f"{detail}/speichern",
            revision="1",
            invoice_id="SYN-M2-003",
            issue_date="2026-03-03",
            seller_name="Musterwerk Bürobedarf",
            seller_vat="DE000000001",
            buyer_name="Demo GmbH",
            net="138.00",
            tax="26.22",
            gross="164.22",
            rate="19",
            payment="58",
            iban="DE79000000001234567890",
            single_line="yes",
            reason="Werte aus dem freigegebenen Übungsbeleg geprüft",
        )[0]
        == 303
    )
    assert stack.submit(detail, f"{detail}/freigeben", revision="2")[0] == 303
    status, attachment = stack.submit(detail, f"{detail}/datev", revision="2")
    assert status == 200 and attachment.startswith(b'"EXTF";700;21;')
    return attachment


def _raw_probe(app: str, path: Path, name: str) -> dict[str, Any]:
    extra = (
        ("--tmpfs", "/probe:rw,size=1m,mode=0700,uid=10001,gid=10001")
        if name == "disk"
        else ()
    )
    value = _command(
        "docker",
        "run",
        "--pull=never",
        "--rm",
        "--network=none",
        "--read-only",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--tmpfs",
        "/tmp:rw,size=8m",
        *extra,
        "--entrypoint",
        "/app/.venv/bin/python",
        app,
        str(path),
        name,
    )
    result: dict[str, Any] = json.loads(value)
    return result


def rehearse(bundle: Path, state: Path, project: str, output: Path) -> None:
    manifest = json.loads((bundle / "manifest.json").read_bytes())
    version = manifest["version"]
    app = f"erechnung-app:{version}"
    worker = os.environ.get(
        "ERECHNUNG_REHEARSAL_WORKER", manifest["images"][f"erechnung-worker:{version}"]
    )
    original = Stack(bundle, state, project)
    original.wait()
    started = perf_counter()
    probe = Path("/opt/operations/offline_probes.py")
    isolation = _raw_probe(app, probe, "isolation")
    disk = _raw_probe(app, probe, "disk")
    wave = original.operator(probe.name, "burst", "--scratch", "/tmp")
    with TemporaryDirectory(prefix="erechnung-rehearsal-") as temporary:
        scratch = Path(temporary)
        stale = scratch / "stale"
        stale.mkdir()
        stale_signature = b"ErechnSyntheticFixture:0:*:4552454348554e554e475f4e4f4e4558495354454e545f434f4e54524f4c\n"
        (stale / "fixture.ndb").write_bytes(stale_signature)
        (stale / "snapshot.json").write_text(
            json.dumps(
                {
                    "revision": "rehearsal-expired",
                    "updated_at": 1,
                    "synthetic": True,
                    "files": {"fixture.ndb": sha256(stale_signature).hexdigest()},
                }
            )
        )
        stale_tag = f"erechnung-stale:{project}"
        try:
            _command(
                "docker",
                "build",
                "--pull=false",
                "--network=none",
                "--build-context",
                f"scanner={stale}",
                "--build-arg",
                f"WORKER_BASE=erechnung-worker:{version}",
                "--tag",
                stale_tag,
                "-f",
                str(bundle / "scanner.Dockerfile"),
                str(stale),
            )
            image = (
                _command("docker", "image", "inspect", "--format", "{{.Id}}", stale_tag)
                .decode()
                .strip()
            )
            old = original.fixture("structured", image)
            assert (old["status"], old["reason"]) == ("deferred", "SCANNER_STALE"), old
            structured = original.operator(
                "offline_operations.py",
                "retry-fixture",
                "--receipt",
                old["id"],
                "--worker-image",
                worker,
                service="screening",
            )
            assert (
                structured["status"] == "admitted"
                and structured["reason"] == "STRUCTURED_VALIDATED"
                and structured["generation"] == old["generation"] + 1
                and structured["sha256"] == old["sha256"]
            )
            print(
                "1. Structured KoSIT fixture admitted after scanner recovery.",
                flush=True,
            )
        finally:
            subprocess.run(
                ("docker", "image", "rm", stale_tag),
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
            )
        scan = original.fixture("scan", worker)
        pending = original.fixture("pending", worker)
        held = original.fixture("canary", worker)
        assert scan["status"] == pending["status"] == "admitted"
        assert (held["status"], held["reason"]) == ("quarantined", "SCREENING_HIT")
        model = original.operator(probe.name, "model", "--receipt", scan["id"])
        check_started = perf_counter()
        extf = _review(original, scan["id"])
        review_elapsed = perf_counter() - check_started
        print(
            "2. Synthetic scan previewed, corrected and approved in AP review.",
            flush=True,
        )
        print(
            "3. Approved EXTF generated through the authenticated endpoint.", flush=True
        )
        pending_page = f"/belege/{pending['id']}"
        assert original.submit("/", f"{pending_page}/start", generation="1")[0] == 303
        assert "In Prüfung".encode() in original.request(pending_page)[1]
        held_page = f"/belege/{held['id']}"
        assert original.request(f"{held_page}/vorschau/1.png")[0] in {403, 404, 409}
        assert (
            original.request(
                f"{held_page}/datev", {"revision": "1", "csrf": "fixture-invalid-token"}
            )[0]
            == 403
        )
        issued_started = perf_counter()
        issued = json.loads(
            original.run(
                "run",
                "--no-deps",
                "--rm",
                "-T",
                "operator",
                "issue-erp",
                "/opt/fixtures/m3/outbound.csv",
                "--erp-profile",
                "/opt/fixtures/m3/erp-profile.json",
                "--validators",
                "/opt/validators",
                "--outbound-store",
                "/state/outbound/state.db",
                "--output",
                "/state/outbound/issued",
            )
        )
        outbound_seconds = perf_counter() - issued_started
        assert len(issued["invoices"]) == 2 and all(
            item["validation"]["container_valid"] and item["validation"]["xml_valid"]
            for item in issued["invoices"]
        )
        print(
            "4. Two ERP fixtures issued as validated ZUGFeRD EN 16931 PDFs.", flush=True
        )
        checkpoint_count = original.sql("select count(*) from checkpoints")
        events_count = original.sql("select count(*) from invoice_review_events")
        assert checkpoint_count > 0 and events_count > 0
        original.run("stop", "review")
        dump = original.run(
            "exec", "-T", "database", "pg_dump", "-U", "erechnung", "-Fc", "erechnung"
        )
        restored_root = scratch / "restored"
        restored_root.mkdir(mode=0o700)
        for name in ("config", "pilot", "outbound"):
            shutil.copytree(state / name, restored_root / name)
        restored = Stack(bundle, restored_root, f"{project}-restore")
        try:
            restored.run("up", "-d", "--wait", "--wait-timeout", "65", "database")
            restored.run(
                "exec",
                "-T",
                "database",
                "pg_restore",
                "--exit-on-error",
                "-U",
                "erechnung",
                "-d",
                "erechnung",
                data=dump,
            )
            restored.run("up", "-d", "review")
            restored.wait()
            assert restored.sql("select count(*) from checkpoints") == checkpoint_count
            assert (
                restored.sql("select count(*) from invoice_review_events")
                == events_count
            )
            assert "In Prüfung".encode() in restored.request(pending_page)[1]
            for receipt in (structured, scan, pending, held):
                result = restored.operator(
                    probe.name, "original", "--receipt", receipt["id"]
                )
                assert result == {
                    "sha256": receipt["sha256"],
                    "status": receipt["status"],
                }
            assert restored.request(f"{held_page}/vorschau/1.png")[0] in {403, 404, 409}
            scan_page = f"/belege/{scan['id']}"
            status, replay = restored.submit(
                scan_page, f"{scan_page}/datev", revision="2"
            )
            assert (
                status == 200
                and replay == extf
                and restored.sql("select count(*) from pilot_datev_exports") == 1
            )
            for item in issued["invoices"]:
                assert (
                    sha256(
                        (
                            restored_root / "outbound/issued" / item["filename"]
                        ).read_bytes()
                    ).hexdigest()
                    == item["sha256"]
                )
            # Abort a candidate upgrade of the separate instance and return to the original checkpoint.
            restored.run("stop", "review")
            (restored_root / "config/datev.json").write_text("{}\n")
            restored.run("up", "-d", "review")
            for _attempt in range(12):
                if b"REVIEW_CONFIG_INVALID" in restored.run("logs", "review"):
                    break
                sleep(1)
            else:
                raise ValueError(
                    "The invalid candidate configuration was not rejected."
                )
            restored.run("stop", "review")
            original.run("up", "-d", "review")
            original.wait()
            assert "In Prüfung".encode() in original.request(pending_page)[1]
            assert original.sql("select count(*) from pilot_datev_exports") == 1
            print(
                "5. Restored state, original hashes and export replay verified.",
                flush=True,
            )
        finally:
            restored.run("down", "--volumes")
        record = {
            "schema_version": 1,
            "source_revision": manifest["source_revision"],
            "version": version,
            "platform": manifest["platform"],
            "host": platform.platform(),
            "images": manifest["images"],
            "active_worker_image": worker,
            "scanner": manifest["scanner"]["revision"],
            "isolation": isolation,
            "disk_full": disk,
            "synthetic_burst": wave,
            "model_outage": model,
            "scanner_recovery": {
                "deferred_reason": old["reason"],
                "admitted_reason": structured["reason"],
                "new_generation": structured["generation"],
            },
            "restore": {
                "checkpoint": "ap-demo-before-upgrade",
                "verified_originals": 4,
                "pending_reviews": 1,
                "quarantined": 1,
                "stored_graph_checkpoints": checkpoint_count,
                "decision_events": events_count,
                "extf_memberships_after_replay": 1,
                "stable_extf_sha256": sha256(extf).hexdigest(),
                "stable_outbound_pdfs": 2,
            },
            "rollback": "Returned to the original instance after rejecting changed candidate configuration",
            "scripted_review_seconds": round(review_elapsed, 3),
            "two_outbound_seconds": round(outbound_seconds, 3),
            "duration_seconds": round(perf_counter() - started, 3),
        }
        output.mkdir(parents=True, exist_ok=True)
        (output / "offline-rehearsal.json").write_text(
            json.dumps(record, sort_keys=True, indent=2) + "\n"
        )
        (output / "synthetic-extf.csv").write_bytes(extf)
        for item in issued["invoices"]:
            shutil.copyfile(
                state / "outbound/issued" / item["filename"], output / item["filename"]
            )
        print(json.dumps(record, sort_keys=True))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    parser.add_argument("state", type=Path)
    parser.add_argument("project")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    rehearse(args.bundle, args.state, args.project, args.output)


if __name__ == "__main__":
    main()

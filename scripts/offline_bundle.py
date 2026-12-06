"""Seal or verify a versioned offline bundle with the host's standard Python."""

import argparse
import json
import re
from hashlib import file_digest
from pathlib import Path
from typing import Any


def digest(path: Path) -> str:
    with path.open("rb") as handle:
        return file_digest(handle, "sha256").hexdigest()


def _files(directory: Path) -> tuple[Path, ...]:
    paths = sorted(directory.iterdir())
    if any(path.is_symlink() or not path.is_file() for path in paths):
        raise ValueError("An offline bundle contains only regular top-level files.")
    return tuple(
        path for path in paths if path.name not in {"manifest.json", "SHA256SUMS"}
    )


def _metadata(data: dict[str, Any]) -> None:
    if data["schema_version"] != 1 or not re.fullmatch(
        r"v[0-9]+\.[0-9]+\.[0-9]+(?:-[A-Za-z0-9.-]+)?", data["version"]
    ):
        raise ValueError("Invalid bundle version.")
    if not re.fullmatch(r"[0-9a-f]{40}", data["source_revision"]) or data[
        "platform"
    ] not in {"linux/amd64", "linux/arm64"}:
        raise ValueError("Invalid source or platform.")
    expected = {
        f"erechnung-{name}:{data['version']}" for name in ("app", "worker", "postgres")
    }
    if data["images"].keys() != expected or any(
        not re.fullmatch(r"sha256:[0-9a-f]{64}", value)
        for value in data["images"].values()
    ):
        raise ValueError("The named OCI images require full local image digests.")
    if (
        not re.fullmatch(r"[A-Za-z0-9._-]{1,96}", data["scanner"]["revision"])
        or type(data["scanner"]["synthetic"]) is not bool
    ):
        raise ValueError("Invalid scanner snapshot record.")


def seal(directory: Path, metadata: Path) -> None:
    data = json.loads(metadata.read_bytes())
    _metadata(data)
    files = _files(directory)
    if not {"compose.yml", "images.tar.gz"} <= {path.name for path in files}:
        raise ValueError("The bundle requires an image archive and a Compose file.")
    data["files"] = {
        path.name: {"sha256": digest(path), "bytes": path.stat().st_size}
        for path in files
    }
    manifest = directory / "manifest.json"
    manifest.write_text(
        json.dumps(data, sort_keys=True, indent=2) + "\n", encoding="utf-8"
    )
    sums = {
        **{name: value["sha256"] for name, value in data["files"].items()},
        "manifest.json": digest(manifest),
    }
    (directory / "SHA256SUMS").write_text(
        "".join(f"{checksum}  {name}\n" for name, checksum in sorted(sums.items())),
        encoding="utf-8",
    )


def verify(directory: Path) -> dict[str, Any]:
    manifest = directory / "manifest.json"
    names = {path.name for path in _files(directory)}
    data: dict[str, Any] = json.loads(manifest.read_bytes())
    _metadata(data)
    if data["files"].keys() != names:
        raise ValueError("The bundle file list differs from the manifest.")
    for name in sorted(names):
        path = directory / name
        expected = data["files"][name]
        if (
            path.stat().st_size != expected["bytes"]
            or digest(path) != expected["sha256"]
        ):
            raise ValueError(f"Checksum mismatch: {name}")
    sums = {
        **{name: entry["sha256"] for name, entry in data["files"].items()},
        "manifest.json": digest(manifest),
    }
    expected_lines = [f"{checksum}  {name}" for name, checksum in sorted(sums.items())]
    if (directory / "SHA256SUMS").read_text(
        encoding="utf-8"
    ).splitlines() != expected_lines:
        raise ValueError("The checksum index differs from the verified manifest.")
    return data


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("seal", "verify"))
    parser.add_argument("directory", type=Path)
    parser.add_argument("--metadata", type=Path)
    args = parser.parse_args()
    try:
        if args.action == "seal":
            if args.metadata is None:
                raise ValueError("Seal needs build metadata.")
            seal(args.directory, args.metadata)
        else:
            data = verify(args.directory)
            print(
                f"Verified {data['version']} ({data['source_revision']}) on {data['platform']}."
            )
    except (OSError, KeyError, TypeError, ValueError) as error:
        raise SystemExit(str(error)) from None


if __name__ == "__main__":
    main()

"""Prepare a harmless ClamAV test snapshot for public synthetic fixtures only."""

import argparse
import json
from hashlib import sha256
from pathlib import Path
from time import time

MARKER = b"ERECHNUNG_SYNTHETIC_SCREENING_CANARY_2026"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    entry = f"Erechnung.Test.Canary:0:*:{MARKER.hex()}\n".encode("ascii")
    (args.output / "canary.ndb").write_bytes(entry)
    manifest = {
        "revision": "synthetic-canary-v1",
        "updated_at": int(time()),
        "synthetic": True,
        "files": {"canary.ndb": sha256(entry).hexdigest()},
    }
    (args.output / "snapshot.json").write_text(json.dumps(manifest), encoding="utf-8")


if __name__ == "__main__":
    main()

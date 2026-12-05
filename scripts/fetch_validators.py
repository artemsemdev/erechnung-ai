"""Provision the exact KoSIT and Mustang assets used by structured intake."""

import argparse
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlopen
from zipfile import ZipFile

from erechnung_ai.validators import (
    KOSIT_CONFIG,
    KOSIT_JAR,
    MUSTANG_JAR,
    ValidatorArtifact,
    kosit_config_matches,
)

DEFAULT_DIRECTORY = Path(".local/validators")


def install_artifact(artifact: ValidatorArtifact, directory: Path) -> Path:
    destination = directory / artifact.filename
    if destination.exists():
        if not artifact.matches(destination):
            raise ValueError(f"{destination} does not match the pinned artifact.")
        return destination

    with TemporaryDirectory(prefix="download-", dir=directory) as work:
        candidate = Path(work) / artifact.filename
        remaining = artifact.size
        with (
            urlopen(artifact.url, timeout=30) as response,
            candidate.open("wb") as stream,
        ):
            while remaining:
                chunk = response.read(min(remaining, 64 * 1024))
                if not chunk:
                    break
                stream.write(chunk)
                remaining -= len(chunk)
            if remaining or response.read(1):
                raise ValueError(
                    f"{artifact.filename} download size differs from the pinned release."
                )

        if not artifact.matches(candidate):
            raise ValueError(
                f"{artifact.filename} download failed SHA-256 verification."
            )
        os.replace(candidate, destination)
    return destination


def install_kosit_rules(archive: Path, directory: Path) -> None:
    target = directory / "kosit"
    if target.exists():
        if not kosit_config_matches(target):
            raise ValueError(f"{target} does not match the pinned configuration.")
        return

    with TemporaryDirectory(prefix="extract-", dir=directory) as work:
        candidate = Path(work) / "kosit"
        with ZipFile(archive) as source:
            # install_artifact has already verified the full upstream ZIP digest.
            source.extractall(candidate)
        if not kosit_config_matches(candidate):
            raise ValueError("Extracted KoSIT rules failed verification.")
        try:
            candidate.rename(target)
        except OSError:
            # Another setup can finish first with the same verified tree.
            if not kosit_config_matches(target):
                raise


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=DEFAULT_DIRECTORY)
    args = parser.parse_args()
    directory = args.directory.resolve()
    try:
        directory.mkdir(parents=True, exist_ok=True)
        for artifact in (KOSIT_JAR, MUSTANG_JAR):
            install_artifact(artifact, directory)
        install_kosit_rules(install_artifact(KOSIT_CONFIG, directory), directory)
    except (OSError, ValueError) as error:
        parser.exit(1, f"Validator setup failed: {error}\n")
    print(f"Verified the pinned validator artifacts in {directory}")


if __name__ == "__main__":
    main()

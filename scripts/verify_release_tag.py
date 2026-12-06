"""Verify tag provenance and project version before building a publishable bundle."""

import argparse
import json
import re
import subprocess
import tomllib
from pathlib import Path


def _git(*arguments: str) -> str:
    return subprocess.check_output(
        ("git", *arguments), text=True, stderr=subprocess.DEVNULL
    ).strip()


def verify(tag: str, main: str) -> str:
    if not re.fullmatch(
        r"v(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)", tag
    ):
        raise ValueError("Publication needs a stable vX.Y.Z tag.")
    ref = f"refs/tags/{tag}"
    if _git("cat-file", "-t", ref) != "tag":
        raise ValueError("Publication needs an annotated maintainer tag.")
    source = _git("rev-parse", f"{ref}^{{commit}}")
    if source != _git("rev-parse", "HEAD"):
        raise ValueError("Checkout must be the exact tagged commit.")
    if subprocess.run(
        ("git", "merge-base", "--is-ancestor", source, main), check=False
    ).returncode:
        raise ValueError(
            "The tagged commit must be in the history of the release reference."
        )
    package = tomllib.loads(Path("pyproject.toml").read_text(encoding="utf-8"))[
        "project"
    ]["version"]
    manifest = json.loads(
        Path(".release-please-manifest.json").read_text(encoding="utf-8")
    )["."]
    if package != tag[1:] or manifest != tag[1:]:
        raise ValueError("Tag, package version and release manifest must agree.")
    tagger = _git("for-each-ref", "--format=%(taggername) %(taggeremail)", ref)
    if not tagger:
        raise ValueError("A maintainer identity is required on the tag.")
    return source


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tag")
    parser.add_argument("--main", default="refs/remotes/origin/main")
    args = parser.parse_args()
    try:
        print(verify(args.tag, args.main))
    except (ValueError, KeyError, OSError, subprocess.SubprocessError) as error:
        raise SystemExit(str(error)) from None


if __name__ == "__main__":
    main()

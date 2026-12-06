import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VERIFY = ROOT / "scripts/verify_release_tag.py"


def test_release_tag_requires_annotation_and_matching_source_version(
    tmp_path: Path,
) -> None:
    # A commit hook can export the parent repository's index and worktree.
    repo_variables = subprocess.check_output(
        ["git", "rev-parse", "--local-env-vars"], text=True
    ).splitlines()
    environment = os.environ.copy()
    for key in repo_variables:
        environment.pop(key, None)

    def git(*args: str) -> None:
        subprocess.run(
            [
                "git",
                "-c",
                "user.name=Fixture Maintainer",
                "-c",
                "user.email=fixture@example.invalid",
                *args,
            ],
            cwd=tmp_path,
            env=environment,
            check=True,
            capture_output=True,
        )

    git("init", "--initial-branch=main")
    (tmp_path / "pyproject.toml").write_text('[project]\nversion = "0.1.0"\n')
    (tmp_path / ".release-please-manifest.json").write_text('{".":"0.1.0"}')
    git("add", ".")
    git("commit", "-m", "chore: prepare synthetic release")
    git("tag", "-a", "v0.1.0", "-m", "Fixture release")
    git("tag", "v0.1.1")
    subprocess.run(
        [sys.executable, VERIFY, "v0.1.0", "--main", "refs/heads/main"],
        cwd=tmp_path,
        env=environment,
        check=True,
    )
    lightweight = subprocess.run(
        [sys.executable, VERIFY, "v0.1.1", "--main", "refs/heads/main"],
        cwd=tmp_path,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )
    assert lightweight.returncode and "annotated" in lightweight.stderr

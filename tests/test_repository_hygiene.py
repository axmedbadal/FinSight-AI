"""Repository hygiene checks for an open-source release.

These tests inspect the *tracked* file set, not the working tree, so local
runtime artefacts do not create false positives.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _git_ls_files() -> list[str]:
    proc = subprocess.run(
        ["git", "ls-files"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        return []
    return [line.strip().replace("\\", "/") for line in proc.stdout.splitlines() if line.strip()]


TRACKED = _git_ls_files()


def test_git_file_list_available():
    assert TRACKED, "git ls-files returned nothing; cannot run hygiene checks"


def test_env_file_not_tracked():
    assert ".env" not in TRACKED, ".env must never be committed"


def test_no_tracked_runtime_artifacts():
    forbidden = re.compile(
        r"(^|/)(logs?)/|\.log$|(^|/)test_results/|"
        r"dashboard_(stdout|stderr)\.log$|startup_log\.txt$|"
        r"alerts_output\.json$|signal_pipeline_results\.json$|"
        r"benchmark_results\.json$"
    )
    offenders = [path for path in TRACKED if forbidden.search(path)]
    assert not offenders, f"runtime artefacts should not be tracked: {offenders[:10]}"


def test_no_tracked_database_or_model_binaries():
    forbidden_suffixes = (".db", ".db-wal", ".db-shm", ".sqlite", ".pth", ".pkl")
    offenders = [path for path in TRACKED if path.endswith(forbidden_suffixes)]
    assert not offenders, f"database/model binaries should not be tracked: {offenders[:10]}"


def test_env_example_contains_placeholders_only():
    example = ROOT / ".env.example"
    assert example.exists(), ".env.example must document required variables"
    values = {}
    for raw in example.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip()

    placeholder_markers = ("change_me", "your_", "_here", "example", "test")
    suspicious = {
        key: value
        for key, value in values.items()
        if value
        and not any(marker in value.lower() for marker in placeholder_markers)
        and key not in {"LOG_LEVEL"}
    }
    assert not suspicious, f"non-placeholder values in .env.example: {sorted(suspicious)}"


def test_license_present():
    license_file = ROOT / "LICENSE"
    assert license_file.exists()
    assert "MIT License" in license_file.read_text(encoding="utf-8")


def test_readme_has_required_sections():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for heading in ("Quick start", "Configuration", "Testing", "Contributing", "License", "Disclaimer"):
        assert heading.lower() in readme.lower(), f"README.md missing section: {heading}"


def test_docker_compose_does_not_hardcode_password():
    compose = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    assert "POSTGRES_PASSWORD:" in compose
    assert "${DB_PASSWORD" in compose, "database password must come from the environment"


def test_gitignore_covers_secrets_and_runtime_data():
    ignore = (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    entries = {line.strip() for line in ignore if line.strip() and not line.strip().startswith("#")}
    for required in (".env", "data/", "logs/", "models/", "tests/test_results/"):
        assert required in entries, f".gitignore should ignore {required}"

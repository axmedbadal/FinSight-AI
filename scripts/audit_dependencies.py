#!/usr/bin/env python3
"""Dependency security audit gate for FinSight AI.

Runs ``pip-audit`` against the canonical requirement files and fails only when
a vulnerability has a *released* fix on PyPI. Advisories whose patched version
has not been published yet are reported but do not fail the build, because
there is nothing a maintainer can install today.

Usage::

    python scripts/audit_dependencies.py
    python scripts/audit_dependencies.py -r requirements.txt -r requirements-dev.txt
    python scripts/audit_dependencies.py --json report.json --strict

Exit codes:
    0  no actionable (installable) fixes outstanding
    1  at least one vulnerability has a released fix that is not installed
    2  the audit could not be executed
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import urllib.error
import urllib.request
from functools import lru_cache
from pathlib import Path

try:
    from packaging.specifiers import InvalidSpecifier, SpecifierSet
    from packaging.version import Version
except ImportError:  # pragma: no cover - packaging ships with pip/pytest
    SpecifierSet = None  # type: ignore[assignment]
    Version = None  # type: ignore[assignment]
    InvalidSpecifier = ValueError  # type: ignore[assignment,misc]

PYPI_JSON = "https://pypi.org/pypi/{name}/json"
RUNNING_PYTHON = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"


def _parse_version(value: str) -> tuple[int, ...]:
    """Best-effort numeric version key; non-numeric suffixes are ignored."""
    parts: list[int] = []
    for token in value.replace("-", ".").replace("_", ".").split("."):
        digits = "".join(ch for ch in token if ch.isdigit())
        if digits:
            parts.append(int(digits))
        else:
            break
    return tuple(parts)


def _version_lt(left: str, right: str) -> bool:
    return _parse_version(left) < _parse_version(right)


@lru_cache(maxsize=256)
def _released_versions(package: str) -> dict[str, str | None]:
    """Map published version -> ``Requires-Python`` for that release.

    Returns an empty mapping when PyPI cannot be reached. Versions are keyed by
    their published spelling so callers can echo them back verbatim.
    """
    try:
        with urllib.request.urlopen(PYPI_JSON.format(name=package), timeout=20) as resp:
            payload = json.load(resp)
    except (urllib.error.URLError, TimeoutError, ValueError, OSError):
        return {}

    mapping: dict[str, str | None] = {}
    for version, files in payload.get("releases", {}).items():
        if not files:
            # Fully yanked/removed release.
            continue
        requires = next((f.get("requires_python") for f in files if f.get("requires_python")), None)
        mapping[version] = requires
    return mapping


def _python_compatible(requires_python: str | None, python_version: str) -> bool:
    """True when the release supports the running interpreter."""
    if not requires_python or SpecifierSet is None or Version is None:
        return True
    try:
        return Version(python_version) in SpecifierSet(requires_python)
    except (InvalidSpecifier, ValueError):
        return True


def _is_installable(package: str, version: str, python_version: str = RUNNING_PYTHON) -> tuple[bool, str | None]:
    """Return (is_installable, requires_python) for a specific release."""
    released = _released_versions(package)
    if not released:
        # Offline or unfamiliar package: trust the advisory rather than silently
        # dropping a real fix.
        return True, None
    if version in released:
        requires = released[version]
        return _python_compatible(requires, python_version), requires
    # Normalise things like "2.7.1rc1" against published "2.7.1".
    key = _parse_version(version)
    for published, requires in released.items():
        if _parse_version(published) == key:
            return _python_compatible(requires, python_version), requires
    return False, None


def run_pip_audit(requirements: list[str], attempts: int = 3) -> dict:
    cmd = [sys.executable, "-m", "pip_audit", "--format", "json", "--progress-spinner", "off"]
    for req in requirements:
        cmd += ["-r", req]

    last_error = ""
    for attempt in range(1, attempts + 1):
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=1800)
        # pip-audit exits 1 when it finds vulnerabilities; that is expected.
        if proc.returncode not in (0, 1):
            last_error = f"exit code {proc.returncode}: {proc.stderr[-2000:]}"
        else:
            output = proc.stdout.strip()
            if output:
                try:
                    return json.loads(output)
                except json.JSONDecodeError as exc:
                    last_error = f"invalid JSON ({exc}): {output[:500]}"
            else:
                last_error = f"no JSON output: {proc.stderr[-2000:]}"
        if attempt < attempts:
            print(f"pip-audit attempt {attempt} failed; retrying…", file=sys.stderr)
    raise RuntimeError(f"pip-audit failed after {attempts} attempts — {last_error}")


def analyse(report: dict, python_version: str = RUNNING_PYTHON) -> tuple[list[dict], list[dict]]:
    """Split advisories into actionable fixes and blocked/no-fix advisories.

    A fix is actionable only when a patched release exists on PyPI *and* that
    release supports the interpreter running the audit. Advisories whose only
    patches require a newer Python are reported separately instead of turning
    CI red for a version we cannot install.
    """
    actionable: list[dict] = []
    blocked: list[dict] = []
    for dep in report.get("dependencies", []):
        name = dep.get("name", "?")
        installed = dep.get("version", "?")
        for vuln in dep.get("vulns", []):
            fix_versions = [v for v in (vuln.get("fix_versions") or []) if v]
            usable: list[str] = []
            incompatible: list[tuple[str, str | None]] = []
            for version in fix_versions:
                ok, requires = _is_installable(name, version, python_version)
                if ok:
                    usable.append(version)
                else:
                    incompatible.append((version, requires))

            record = {
                "package": name,
                "installed": installed,
                "id": vuln.get("id", "?"),
                "fix_versions": fix_versions,
                "description": (vuln.get("description") or "").strip().splitlines()[:1],
            }
            if usable:
                fix = max(usable, key=_parse_version)
                record["usable_fix"] = fix
                if _version_lt(installed, fix):
                    actionable.append(record)
            else:
                record["usable_fix"] = None
                if fix_versions:
                    record["reason"] = (
                        "patched release requires a newer Python "
                        f"({', '.join(sorted({r for _, r in incompatible if r}))})"
                    )
                else:
                    record["reason"] = "no patched release published"
                blocked.append(record)
    return actionable, blocked


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "-r",
        "--requirement",
        action="append",
        default=None,
        help="Requirement file (repeatable, default: requirements.txt)",
    )
    parser.add_argument("--json", metavar="PATH", help="Write the raw pip-audit JSON here")
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Also fail on advisories that have no released fix",
    )
    args = parser.parse_args(argv)

    requirements = args.requirement or ["requirements.txt"]
    missing = [r for r in requirements if not Path(r).exists()]
    if missing:
        print(f"error: requirement file(s) not found: {', '.join(missing)}", file=sys.stderr)
        return 2

    try:
        report = run_pip_audit(requirements)
    except Exception as exc:  # noqa: BLE001 - surface a clean CI failure
        print(f"error: could not run pip-audit: {exc}", file=sys.stderr)
        return 2

    if args.json:
        Path(args.json).write_text(json.dumps(report, indent=2), encoding="utf-8")

    actionable, blocked = analyse(report)

    if actionable:
        print("Actionable dependency vulnerabilities (a patched release exists):")
        for item in actionable:
            print(
                f"  {item['package']} {item['installed']} -> {item['usable_fix']}  "
                f"[{item['id']}]"
            )
    else:
        print("No actionable dependency vulnerabilities: every advisory is either "
              "fixed in the pinned versions or blocked (see below).")

    if blocked:
        print(f"\nNon-actionable advisories on Python {RUNNING_PYTHON} (tracked):")
        for item in blocked:
            fixes = ",".join(item["fix_versions"]) or "none"
            print(
                f"  {item['package']} {item['installed']}  [{item['id']}] "
                f"fix={fixes} — {item['reason']}"
            )

    if actionable or (args.strict and blocked):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

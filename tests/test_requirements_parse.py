"""Static checks on the dependency manifests.

These tests do not install anything. They guard the invariants that keep the
dependency story honest: one canonical manifest, secure minimum versions, and
nested files that are genuine shims rather than drifting duplicates.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from packaging.requirements import Requirement

ROOT = Path(__file__).resolve().parent.parent


def _parse_requirements(path: Path) -> list[Requirement]:
    requirements: list[Requirement] = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line or line.startswith(("-r ", "-c ", "--")):
            continue
        requirements.append(Requirement(line))
    return requirements


def _selected_requirements(
    requirements: list[Requirement], python_version: str
) -> list[Requirement]:
    """Evaluate environment markers for a concrete Python version."""
    from packaging.markers import default_environment

    major_minor = ".".join(python_version.split(".")[:2])
    environment = default_environment()
    environment.update(
        python_version=major_minor,
        python_full_version=python_version,
    )
    return [
        req
        for req in requirements
        if req.marker is None or req.marker.evaluate(environment)
    ]


def _by_name(requirements: list[Requirement]) -> dict[str, Requirement]:
    return {req.name.lower(): req for req in requirements}


def test_runtime_requirements_parse():
    parsed = _parse_requirements(ROOT / "requirements.txt")
    assert parsed, "requirements.txt should contain packages"


def test_dev_requirements_parse():
    parsed = _parse_requirements(ROOT / "requirements-dev.txt")
    assert parsed, "requirements-dev.txt should contain packages"


@pytest.mark.parametrize("python_version", ["3.10.7", "3.11.4", "3.11.9", "3.12.9"])
def test_markers_select_one_spec_per_package(python_version: str):
    selected = _selected_requirements(
        _parse_requirements(ROOT / "requirements.txt"), python_version
    )
    names = [req.name.lower() for req in selected]
    duplicates = sorted({name for name in names if names.count(name) > 1})
    assert not duplicates, (
        f"overlapping markers select duplicate requirements on Python "
        f"{python_version}: {duplicates}"
    )


def test_pandas_3_is_not_selected_on_python_310():
    from packaging.version import Version

    reql = _by_name(
        _selected_requirements(
            _parse_requirements(ROOT / "requirements.txt"), "3.10.7"
        )
    )
    pandas_req = reql["pandas"]
    assert Version("2.3.0") in pandas_req.specifier
    assert Version("3.0.0") not in pandas_req.specifier
    assert Version("3.1.2") not in pandas_req.specifier
    numpy_req = reql["numpy"]
    assert Version("2.4.6") not in numpy_req.specifier


def test_reviewed_pandas_3_available_on_python_311():
    from packaging.version import Version

    reql = _by_name(
        _selected_requirements(
            _parse_requirements(ROOT / "requirements.txt"), "3.11.9"
        )
    )
    assert Version("3.1.2") in reql["pandas"].specifier
    assert Version("2.4.6") in reql["numpy"].specifier


def test_patched_soupsieve_floor_selected_on_311_and_fails_closed_below_3115():
    """PEP 508 python_version is only major.minor; patch gating needs full version.

    soupsieve 4.x requires Python >=3.11.5. Selecting the patched floor on all
    Python >=3.11 deliberately makes resolution fail on 3.11.0-3.11.4 instead
    of allowing pip to fall back to the vulnerable soupsieve 3.0.1 release.
    """
    from packaging.version import Version

    parsed = _parse_requirements(ROOT / "requirements.txt")
    floor = _by_name(parsed)["soupsieve"]
    assert Version("4.1.4") in floor.specifier
    assert floor.marker is not None
    assert "python_full_version" in str(floor.marker)
    assert "python_version" not in str(floor.marker)

    def selected(python_version: str) -> dict[str, Requirement]:
        return _by_name(_selected_requirements(parsed, python_version))

    assert "soupsieve" not in selected("3.10.7")
    for python_version in ("3.11.0", "3.11.4", "3.11.5", "3.11.9", "3.12.9"):
        req = selected(python_version)["soupsieve"]
        assert req.marker is not None and req.marker.evaluate(
            {
                "python_version": ".".join(python_version.split(".")[:2]),
                "python_full_version": python_version,
            }
        )
        assert Version("4.1.4") in req.specifier
        assert Version("3.0.1") not in req.specifier


SECURITY_FLOORS = {
    "torch": "2.13.0",
    "transformers": "5.10.0",
    "flask": "3.1.3",
    "flask-cors": "6.0.0",
    "requests": "2.33.0",
    "python-dotenv": "1.2.2",
    "scikit-learn": "1.5.0",
    "pydantic": "2.4.0",
}


@pytest.mark.parametrize("package,floor", sorted(SECURITY_FLOORS.items()))
def test_runtime_security_floor(package: str, floor: str):
    req = _by_name(_parse_requirements(ROOT / "requirements.txt")).get(package)
    assert req is not None, f"{package} must be a declared runtime dependency"
    lower_bounds = {
        spec.version
        for spec in req.specifier
        if spec.operator in (">=", "==", "~=")
    }
    assert lower_bounds, f"{package} needs an explicit minimum version"
    # All declared lower bounds must be at or above the patched version. Compare
    # numerically so 3.10 vs 3.9 is ordered correctly.
    def key(value: str) -> tuple[int, ...]:
        parts: list[int] = []
        for token in value.replace("-", ".").split("."):
            digits = "".join(ch for ch in token if ch.isdigit())
            if not digits:
                break
            parts.append(int(digits))
        return tuple(parts)

    assert all(key(bound) >= key(floor) for bound in lower_bounds), (
        f"{package} lower bound {sorted(lower_bounds)} is below security floor {floor}"
    )


def test_unused_heavy_packages_removed():
    names = {req.name.lower() for req in _parse_requirements(ROOT / "requirements.txt")}
    assert "torchvision" not in names, "torchvision is unused and pulls a large CUDA surface"
    assert "torchtext" not in names, "torchtext is deprecated and unused"
    assert "lightgbm" not in names, (
        "lightgbm has no tracked import/runtime usage and carried a no-fix advisory "
        "(CVE-2026-92786)"
    )


@pytest.mark.parametrize(
    "shim",
    [
        "finsight_ai/requirements.txt",
        "monitoring_system/requirements.txt",
        "tests/requirements.txt",
        "adaptive_retraining_requirements.txt",
        "backtester_requirements.txt",
        "news_analyzer_requirements.txt",
    ],
)
def test_nested_requirements_are_shims(shim: str):
    path = ROOT / shim
    assert path.exists(), f"{shim} should exist for backward compatibility"
    lines = [
        line.split("#", 1)[0].strip()
        for line in path.read_text(encoding="utf-8").splitlines()
    ]
    content = [line for line in lines if line]
    assert content, f"{shim} is empty"
    assert all(line.startswith("-r ") for line in content), (
        f"{shim} must only reference the canonical requirements, found: {content}"
    )

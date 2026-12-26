"""Every install must give the same versions."""

import re
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[2]


def _lines(name: str) -> list[str]:
    lines = [line.split("#")[0].split(";")[0].strip() for line in (BACKEND / name).read_text("utf-8").splitlines()]
    return [line for line in lines if line]


def _pins(name: str) -> dict[str, str]:
    pins = [re.fullmatch(r"([\w.-]+)(?:\[.*\])?==([\w.]+)", line) for line in _lines(name) if not line.startswith("-")]
    assert all(pins), f"{name} has a version that is not fixed"
    return {re.sub(r"[-_.]+", "-", pin[1].lower()): pin[2] for pin in pins}


def test_direct_and_indirect_packages_have_fixed_versions():
    assert "-c constraints.txt" in _lines("requirements.txt")
    direct, everything = _pins("requirements.txt"), _pins("constraints.txt")
    assert direct.items() <= everything.items()


def test_the_database_works_on_apple_computers():
    # `greenlet` is only installed there when the asyncio extra is asked for
    assert any(line.startswith("sqlalchemy[asyncio]==") for line in _lines("requirements.txt"))
    assert "greenlet" in _pins("constraints.txt")


def test_the_docker_image_gets_the_list_too():
    dockerfile = (BACKEND / "Dockerfile").read_text("utf-8")
    before_install = dockerfile.split("RUN pip install")[0]
    assert re.search(r"^COPY .*constraints\.txt", before_install, re.M)

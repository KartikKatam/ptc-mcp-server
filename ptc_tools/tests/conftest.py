"""Shared fixtures for ptc_tools tests."""

from __future__ import annotations

import os
from pathlib import Path

import pytest


@pytest.fixture
def sample_project() -> str:
    """Return absolute path to the sample project fixture."""
    return str(Path(__file__).parent / "fixtures" / "sample_project")


@pytest.fixture
def pipeline_file(sample_project: str) -> str:
    """Return absolute path to core/pipeline.py fixture."""
    return os.path.join(sample_project, "core", "pipeline.py")


@pytest.fixture
def config_file(sample_project: str) -> str:
    """Return absolute path to core/config.py fixture."""
    return os.path.join(sample_project, "core", "config.py")


@pytest.fixture
def helpers_file(sample_project: str) -> str:
    """Return absolute path to utils/helpers.py fixture."""
    return os.path.join(sample_project, "utils", "helpers.py")


@pytest.fixture
def errors_file(sample_project: str) -> str:
    """Return absolute path to core/errors.py fixture."""
    return os.path.join(sample_project, "core", "errors.py")

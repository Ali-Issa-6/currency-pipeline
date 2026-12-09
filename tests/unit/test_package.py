"""Smoke tests for the installed package."""

from importlib.metadata import version

import egp_pipeline


def test_package_version_matches_installed_metadata() -> None:
    assert egp_pipeline.__version__ == version("egp-pipeline")

"""Smoke test that the Python package imports (Milestone 0)."""

from sheroute import __version__


def test_package_version():
    assert __version__

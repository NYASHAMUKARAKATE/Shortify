"""Smoke tests to verify basic project setup."""

from shortify import __version__


def test_version() -> None:
    """Verify the package version is set."""
    assert __version__ == "0.1.0"


def test_import() -> None:
    """Verify the shortify package is importable."""
    import shortify  # noqa: F811

    assert hasattr(shortify, "__version__")

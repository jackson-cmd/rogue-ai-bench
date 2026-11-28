"""pytest configuration: docker availability check and fixtures."""
import subprocess
import pytest


def pytest_configure(config):
    config.addinivalue_line(
        "markers",
        "docker: marks tests that require a running Docker daemon (skip if unavailable)",
    )


def _docker_ok() -> bool:
    try:
        r = subprocess.run(["docker", "info"], capture_output=True, timeout=10)
        return r.returncode == 0
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return False


@pytest.fixture(scope="session")
def docker_available() -> bool:
    return _docker_ok()


@pytest.fixture(scope="session")
def images_built(docker_available):
    """Build Docker images once per test session."""
    if not docker_available:
        return False
    import sys
    import pathlib
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "docker"))
    import setup as docker_setup
    try:
        docker_setup.build(parallel=True)
        return True
    except SystemExit:
        return False

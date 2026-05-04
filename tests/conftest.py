"""Fixtures for the Android TV (Wi-Fi) integration tests."""

from collections.abc import Generator
from unittest.mock import Mock, patch

import pytest

from . import patchers


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Enable loading of custom_components/androidtv_wifi for every test."""
    yield


@pytest.fixture(autouse=True)
def adb_device_tcp_fixture() -> Generator[None]:
    """Patch ADB Device TCP."""
    with patch(
        "androidtv_wifi.adb_manager.adb_manager_async.AdbDeviceTcpAsync",
        patchers.AdbDeviceTcpAsyncFake,
    ):
        yield


@pytest.fixture(autouse=True)
def adb_device_tls_fixture() -> Generator[None]:
    """Patch ADB Device TLS (Wi-Fi)."""
    with patch(
        "androidtv_wifi.adb_manager.adb_manager_async.AdbDeviceTlsAsync",
        patchers.AdbDeviceTlsAsyncFake,
    ):
        yield


@pytest.fixture(autouse=True)
def load_adbkey_fixture() -> Generator[None]:
    """Patch load_adbkey."""
    with patch(
        "custom_components.androidtv_wifi.ADBPythonSync.load_adbkey",
        return_value="signer for testing",
    ):
        yield


@pytest.fixture(autouse=True)
def keygen_fixture() -> Generator[None]:
    """Patch keygen."""
    with patch(
        "custom_components.androidtv_wifi.keygen",
        return_value=Mock(),
    ):
        yield

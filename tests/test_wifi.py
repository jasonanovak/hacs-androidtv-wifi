"""Tests for the new Wi-Fi (TLS) behavior added by androidtv_wifi."""

from collections import namedtuple
from unittest.mock import AsyncMock, patch

import pytest

from custom_components.androidtv_wifi.const import (
    CONF_CONNECTION_TYPE,
    CONF_PAIRING_CODE,
    CONF_PAIRING_PORT,
    CONN_TYPE_TLS,
    DOMAIN,
)
from ipaddress import IPv4Address

from homeassistant.config_entries import SOURCE_USER, SOURCE_ZEROCONF
from homeassistant.helpers.service_info.zeroconf import ZeroconfServiceInfo
from homeassistant.const import CONF_DEVICE_CLASS, CONF_HOST, CONF_PORT
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from . import patchers

_FakeService = namedtuple("AdbService", ("name", "type", "host", "port"))


class _FakePairingException(Exception):
    """Stand-in for ``adb_shell_wifi.pairing.PairingException``."""


def _patch_wifi_module(
    *,
    pair_side_effect=None,
    discover_return=None,
):
    """Install a fake `androidtv_wifi.wifi` module under sys.modules."""
    import sys
    import types

    module = types.ModuleType("androidtv_wifi.wifi")
    module.PairingException = _FakePairingException
    module.pair_async = AsyncMock(side_effect=pair_side_effect)
    module.discover_connect_services_async = AsyncMock(
        return_value=discover_return or []
    )
    return patch.dict(sys.modules, {"androidtv_wifi.wifi": module})


@pytest.fixture
def adbkey_on_disk(hass):
    """Pre-create an adbkey file at the integration's default storage path."""
    import os

    from homeassistant.helpers.storage import STORAGE_DIR

    storage_dir = hass.config.path(STORAGE_DIR)
    os.makedirs(storage_dir, exist_ok=True)
    path = os.path.join(storage_dir, "androidtv_wifi_adbkey")
    with open(path, "w", encoding="utf-8") as f:
        f.write("fake")
    with open(path + ".pub", "w", encoding="utf-8") as f:
        f.write("fake pub")
    yield path


async def _start_user_flow(hass: HomeAssistant) -> dict:
    """Begin the user flow and submit the host + connection_type."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    return result


async def test_user_flow_tcp_path_keeps_legacy_behavior(hass: HomeAssistant) -> None:
    """Selecting TCP routes to the tcp port step and finalizes."""
    result = await _start_user_flow(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"

    with patchers.patch_connect(True)[patchers.KEY_PYTHON], patchers.patch_shell(
        "1"
    )[patchers.KEY_PYTHON]:
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {
                CONF_HOST: "127.0.0.1",
                CONF_DEVICE_CLASS: "androidtv",
                CONF_CONNECTION_TYPE: "tcp",
            },
        )
        assert result["type"] is FlowResultType.FORM
        assert result["step_id"] == "tcp"

        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_PORT: 5555},
        )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_CONNECTION_TYPE] == "tcp"
    assert result["data"][CONF_PORT] == 5555


async def test_user_flow_tls_path_pairs_and_uses_supplied_port(
    hass: HomeAssistant, adbkey_on_disk
) -> None:
    """Selecting TLS routes to the pair step; supplied connect port is used."""
    with _patch_wifi_module():
        result = await _start_user_flow(hass)
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {
                CONF_HOST: "192.168.1.42",
                CONF_DEVICE_CLASS: "androidtv",
                CONF_CONNECTION_TYPE: CONN_TYPE_TLS,
            },
        )
        assert result["step_id"] == "pair"

        with patchers.patch_connect(True)[patchers.KEY_PYTHON], patchers.patch_shell(
            "1"
        )[patchers.KEY_PYTHON]:
            result = await hass.config_entries.flow.async_configure(
                result["flow_id"],
                {
                    CONF_PAIRING_PORT: 41123,
                    CONF_PAIRING_CODE: "123456",
                    "connect_port": 44444,
                },
            )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_PORT] == 44444
    assert result["data"][CONF_CONNECTION_TYPE] == CONN_TYPE_TLS


async def test_user_flow_tls_pairing_failure_reshows_form(
    hass: HomeAssistant, adbkey_on_disk
) -> None:
    """A PairingException re-shows the pair form with an error."""
    with _patch_wifi_module(pair_side_effect=_FakePairingException("bad code")):
        result = await _start_user_flow(hass)
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {
                CONF_HOST: "192.168.1.42",
                CONF_DEVICE_CLASS: "androidtv",
                CONF_CONNECTION_TYPE: CONN_TYPE_TLS,
            },
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {
                CONF_PAIRING_PORT: 41123,
                CONF_PAIRING_CODE: "WRONG",
                "connect_port": 44444,
            },
        )

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "pair"
    assert result["errors"] == {"base": "pairing_failed"}


async def test_user_flow_tls_discovery_fallback_when_no_port(
    hass: HomeAssistant, adbkey_on_disk
) -> None:
    """When connect port is omitted, mDNS discovery is used."""
    discovered = [_FakeService("foo", "_adb-tls-connect._tcp.", "192.168.1.42", 49555)]
    with _patch_wifi_module(discover_return=discovered):
        result = await _start_user_flow(hass)
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {
                CONF_HOST: "192.168.1.42",
                CONF_DEVICE_CLASS: "androidtv",
                CONF_CONNECTION_TYPE: CONN_TYPE_TLS,
            },
        )
        with patchers.patch_connect(True)[patchers.KEY_PYTHON], patchers.patch_shell(
            "1"
        )[patchers.KEY_PYTHON]:
            result = await hass.config_entries.flow.async_configure(
                result["flow_id"],
                {
                    CONF_PAIRING_PORT: 41123,
                    CONF_PAIRING_CODE: "123456",
                },
            )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_PORT] == 49555


async def test_user_flow_tls_discovery_failure_reshows_form(
    hass: HomeAssistant, adbkey_on_disk
) -> None:
    """When discovery returns nothing and no port given, prompt again."""
    with _patch_wifi_module(discover_return=[]):
        result = await _start_user_flow(hass)
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {
                CONF_HOST: "192.168.1.42",
                CONF_DEVICE_CLASS: "androidtv",
                CONF_CONNECTION_TYPE: CONN_TYPE_TLS,
            },
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {
                CONF_PAIRING_PORT: 41123,
                CONF_PAIRING_CODE: "123456",
            },
        )

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "pair"
    assert result["errors"] == {"base": "discovery_failed"}


async def test_reauth_silent_rediscovery_via_mdns(
    hass: HomeAssistant, adbkey_on_disk
) -> None:
    """A TLS entry whose port has gone stale rediscovers silently on setup."""
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.androidtv_wifi.const import DOMAIN

    entry = MockConfigEntry(
        domain=DOMAIN,
        data={
            CONF_HOST: "192.168.1.42",
            CONF_PORT: 11111,  # stale
            CONF_DEVICE_CLASS: "androidtv",
            CONF_CONNECTION_TYPE: CONN_TYPE_TLS,
        },
        unique_id="aa:bb:cc:dd:ee:ff",
    )
    entry.add_to_hass(hass)

    discovered = [_FakeService("a", "_adb-tls-connect._tcp.", "192.168.1.42", 22222)]
    with _patch_wifi_module(discover_return=discovered):
        # First call (with stale port 11111) fails; second call (port 22222
        # after rediscovery) succeeds. Use a side_effect counter on
        # AdbDeviceTlsAsyncFake.connect.
        call_count = {"n": 0}

        async def connect_stale_then_ok(self, *args, **kwargs):
            call_count["n"] += 1
            if call_count["n"] == 1:
                raise OSError("stale port")
            self.available = True

        with patch.object(
            patchers.AdbDeviceTcpAsyncFake, "connect", connect_stale_then_ok
        ), patchers.patch_shell("1")[patchers.KEY_PYTHON]:
            assert await hass.config_entries.async_setup(entry.entry_id)
            await hass.async_block_till_done()

    assert entry.state.recoverable is False or entry.state.value in (
        "loaded",
        "setup_in_progress",
    )
    assert entry.data[CONF_PORT] == 22222


async def test_reauth_flow_when_rediscovery_fails(
    hass: HomeAssistant, adbkey_on_disk
) -> None:
    """When mDNS rediscovery returns nothing, reauth flow prompts for a new port."""
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.androidtv_wifi.const import DOMAIN

    entry = MockConfigEntry(
        domain=DOMAIN,
        data={
            CONF_HOST: "192.168.1.42",
            CONF_PORT: 11111,
            CONF_DEVICE_CLASS: "androidtv",
            CONF_CONNECTION_TYPE: CONN_TYPE_TLS,
        },
        unique_id="aa:bb:cc:dd:ee:ff",
    )
    entry.add_to_hass(hass)

    with _patch_wifi_module(discover_return=[]):
        async def always_fail(self, *args, **kwargs):
            raise OSError("unreachable")

        with patch.object(patchers.AdbDeviceTcpAsyncFake, "connect", always_fail):
            assert not await hass.config_entries.async_setup(entry.entry_id)
            await hass.async_block_till_done()

    flows = hass.config_entries.flow.async_progress()
    reauth = [f for f in flows if f.get("context", {}).get("source") == "reauth"]
    assert len(reauth) == 1
    assert reauth[0]["step_id"] == "reauth_confirm"


async def test_zeroconf_pairing_service_routes_to_pair_code_step(
    hass: HomeAssistant, adbkey_on_disk
) -> None:
    """A `_adb-tls-pairing._tcp` discovery should ask only for the code."""
    addr = IPv4Address("192.168.1.50")
    info = ZeroconfServiceInfo(
        ip_address=addr,
        ip_addresses=[addr],
        port=37123,
        hostname="device.local.",
        type="_adb-tls-pairing._tcp.local.",
        name="adb-XYZ._adb-tls-pairing._tcp.local.",
        properties={},
    )

    with _patch_wifi_module(
        discover_return=[
            _FakeService("a", "_adb-tls-connect._tcp.", "192.168.1.50", 51000)
        ]
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_ZEROCONF}, data=info
        )
        assert result["type"] is FlowResultType.FORM
        assert result["step_id"] == "zeroconf_pair"

        with patchers.patch_connect(True)[patchers.KEY_PYTHON], patchers.patch_shell(
            "1"
        )[patchers.KEY_PYTHON]:
            result = await hass.config_entries.flow.async_configure(
                result["flow_id"],
                {CONF_PAIRING_CODE: "123456"},
            )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_CONNECTION_TYPE] == CONN_TYPE_TLS
    assert result["data"][CONF_PORT] == 51000

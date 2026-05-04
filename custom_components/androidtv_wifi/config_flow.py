"""Config flow to configure the Android Debug Bridge integration."""

import logging
import os
from typing import Any

from androidtv_wifi import state_detection_rules_validator
import voluptuous as vol

from homeassistant.helpers.service_info.zeroconf import ZeroconfServiceInfo
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.const import CONF_DEVICE_CLASS, CONF_HOST, CONF_PORT
from homeassistant.core import callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.selector import (
    ObjectSelector,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)

from . import async_connect_androidtv, get_androidtv_mac
from .const import (
    CONF_ADB_SERVER_IP,
    CONF_ADB_SERVER_PORT,
    CONF_ADBKEY,
    CONF_APPS,
    CONF_CONNECTION_TYPE,
    CONF_EXCLUDE_UNNAMED_APPS,
    CONF_GET_SOURCES,
    CONF_PAIRING_CODE,
    CONF_PAIRING_PORT,
    CONF_SCREENCAP_INTERVAL,
    CONF_STATE_DETECTION_RULES,
    CONF_TURN_OFF_COMMAND,
    CONF_TURN_ON_COMMAND,
    CONN_TYPE_TCP,
    CONN_TYPE_TLS,
    CONNECTION_TYPES,
    DEFAULT_ADB_SERVER_PORT,
    DEFAULT_CONNECTION_TYPE,
    DEFAULT_EXCLUDE_UNNAMED_APPS,
    DEFAULT_GET_SOURCES,
    DEFAULT_PORT,
    DEFAULT_SCREENCAP_INTERVAL,
    DEVICE_AUTO,
    DEVICE_CLASSES,
    DOMAIN,
    PROP_ETHMAC,
    PROP_WIFIMAC,
)

APPS_NEW_ID = "NewApp"
CONF_APP_DELETE = "app_delete"
CONF_APP_ID = "app_id"
CONF_APP_NAME = "app_name"

RULES_NEW_ID = "NewRule"
CONF_RULE_DELETE = "rule_delete"
CONF_RULE_ID = "rule_id"
CONF_RULE_VALUES = "rule_values"

RESULT_CONN_ERROR = "cannot_connect"
RESULT_UNKNOWN = "unknown"
RESULT_PAIRING_FAILED = "pairing_failed"
RESULT_DISCOVERY_FAILED = "discovery_failed"
RESULT_WIFI_EXTRA_MISSING = "wifi_extra_missing"

CONF_CONNECT_PORT = "connect_port"

_LOGGER = logging.getLogger(__name__)


def _is_file(value: str) -> bool:
    """Validate that the value is an existing file."""
    file_in = os.path.expanduser(value)
    return os.path.isfile(file_in) and os.access(file_in, os.R_OK)


def _resolve_adbkey(hass, adbkey: str | None) -> str:
    """Resolve the adbkey file path, generating one if it doesn't exist."""
    from adb_shell_wifi.auth.keygen import keygen  # noqa: PLC0415  (deferred import)

    from homeassistant.helpers.storage import STORAGE_DIR  # noqa: PLC0415

    path = adbkey or hass.config.path(STORAGE_DIR, "androidtv_wifi_adbkey")
    if not os.path.isfile(path):
        keygen(path)
    return path


class AndroidTVFlowHandler(ConfigFlow, domain=DOMAIN):
    """Handle a config flow."""

    VERSION = 1
    MINOR_VERSION = 2

    def __init__(self) -> None:
        """Initialize the flow."""
        super().__init__()
        self._base_input: dict[str, Any] = {}

    @callback
    def _show_user_form(
        self,
        user_input: dict[str, Any] | None = None,
        error: str | None = None,
    ) -> ConfigFlowResult:
        """Show the initial user setup form (host, device class, connection type)."""
        host = user_input.get(CONF_HOST, "") if user_input else ""
        connection_type = (
            user_input.get(CONF_CONNECTION_TYPE, DEFAULT_CONNECTION_TYPE)
            if user_input
            else DEFAULT_CONNECTION_TYPE
        )
        data_schema = vol.Schema(
            {
                vol.Required(CONF_HOST, default=host): str,
                vol.Required(CONF_DEVICE_CLASS, default=DEVICE_AUTO): SelectSelector(
                    SelectSelectorConfig(
                        options=[
                            SelectOptionDict(value=k, label=v)
                            for k, v in DEVICE_CLASSES.items()
                        ],
                        translation_key="device_class",
                    )
                ),
                vol.Required(
                    CONF_CONNECTION_TYPE, default=connection_type
                ): SelectSelector(
                    SelectSelectorConfig(
                        options=[
                            SelectOptionDict(value=k, label=k.upper())
                            for k in CONNECTION_TYPES
                        ],
                        translation_key="connection_type",
                    )
                ),
            },
        )

        if self.show_advanced_options:
            data_schema = data_schema.extend(
                {
                    vol.Optional(CONF_PORT): cv.port,
                    vol.Optional(CONF_ADBKEY): str,
                    vol.Optional(CONF_ADB_SERVER_IP): str,
                    vol.Required(
                        CONF_ADB_SERVER_PORT, default=DEFAULT_ADB_SERVER_PORT
                    ): cv.port,
                }
            )

        return self.async_show_form(
            step_id="user",
            data_schema=data_schema,
            errors={"base": error} if error else None,
        )

    @callback
    def _show_tcp_form(
        self, user_input: dict[str, Any] | None = None, error: str | None = None
    ) -> ConfigFlowResult:
        """Show the TCP-port form."""
        port = user_input.get(CONF_PORT, DEFAULT_PORT) if user_input else DEFAULT_PORT
        data_schema = vol.Schema({vol.Required(CONF_PORT, default=port): cv.port})
        return self.async_show_form(
            step_id="tcp",
            data_schema=data_schema,
            errors={"base": error} if error else None,
        )

    @callback
    def _show_pair_form(
        self, user_input: dict[str, Any] | None = None, error: str | None = None
    ) -> ConfigFlowResult:
        """Show the Wi-Fi pair form."""
        defaults: dict[str, Any] = user_input or {}
        data_schema = vol.Schema(
            {
                vol.Required(
                    CONF_PAIRING_PORT, default=defaults.get(CONF_PAIRING_PORT)
                ): cv.port,
                vol.Required(
                    CONF_PAIRING_CODE, default=defaults.get(CONF_PAIRING_CODE, "")
                ): str,
                vol.Optional(
                    CONF_CONNECT_PORT, default=defaults.get(CONF_CONNECT_PORT)
                ): vol.Maybe(cv.port),
            }
        )
        return self.async_show_form(
            step_id="pair",
            data_schema=data_schema,
            errors={"base": error} if error else None,
            description_placeholders={"host": self._base_input.get(CONF_HOST, "")},
        )

    async def _async_check_connection(
        self, user_input: dict[str, Any]
    ) -> tuple[str | None, str | None]:
        """Attempt to connect the Android device."""

        try:
            aftv, error_message = await async_connect_androidtv(self.hass, user_input)
        except Exception:
            _LOGGER.exception(
                "Unknown error connecting with Android device at %s",
                user_input[CONF_HOST],
            )
            return RESULT_UNKNOWN, None

        if not aftv:
            _LOGGER.warning(error_message)
            return RESULT_CONN_ERROR, None

        dev_prop = aftv.device_properties
        _LOGGER.debug(
            "Android device at %s: %s = %r, %s = %r",
            user_input[CONF_HOST],
            PROP_ETHMAC,
            dev_prop.get(PROP_ETHMAC),
            PROP_WIFIMAC,
            dev_prop.get(PROP_WIFIMAC),
        )
        unique_id = get_androidtv_mac(dev_prop)
        await aftv.adb_close()
        return None, unique_id

    async def _async_finalize_entry(
        self, full_input: dict[str, Any]
    ) -> ConfigFlowResult:
        """Connect with the merged input and create the entry."""
        host = full_input[CONF_HOST]
        self._async_abort_entries_match({CONF_HOST: host})
        error, unique_id = await self._async_check_connection(full_input)
        if error is None:
            if not unique_id:
                return self.async_abort(reason="invalid_unique_id")

            await self.async_set_unique_id(unique_id)
            self._abort_if_unique_id_configured()

            return self.async_create_entry(title=host, data=full_input)

        # Re-show the form most relevant to the failure
        if full_input.get(CONF_CONNECTION_TYPE) == CONN_TYPE_TLS:
            return self._show_pair_form(
                {
                    CONF_PAIRING_PORT: full_input.get(CONF_PAIRING_PORT),
                    CONF_PAIRING_CODE: full_input.get(CONF_PAIRING_CODE, ""),
                    CONF_CONNECT_PORT: full_input.get(CONF_PORT),
                },
                error,
            )
        # If the caller supplied a port in the user step (inline finalize
        # path), re-show the user form so they can change anything. Otherwise
        # they came from the dedicated tcp step.
        if CONF_PORT in self._base_input:
            return self._show_user_form(full_input, error)
        return self._show_tcp_form(full_input, error)

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the initial step of a user-initiated flow."""
        if user_input is None:
            return self._show_user_form()

        adb_key = user_input.get(CONF_ADBKEY)
        if CONF_ADB_SERVER_IP in user_input:
            if adb_key:
                return self._show_user_form(user_input, "key_and_server")
        else:
            user_input.pop(CONF_ADB_SERVER_PORT, None)

        if adb_key:
            if not await self.hass.async_add_executor_job(_is_file, adb_key):
                return self._show_user_form(user_input, "adbkey_not_file")

        connection_type = user_input.get(CONF_CONNECTION_TYPE, DEFAULT_CONNECTION_TYPE)

        # ADB server path doesn't support TLS — guard early.
        if connection_type == CONN_TYPE_TLS and CONF_ADB_SERVER_IP in user_input:
            return self._show_user_form(user_input, "tls_requires_local_adb")

        # Schema's vol.Required(default=…) already populated CONF_CONNECTION_TYPE
        # on the form path; explicitly set it for callers that bypass the form.
        user_input.setdefault(CONF_CONNECTION_TYPE, connection_type)
        self._base_input = user_input

        if connection_type == CONN_TYPE_TLS:
            return await self.async_step_pair()

        # TCP path. If the caller already supplied a port (programmatic /
        # zeroconf / inherited tests), skip the dedicated tcp port step.
        if CONF_PORT in user_input:
            return await self._async_finalize_entry(user_input)
        return await self.async_step_tcp()

    async def async_step_tcp(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Collect the legacy ADB TCP port and finalize."""
        if user_input is None:
            return self._show_tcp_form()

        full_input = {**self._base_input, **user_input}
        return await self._async_finalize_entry(full_input)

    async def async_step_reauth(
        self, entry_data: dict[str, Any]
    ) -> ConfigFlowResult:
        """Begin reauth — typically a stale TLS port that mDNS could not recover."""
        self._base_input = dict(entry_data)
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask the user to re-toggle wireless debugging or supply a new port."""
        existing_entry = self._get_reauth_entry()
        if user_input is None:
            return self.async_show_form(
                step_id="reauth_confirm",
                data_schema=vol.Schema(
                    {
                        vol.Required(
                            CONF_PORT, default=existing_entry.data.get(CONF_PORT)
                        ): cv.port,
                    }
                ),
                description_placeholders={
                    "host": existing_entry.data.get(CONF_HOST, ""),
                },
            )

        new_data = {**existing_entry.data, CONF_PORT: user_input[CONF_PORT]}
        error, _ = await self._async_check_connection(new_data)
        if error is not None:
            return self.async_show_form(
                step_id="reauth_confirm",
                data_schema=vol.Schema(
                    {
                        vol.Required(
                            CONF_PORT, default=user_input[CONF_PORT]
                        ): cv.port,
                    }
                ),
                description_placeholders={
                    "host": existing_entry.data.get(CONF_HOST, ""),
                },
                errors={"base": error},
            )

        self.hass.config_entries.async_update_entry(existing_entry, data=new_data)
        await self.hass.config_entries.async_reload(existing_entry.entry_id)
        return self.async_abort(reason="reauth_successful")

    async def async_step_zeroconf(
        self, discovery_info: ZeroconfServiceInfo
    ) -> ConfigFlowResult:
        """Handle a device discovered via mDNS."""
        host = discovery_info.host
        service_type = discovery_info.type

        self._async_abort_entries_match({CONF_HOST: host})

        # Use the discovered service name as a stable hint for dedup
        # within the same flow attempt.
        await self.async_set_unique_id(f"zeroconf::{discovery_info.name}")
        self._abort_if_unique_id_configured(
            updates={CONF_HOST: host}, reload_on_update=False
        )

        # Pre-populate base input so the chained step picks the right host.
        self._base_input = {
            CONF_HOST: host,
            CONF_DEVICE_CLASS: DEVICE_AUTO,
            CONF_CONNECTION_TYPE: CONN_TYPE_TLS,
        }
        self.context["title_placeholders"] = {"host": host}

        if "_adb-tls-pairing._tcp" in service_type:
            self._zeroconf_pairing_port = discovery_info.port
            return await self.async_step_zeroconf_pair()

        # _adb-tls-connect._tcp — already paired by some host.
        # Confirm + try to connect with the discovered port.
        self._zeroconf_connect_port = discovery_info.port
        return await self.async_step_zeroconf_confirm()

    async def async_step_zeroconf_pair(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the pairing code for a discovered pairing-mode device."""
        if user_input is None:
            return self.async_show_form(
                step_id="zeroconf_pair",
                data_schema=vol.Schema(
                    {
                        vol.Required(
                            CONF_PAIRING_CODE,
                        ): str,
                    }
                ),
                description_placeholders={
                    "host": self._base_input.get(CONF_HOST, ""),
                    "port": str(getattr(self, "_zeroconf_pairing_port", "")),
                },
            )

        # Reuse the manual pair step's logic.
        return await self.async_step_pair(
            {
                CONF_PAIRING_PORT: self._zeroconf_pairing_port,
                CONF_PAIRING_CODE: user_input[CONF_PAIRING_CODE],
            }
        )

    async def async_step_zeroconf_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Confirm setup of a discovered already-paired device."""
        if user_input is None:
            return self.async_show_form(
                step_id="zeroconf_confirm",
                description_placeholders={
                    "host": self._base_input.get(CONF_HOST, ""),
                    "port": str(getattr(self, "_zeroconf_connect_port", "")),
                },
            )

        full_input = {
            **self._base_input,
            CONF_PORT: self._zeroconf_connect_port,
        }
        return await self._async_finalize_entry(full_input)

    async def async_step_pair(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Run the Wi-Fi pairing flow and finalize."""
        if user_input is None:
            return self._show_pair_form()

        host = self._base_input[CONF_HOST]
        pairing_port = user_input[CONF_PAIRING_PORT]
        pairing_code = user_input[CONF_PAIRING_CODE]
        connect_port = user_input.get(CONF_CONNECT_PORT)

        adbkey_path = await self.hass.async_add_executor_job(
            _resolve_adbkey, self.hass, self._base_input.get(CONF_ADBKEY)
        )

        try:
            from androidtv_wifi.wifi import (  # noqa: PLC0415  (deferred import)
                PairingException,
                discover_connect_services_async,
                pair_async,
            )
        except ImportError:
            return self._show_pair_form(user_input, RESULT_WIFI_EXTRA_MISSING)

        try:
            await pair_async(host, pairing_port, pairing_code, adbkey_path)
        except PairingException as exc:
            _LOGGER.warning("Pairing with %s failed: %s", host, exc)
            return self._show_pair_form(user_input, RESULT_PAIRING_FAILED)
        except Exception:
            _LOGGER.exception("Unexpected error pairing with %s", host)
            return self._show_pair_form(user_input, RESULT_UNKNOWN)

        if connect_port is None:
            try:
                services = await discover_connect_services_async(timeout_s=4.0)
            except Exception:
                _LOGGER.exception("mDNS discovery failed")
                services = []
            match = next((s for s in services if s.host == host), None)
            if match is None:
                return self._show_pair_form(user_input, RESULT_DISCOVERY_FAILED)
            connect_port = match.port

        full_input = {
            **self._base_input,
            CONF_PORT: connect_port,
        }
        return await self._async_finalize_entry(full_input)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlowHandler:
        """Get the options flow for this handler."""
        return OptionsFlowHandler(config_entry)


class OptionsFlowHandler(OptionsFlow):
    """Handle an option flow for Android Debug Bridge."""

    def __init__(self, config_entry: ConfigEntry) -> None:
        """Initialize options flow."""
        self._apps: dict[str, Any] = dict(config_entry.options.get(CONF_APPS, {}))
        self._state_det_rules: dict[str, Any] = dict(
            config_entry.options.get(CONF_STATE_DETECTION_RULES, {})
        )
        self._conf_app_id: str | None = None
        self._conf_rule_id: str | None = None

    @callback
    def _save_config(self, data: dict[str, Any]) -> ConfigFlowResult:
        """Save the updated options."""
        new_data = {
            k: v
            for k, v in data.items()
            if k not in [CONF_APPS, CONF_STATE_DETECTION_RULES]
        }
        if self._apps:
            new_data[CONF_APPS] = self._apps
        if self._state_det_rules:
            new_data[CONF_STATE_DETECTION_RULES] = self._state_det_rules

        return self.async_create_entry(title="", data=new_data)

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle options flow."""
        if user_input is not None:
            if sel_app := user_input.get(CONF_APPS):
                return await self.async_step_apps(None, sel_app)
            if sel_rule := user_input.get(CONF_STATE_DETECTION_RULES):
                return await self.async_step_rules(None, sel_rule)
            return self._save_config(user_input)

        return self._async_init_form()

    @callback
    def _async_init_form(self) -> ConfigFlowResult:
        """Return initial configuration form."""

        apps_list = {k: f"{v} ({k})" if v else k for k, v in self._apps.items()}
        apps = [SelectOptionDict(value=APPS_NEW_ID, label="Add new")] + [
            SelectOptionDict(value=k, label=v) for k, v in apps_list.items()
        ]
        rules = [RULES_NEW_ID, *self._state_det_rules]
        options = self.config_entry.options

        data_schema = vol.Schema(
            {
                vol.Optional(CONF_APPS): SelectSelector(
                    SelectSelectorConfig(options=apps, mode=SelectSelectorMode.DROPDOWN)
                ),
                vol.Optional(
                    CONF_GET_SOURCES,
                    default=options.get(CONF_GET_SOURCES, DEFAULT_GET_SOURCES),
                ): bool,
                vol.Optional(
                    CONF_EXCLUDE_UNNAMED_APPS,
                    default=options.get(
                        CONF_EXCLUDE_UNNAMED_APPS, DEFAULT_EXCLUDE_UNNAMED_APPS
                    ),
                ): bool,
                vol.Required(
                    CONF_SCREENCAP_INTERVAL,
                    default=options.get(
                        CONF_SCREENCAP_INTERVAL, DEFAULT_SCREENCAP_INTERVAL
                    ),
                ): vol.All(vol.Coerce(int), vol.Clamp(min=0, max=15)),
                vol.Optional(
                    CONF_TURN_OFF_COMMAND,
                    description={
                        "suggested_value": options.get(CONF_TURN_OFF_COMMAND, "")
                    },
                ): str,
                vol.Optional(
                    CONF_TURN_ON_COMMAND,
                    description={
                        "suggested_value": options.get(CONF_TURN_ON_COMMAND, "")
                    },
                ): str,
                vol.Optional(CONF_STATE_DETECTION_RULES): SelectSelector(
                    SelectSelectorConfig(
                        options=rules, mode=SelectSelectorMode.DROPDOWN
                    )
                ),
            }
        )

        return self.async_show_form(step_id="init", data_schema=data_schema)

    async def async_step_apps(
        self, user_input: dict[str, Any] | None = None, app_id: str | None = None
    ) -> ConfigFlowResult:
        """Handle options flow for apps list."""
        if app_id is not None:
            self._conf_app_id = app_id if app_id != APPS_NEW_ID else None
            return self._async_apps_form(app_id)

        if user_input is not None:
            app_id = user_input.get(CONF_APP_ID, self._conf_app_id)
            if app_id:
                if user_input.get(CONF_APP_DELETE, False):
                    self._apps.pop(app_id)
                else:
                    self._apps[app_id] = user_input.get(CONF_APP_NAME, "")

        return await self.async_step_init()

    @callback
    def _async_apps_form(self, app_id: str) -> ConfigFlowResult:
        """Return configuration form for apps."""
        app_schema = {
            vol.Optional(
                CONF_APP_NAME,
                description={"suggested_value": self._apps.get(app_id, "")},
            ): str,
        }
        if app_id == APPS_NEW_ID:
            data_schema = vol.Schema({**app_schema, vol.Optional(CONF_APP_ID): str})
        else:
            data_schema = vol.Schema(
                {**app_schema, vol.Optional(CONF_APP_DELETE, default=False): bool}
            )

        return self.async_show_form(
            step_id="apps",
            data_schema=data_schema,
            description_placeholders={
                "app_id": f"`{app_id}`" if app_id != APPS_NEW_ID else "",
            },
        )

    async def async_step_rules(
        self, user_input: dict[str, Any] | None = None, rule_id: str | None = None
    ) -> ConfigFlowResult:
        """Handle options flow for detection rules."""
        if rule_id is not None:
            self._conf_rule_id = rule_id if rule_id != RULES_NEW_ID else None
            return self._async_rules_form(rule_id)

        if user_input is not None:
            rule_id = user_input.get(CONF_RULE_ID, self._conf_rule_id)
            if rule_id:
                if user_input.get(CONF_RULE_DELETE, False):
                    self._state_det_rules.pop(rule_id)
                elif det_rule := user_input.get(CONF_RULE_VALUES):
                    state_det_rule = _validate_state_det_rules(det_rule)
                    if state_det_rule is None:
                        return self._async_rules_form(
                            rule_id=self._conf_rule_id or RULES_NEW_ID,
                            default_id=rule_id,
                            errors={"base": "invalid_det_rules"},
                        )
                    self._state_det_rules[rule_id] = state_det_rule

        return await self.async_step_init()

    @callback
    def _async_rules_form(
        self, rule_id: str, default_id: str = "", errors: dict[str, str] | None = None
    ) -> ConfigFlowResult:
        """Return configuration form for detection rules."""
        rule_schema = {
            vol.Optional(
                CONF_RULE_VALUES, default=self._state_det_rules.get(rule_id)
            ): ObjectSelector()
        }
        if rule_id == RULES_NEW_ID:
            data_schema = vol.Schema(
                {vol.Optional(CONF_RULE_ID, default=default_id): str, **rule_schema}
            )
        else:
            data_schema = vol.Schema(
                {**rule_schema, vol.Optional(CONF_RULE_DELETE, default=False): bool}
            )

        return self.async_show_form(
            step_id="rules",
            data_schema=data_schema,
            description_placeholders={
                "rule_id": f"`{rule_id}`" if rule_id != RULES_NEW_ID else "",
            },
            errors=errors,
        )


def _validate_state_det_rules(state_det_rules: Any) -> list[Any] | None:
    """Validate a string that contain state detection rules and return a dict."""
    json_rules = state_det_rules
    if not isinstance(json_rules, list):
        json_rules = [json_rules]

    try:
        state_detection_rules_validator(json_rules, ValueError)
    except ValueError as exc:
        _LOGGER.warning("Invalid state detection rules: %s", exc)
        return None
    return json_rules

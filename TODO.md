# TODO — `androidtv_wifi` HACS Custom Component

Step-by-step execution plan. Cross items off as they complete.

## Phase 1 — Skeleton & namespace rename

- [x] 1.1 Create `custom_components/androidtv_wifi/` directory
- [x] 1.2 Copy all source files from `../core/homeassistant/components/androidtv/` (config_flow.py, const.py, diagnostics.py, entity.py, icons.json, __init__.py, manifest.json, media_player.py, remote.py, services.py, services.yaml, strings.json)
- [x] 1.3 Rename in `const.py`: `DOMAIN = "androidtv_wifi"`, `SIGNAL_CONFIG_ENTITY = "androidtv_wifi_config"`
- [x] 1.4 Rename in `manifest.json`: `domain` → `androidtv_wifi`, `name` → "Android Debug Bridge (Wi-Fi)", update `codeowners`, set `documentation` placeholder URL
- [x] 1.5 Update `strings.json`: replace every `component::androidtv::…` self-reference with `component::androidtv_wifi::…`
- [x] 1.6 Update `services.yaml` and `services.py`: services.py uses `DOMAIN` from const.py (auto-renames); services.yaml `integration:` field updated
- [x] 1.7 Verify no stray `from homeassistant.components.androidtv …` imports remain — none found

## Phase 2 — Requirements pinning (development stage)

- [x] 2.1 Update `manifest.json` `requirements` to git-URL pins:
  - `adb-shell[wifi] @ git+https://github.com/jasonanovak/adb_shell.git@wifi_support`
  - `androidtv[wifi] @ git+https://github.com/jasonanovak/python-androidtv.git@wifi_support`
- [x] 2.2 Noted: PyPI swap required before HACS submission (Phase 8b)

## Phase 3 — Plumb `connection_type` end-to-end

- [x] 3.1 Add to `const.py`: `CONF_CONNECTION_TYPE`, `CONN_TYPE_TCP`, `CONN_TYPE_TLS`, `DEFAULT_CONNECTION_TYPE`, `CONF_PAIRING_CODE`, `CONF_PAIRING_PORT`, `CONNECTION_TYPES`
- [x] 3.2 In `__init__.py:async_connect_androidtv`, pass `connection_type=config.get(CONF_CONNECTION_TYPE, DEFAULT_CONNECTION_TYPE)` to `async_androidtv_setup(...)`
- [x] 3.3 Confirmed: no migration needed (fresh integration; existing `async_migrate_entry` for screencap interval is preserved as-is)

## Phase 4 — Config flow: connection-type chooser + pair step

- [x] 4.1 Restructured `async_step_user`: collects host + device class + connection_type (+ advanced) and routes to `async_step_tcp` or `async_step_pair`
- [x] 4.2 Connection-type selector folded into the user step (separate step would be redundant for two options)
- [x] 4.3 `tcp` branch: `async_step_tcp` collects port → finalize → create entry
- [x] 4.4 `tls` branch: `async_step_pair` collects pairing port (req), 6-digit code (req), connect port (optional)
- [x] 4.5 Pair step calls `androidtv.wifi.pair_async(...)`; `PairingException` re-shows form with translated error
- [x] 4.6 If user supplied connect port, use it; else `discover_connect_services_async(timeout_s=4.0)` matched by host
- [x] 4.7 Discovery empty + no manual port → re-prompt with `discovery_failed` error
- [x] 4.8 Added strings.json keys: `step.user.*` (rewrite), `step.tcp.*`, `step.pair.*`, `selector.connection_type`, errors `pairing_failed`, `discovery_failed`, `wifi_extra_missing`, `tls_requires_local_adb`

## Phase 5 — Zeroconf discovery

- [x] 5.1 Added zeroconf service types to manifest.json
- [x] 5.2 Implemented `async_step_zeroconf(discovery_info)`
- [x] 5.3 `_adb-tls-pairing._tcp` → `async_step_zeroconf_pair` (asks only for the 6-digit code; reuses `async_step_pair` logic)
- [x] 5.4 `_adb-tls-connect._tcp` → `async_step_zeroconf_confirm` (single confirm step → finalize)
- [x] 5.5 Discovered service `name` used as the per-flow unique-id hint via `f"zeroconf::{name}"`

## Phase 6 — Reauth for stale TLS ports

- [x] 6.1 `async_setup_entry`: TLS connect failure → first attempt silent rediscovery via `discover_connect_services_async`; on rediscovery success, update entry data and retry; on failure, raise `ConfigEntryAuthFailed` to trigger reauth (TCP path still raises `ConfigEntryNotReady`)
- [x] 6.2 Silent rediscovery in `_async_try_rediscover_tls_port` — matches by host
- [x] 6.3 `async_step_reauth` + `async_step_reauth_confirm` prompt the user for the new port and retry; new strings.json entries added

## Phase 7 — Tests

- [x] 7.1 Created `tests/`; copied from `../core/tests/components/androidtv/`
- [x] 7.2 Switched `tests.common` / `tests.typing` imports to `pytest_homeassistant_custom_component.*`; added `enable_custom_integrations` fixture in conftest.py — needs validation in a real env
- [x] 7.3 Global rename `homeassistant.components.androidtv` → `custom_components.androidtv_wifi` across all test files
- [x] 7.4 New test (`test_wifi.py::test_user_flow_tls_path_pairs_and_uses_supplied_port`): TLS path with supplied connect port
- [x] 7.5 New test (`test_user_flow_tls_pairing_failure_reshows_form`): pair failure path
- [x] 7.6 New test (`test_user_flow_tls_discovery_fallback_when_no_port`): discovery succeeds → uses discovered port
- [x] 7.7 New test (`test_zeroconf_pairing_service_routes_to_pair_code_step`): zeroconf pairing flow
- [x] 7.8 New test (`test_user_flow_tls_discovery_failure_reshows_form`): discovery fails → re-prompt
- [x] 7.9 New test (`test_user_flow_tcp_path_keeps_legacy_behavior`): legacy tcp path regression
- [x] 7.10 `test_config_flow.py` adapted: added `CONF_PORT` as optional in user-step schema, added inline-finalize shortcut in `async_step_user` when port is provided, updated test configs to expect `CONF_CONNECTION_TYPE` in entry data
- [x] 7.11 Full `pytest` suite runs: **87 passed, 0 failed** (`pytest_homeassistant_custom_component` env at `/tmp/test-venv`)
- [x] 7.12 Fixed `ZeroconfServiceInfo` import path (`homeassistant.helpers.service_info.zeroconf`) and constructor call (now passes `IPv4Address` and full positional args)
- [x] 7.13 Added 2 reauth tests in `test_wifi.py`: silent mDNS rediscovery success, and reauth flow trigger when discovery fails

### Side-effect fixes uncovered while running tests
- [x] `__init__.py`: aligned default adbkey path from `androidtv_adbkey` → `androidtv_wifi_adbkey`
- [x] `config_flow.py`: `CONF_CONNECT_PORT` schema accepts `None` via `vol.Maybe(cv.port)` (was rejecting omitted optional)
- [x] `config_flow.py`: error re-show logic now picks user form vs tcp step based on whether port came from inline or two-step path

## Phase 8 — HACS packaging

- [x] 8a.1 Created `hacs.json`
- [x] 8a.2 Created `README.md` covering what/why, HACS install, fork-pin caveat, Python 3.13 wheel note, coexistence with built-in
- [x] 8a.3 Created `info.md` for HACS install panel
- [x] 8b.1 Published `adb-shell-wifi==0.5.0` to PyPI (with directory renamed to `adb_shell_wifi`)
- [x] 8b.2 Published `androidtv-wifi==0.1.1` to PyPI (with directory renamed to `androidtv_wifi`)
- [x] 8b.3 Swapped `manifest.json` requirements to `adb-shell-wifi[wifi]==0.5.0` and `androidtv-wifi[wifi]==0.1.1`; bumped integration version to `0.2.0`; loggers updated to `["adb_shell_wifi", "androidtv_wifi"]`
- [x] 8b.4 Bulk-renamed all imports and patch path strings in `custom_components/` and `tests/` from `androidtv` → `androidtv_wifi` and `adb_shell` → `adb_shell_wifi`
- [x] 8b.5 `hassfest` validation passing locally (23 plugins, 0 invalid). Script: `scripts/validate.sh`. GitHub Actions workflow at `.github/workflows/validate.yml` runs both `hassfest` and `hacs/action` on push/PR — HACS validation will run there once the repo is on GitHub.

## Phase 9 — Real-device smoke test

- [ ] 9.1 Add via UI → connection type `tls` → pair → entity appears — **needs user action: real Android TV device + running HA instance**
- [ ] 9.2 Toggle "Wireless debugging" off/on → verify reauth recovers via discovery
- [ ] 9.3 Confirm built-in `androidtv` integration coexists cleanly on a different test device

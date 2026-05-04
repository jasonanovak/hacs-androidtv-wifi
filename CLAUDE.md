# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this project is

The existing AndroidTV Home Assistant component does not support modern adb connections that are called "adb wifi" connections and are described here - https://android.googlesource.com/platform/packages/modules/adb/+/15ffcacbfa1fed4bb59af1a96b9edc9604ba38a4/docs/dev/adb_wifi.md.

The goal of this project is to update the existing AndroidTV Home Assistant component to support modern adb wifi connections.

There are two libraries used to connect to an android device using adb:
  - adb_shell, which has been been updated to support adb wifi in a separate Claude session and is located in ../adb_shell. This code should be **read only** and incorporated by reference/import to this project. The Claude session that modified the adb_shell library to have wifi support wrote a document, ADB_SHELL_WIFI_MIGRATION.md that can be used as a general guide to extending existing usage of adb_shell with the new wifi functionality while not breaking backwards compatibility.
  - python-androidtv, which has been updated to support adb wifi in a separate Claude session and is located in ../python-androidtv. This code should be **read only** and incorporated by reference/import to this project. The Claude session that modified the python-android library to have wifi support wrote a document, PYTHON_ANDROIDTV_WIFI_MIGRATION.md that can be used as a general guide to extending existing usage of python-androidtv with the new wifi functionality while not breaking backwards compatibility.

The existing AndroidTV component is located in ../core/homeassistant/components/androidtv. This code should be **read only** and copied into this directory and the copy in this directory modified to support adb wifi.

The output of this project should be a new custom component that can be eventually published via via HACS (https://www.hacs.xyz/docs/publish/). The new custom component should be able to sit alongside the existing AndroidTV component that ships with Home Assistant so all names exposed by the new custom component to Home Assistant should be in a unique namespace. The new namespace can be the old namespace with "_wifi" appended, e.g. foo -> foo_wifi, bar -> bar_wifi, baz -> baz_wifi where foo, bar, and baz are placeholders for things that the existing AndroidTV declares as namespace that is exposed to Home Assistant and / or users.


### The below are notes from the session used to update the python-androidtv integration provided for reference. Analysis done by this session of Claude that contradicts the notes below should be considered as more authoritative than the notes below.

## Notes specifically for the Home Assistant `androidtv` integration

The HA integration sits at `homeassistant/components/androidtv/` and
consumes the `androidtv` Python library. Two layers to update:

### Layer 1: the library (`androidtv`)

Already done in ../python-androidtv on the wifi_support branch — see commit `e780290`.

### Layer 2: `homeassistant.components.androidtv`

Likely changes:

- **`manifest.json`**: register `_adb-tls-pairing._tcp.local.` and/or
  `_adb-tls-connect._tcp.local.` under the `zeroconf` key so HA's
  global Zeroconf integration surfaces discovered devices to your
  config flow. This is cleaner than calling
  `androidtv.wifi.discover_*` directly.
- **`config_flow.py`**: add a "connection type" step to the existing
  flow, plus a new "Pair with code" step gated on
  `connection_type == "tls"`. Persist `connection_type` (and the TV's
  `host` / `port`) in `entry.data`. HA's config flow framework
  supports multi-step UIs and reauthentication out of the box.
- **`__init__.py` / `media_player.py`**: branch on the stored
  `connection_type` and pass it to `androidtv.setup_async.setup()`.
  Existing users have no `connection_type` in their config entry —
  treat that as `"tcp"`.
- **Discovery integration**: HA already runs a Zeroconf listener; you
  do not need to ship `zeroconf` yourself or call
  `androidtv.wifi.discover_*` from the integration's main loop. Use
  the discovered service to populate the config flow's host/port
  fields.
- **Existing user migration**: never force a re-pair. Users with
  working legacy ADB get `connection_type="tcp"` defaulted. If their
  TV stops responding because the legacy port closed (some firmware
  updates do this), surface a "switch to wireless debugging" option
  in the integration's reauth flow.

### HA-specific gotchas

- **HA Core targets Python 3.13**, moving to 3.14. `spake2-cffi` has
  prebuilt wheels through 3.12 — pip will build from sdist on 3.13+.
  HA's container has a C toolchain so this works but adds install
  time. If this becomes a real problem, the fallback is a pure-Python
  SPAKE2 port (~300–500 lines of careful crypto) — see the
  `WIFI_MIGRATION.md` discussion in the `adb_shell` repo.
- **HAOS / supervisor**: the `[wifi]` deps' wheels handle most cases
  (manylinux x86_64/aarch64, musllinux for Alpine-based supervisors).
  Verify on Home Assistant Operating System (HAOS) specifically.
- **Segmented networks**: many HA users run on IoT VLANs. mDNS may
  not work for everyone. Always provide a manual-port input fallback.
- **Don't use the upstream `androidtv` PyPI package until this branch
  lands in `JeffLIrion/python-androidtv` master and is released.**
  Until then, point at the fork
  (`pip install git+https://github.com/jasonanovak/python-androidtv.git@wifi_support`)
  or vendor the branch.
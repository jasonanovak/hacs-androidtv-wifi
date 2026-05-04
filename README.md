# Android Debug Bridge (Wi-Fi) — Home Assistant Custom Component

> ## ⚠️ EXPERIMENTAL — DO NOT INSTALL
>
> **This integration is a development prototype, not a working product.** It
> has never been verified end-to-end against a real Android TV device. The
> dependency stack is known to fail to install on the Python version
> shipped with current Home Assistant releases. There is no working install
> path today. The code is published in this state for collaboration, not
> for use.
>
> See [Status](#status) below for what is and isn't done. Do not file
> issues asking it to work — the README will be updated when it does.

`androidtv_wifi` is intended to become a fork of Home Assistant's built-in
`androidtv` integration that adds support for **modern ADB Wi-Fi (TLS)
connections** as introduced in Android 11+. It is designed to coexist with
the built-in `androidtv` integration: separate domain, separate
HA-exposed identifiers, separate services.

## Why this exists (eventually)

The built-in `androidtv` integration uses the legacy `adb tcpip` protocol on
port 5555. Many newer Android TV devices have removed legacy ADB and only
expose the modern wireless-debugging flow:

1. **Pairing** — a one-shot SPAKE2 + TLS handshake, bootstrapped by a 6-digit
   code shown on the device.
2. **TLS data channel** — once paired, every connection runs over TLS 1.3 on
   a randomized port.
3. **mDNS discovery** — the device advertises its pairing and connect ports
   on the local network.

`androidtv_wifi` adds an opt-in `connection_type: tls` path that handles all
three pieces. The legacy `connection_type: tcp` path is preserved unchanged.

## Status

| Phase | What | State |
|---|---|---|
| 1 | Skeleton & namespace rename | done |
| 2 | Requirements pinned | done (PyPI pins, but see *Known broken* below) |
| 3 | `connection_type` plumbed end-to-end | done |
| 4 | Config flow: connection-type chooser + pair step | done |
| 5 | Zeroconf discovery | done |
| 6 | Reauth for stale TLS ports | done |
| 7 | Test suite | 87 tests passing in `pytest_homeassistant_custom_component` env |
| 8a | HACS metadata | done (`hacs.json`, `info.md`) |
| 8b | PyPI swap | done — `adb-shell-wifi==0.5.0`, `androidtv-wifi==0.1.1` published |
| 8b.5 | `hassfest` validation | passing locally |
| 9 | **Real-device smoke test** | **NOT DONE** — blocked, see below |

See [`TODO.md`](TODO.md) for the full plan and where each item stands.

## Known broken

- **Dependency installation fails on Python 3.13+ HA images.** The pairing
  dependency `spake2-cffi==1.0.0` only ships prebuilt wheels through Python
  3.12. Modern Home Assistant containers run Python 3.13 or 3.14, where
  pip falls back to building from source — and the official HA Container
  has no `gcc`. Install fails with:
  ```
  Unable to install package adb-shell-wifi[wifi]==0.5.0:
    Failed to build spake2-cffi==1.0.0
    error: command 'gcc' failed: No such file or directory
  ```
  A `docker exec` install of `gcc python3-dev libffi-dev` works as a band-aid
  but is wiped on container recreate. **Resolving this is a prerequisite for
  any real install**; tracked as a follow-up to fork+publish a wheels-only
  variant of `spake2-cffi`.
- **No real-device verification.** Every claim about the pair / connect /
  reauth flows working is based on unit tests against fakes. Behavior
  against actual Android TV firmware is unverified. Real devices are known
  to have firmware quirks (pairing port closing early, mDNS not
  advertising on some networks) that cannot be exercised in unit tests.

## Why it's published in this state

- The forked PyPI packages (`adb-shell-wifi`, `androidtv-wifi`) need a
  public home for the manifest to reference.
- A second engineer (or Claude session) picking this up later needs the
  full source + test history available.
- HACS validation tooling needs the repo public to run against.

This is a **collaboration scaffold**, not a release.

## What works in unit tests

If you ignore the install problem and run the test suite directly
(`/tmp/test-venv` with `pytest-homeassistant-custom-component` and the
forks installed), all 87 tests pass: TCP path, TLS pair-success and
pair-failure, mDNS discovery success and fallback, zeroconf discovery,
reauth-via-rediscovery, and reauth-flow-on-discovery-failure. That covers
the integration's own logic — it does not cover the upstream library's
TLS pairing handshake against real devices.

`hassfest` validates the integration cleanly (23 plugins, 0 invalid).

## When this README will be updated

The blocker list at the top will be removed when:

1. `spake2-cffi` (or a fork) ships Python 3.13+ wheels and `adb-shell-wifi`
   pins to that.
2. The integration has been smoke-tested against a real Android TV device
   (Phase 9 in `TODO.md`):
   - Pair via UI succeeds and the entity appears.
   - Wireless debugging toggle (which randomizes the connect port) is
     recovered via silent mDNS rediscovery.
   - The integration coexists with the built-in `androidtv` integration in
     the same HA process without import collisions.

Until then, treat this README as a design document.

## License

Same license as Home Assistant Core (Apache 2.0).

# EasiWise Geyser — Home Assistant integration

> NOTE:
> VERY MUCH A WORK IN PROGRESS
> A LOT OF UNTESTED AI CODE. CURRENTLY BUSY WITH SELF TESTS AND IMPROVEMENTS
> CURRENT STATE: SCAFFOLDED AND BASIC FUNCTIONALITY DONE BY AI

Local control of an EasiWise smart geyser/water heater over its undocumented
HTTP API. Custom HACS integration.

## ⚠️ Required hardware / network bridge

The geyser does **not** join your home WiFi — it broadcasts its own isolated
access point (gateway `192.168.4.1`) and speaks plain HTTP with **no
authentication**. A single WiFi radio cannot be on both your LAN and the geyser
hotspot at once, so **you must bridge the two networks**. Without a bridge, Home
Assistant cannot reach the geyser and this integration will not work.

Options:

- **USB WiFi dongle on the HA host** — a second radio stays associated with the
  geyser hotspot; add a static route sending `192.168.4.0/24` out that
  interface while the primary interface stays on the LAN.
- **Travel router in WISP/repeater-client mode** (e.g. GL.iNet) — associates to
  the hotspot and NATs it onto Ethernet into your LAN. Doesn't depend on the HA
  host being near the geyser's weak AP.

Confirm the geyser is reachable (normally `http://192.168.4.1/index`) from the
HA host before adding the integration.

## Installation (HACS custom repository)

1. HACS → three-dot menu → Custom repositories → add this repo URL, category
   **Integration**.
2. Download it, then restart Home Assistant.
3. Settings → Devices & Services → Add Integration → **EasiWise Geyser**.
4. Enter the geyser's IP and its hotspot SSID (the SSID is used as the device's
   stable identity).

## Entities

- `water_heater` — current/target temp, boost (operation mode), holiday (away).
- Switches — boost, holiday, auto drop-out.
- Numbers — tariff (R/kWh), per-slot target temperatures.
- Times — per-slot on/off times.
- Sensors — current temperature, energy today, plus disabled-by-default
  diagnostics for unverified fields.
- Binary sensors — heating; disabled-by-default fault flags.

## Known limitations

- **Identity is the hotspot SSID.** Changing the SSID/password in the EasiWise
  app without updating the integration breaks both connectivity and identity.
- Several fields (fault flags, energy day-index, weekday/weekend slot mapping)
  are reverse-engineered and unverified — see `docs/`.
- Holiday-off is observed to also enable boost; the integration reflects this
  rather than fighting it.

## Development

Home Assistant 2026.7.x requires **Python 3.14**. Poetry's resolver cannot
handle Home Assistant's dependency tree, so install the dev env with pip into
the Poetry venv:

```bash
poetry env use python3.14
"$(poetry env info --path)/bin/python" -m pip install \
    pytest-homeassistant-custom-component==0.13.345 pytest
poetry run pytest
```

## Do not commit

Never commit `.flow`/`.har` captures or the hotspot SSID/password.

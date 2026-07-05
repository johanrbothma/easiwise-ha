# EasiWise Home Assistant Integration — Design Spec

**Date:** 2026-07-04
**Status:** Approved design, pending spec review
**Source context:** `docs/easiwise-ha-notes` (reverse-engineering brief)

## Goal

A HACS custom integration (`custom_components/easiwise/`) giving full view and
control of an EasiWise smart geyser over its undocumented local HTTP API. The
user wants **all available parameters** exposed — control, energy, faults, and
an editable timer schedule.

## Prerequisites: hardware & network (must be in place before the integration works)

The geyser does **not** join the home WiFi. It broadcasts its own isolated
access point (gateway `192.168.4.1`) and speaks plain HTTP on port 80 with **no
authentication**. A single WiFi radio can only associate with one AP at a time,
so the HA host cannot be on both the home LAN and the geyser hotspot with one
radio. **A bridge is required.**

- **Chosen approach:** USB WiFi dongle on the HA host, kept associated as a
  station client to the geyser's hotspot, with a static route sending
  `192.168.4.0/24` traffic out that interface while the primary interface stays
  on the home LAN.
- **Alternative (documented, arguably more robust):** a travel router in
  WISP/repeater-client mode (e.g. GL.iNet) associating to the hotspot and NATing
  it onto an Ethernet port on the home LAN. Doesn't depend on the HA host being
  physically near the geyser's weak AP.
- **What the integration assumes:** the geyser is reachable at a routable IP
  (normally `192.168.4.1`) from the HA host. Reachability, latency, and IP
  stability must be confirmed once the bridge is wired up before trusting the
  default 30s polling.

The README must document this hardware requirement prominently — the integration
is useless without the bridge, and this is non-obvious to anyone expecting a
normal WiFi device.

## Local API summary (from notes)

- **Format:** GET responses are JSON with string values, e.g.
  `{"GT":"53","GBT":"58",...}`. Parser casts per field.
- **Reads:** `GET /index` (status), `GET /timer` (schedule), `GET /energy`
  (daily kWh + tariff readback).
- **Writes:** POST with query-string params, no body: `/settemp?GBT=`,
  `/settimer?...`, `/boost` (stateless toggle), `/holiday` (stateless toggle),
  `/holdt?...` (holiday dates), `/save?ado=` , `/save?tar=`, `/setdt?...`,
  `/wifi?...`.
- **Write/control requests return no useful response body** — they don't echo
  back new state. After **every** write, re-poll `/index` (subject to the
  observed one-cycle polling lag) to refresh entity state. This applies to all
  actions, not just the stateless toggles.
- **No authentication** on any request.

## Entities

### Main control

| Entity | Fields | Behavior |
|---|---|---|
| `water_heater.easiwise_geyser` | current=`GT`, target=`GBT` (`/settemp`), operation=`Bst`, away=`Hol` | Unified card. Features: target temperature + operation mode (`normal`/`boost`) + away mode. Selecting `boost` mode = toggle-if-needed `/boost`; away = toggle-if-needed `/holiday`. Mirrors the boost/holiday switches (same coordinator, always in sync). **Min 45 °C / max 85 °C.** |
| `switch.easiwise_boost` | `Bst` (`/boost`) | Toggle-safe (see below). Automation/voice-friendly mirror of the water_heater boost mode. |
| `switch.easiwise_holiday` | `Hol` (`/holiday`) | Toggle-safe. Mirror of the water_heater away mode. Note the holiday→boost coupling (below). |
| `switch.easiwise_ado` | `ADO` (`/save?ado=0/1`) | **Explicit** set — no toggle race. |
| `number.easiwise_tariff` | reads `TA` from `/energy`, writes `/save?tar` | R/kWh, ×100 on write (API is in cents). Config category. |

### Timer schedule (12 entities)

For each slot N = 1..4: `time.easiwise_slotN_on`, `time.easiwise_slotN_off`,
`number.easiwise_slotN_temp`.

- Any change **validates `off > on` for that slot**, then batches **all 4 slots**
  into one `/settimer` write (the API only writes all slots together; partial
  writes untested).
- Invalid input → raise `HomeAssistantError`, **no write** (entity reverts to
  device state on next poll).
- **No** weekday/weekend labels baked in — the T1/T2 = weekday, T3/T4 = weekend
  mapping is unconfirmed. To be confirmed later; naming stays neutral (slot1..4).
- **Known limitation:** `off > on` forbids overnight windows (e.g. 22:00→05:00).
  If the device supports night-tariff windows, revisit.

### Sensors

- `sensor.easiwise_temp` — `GT` (mirrors water_heater current temp, standalone
  for history graphing).
- `sensor.easiwise_energy_today` — today's kWh from the `D1..D31` array
  (device_class energy, daily-reset). Full daily array exposed as attributes for
  verification. ⚠ **Which index is "today" is unconfirmed** — must verify D-index
  ordering on hardware before trusting Energy-dashboard numbers.

### Diagnostic, disabled by default

Guesses stay off by default so speculation doesn't masquerade as fact, but are
available to support ongoing reverse-engineering (notes §9).

- Fault flags as `binary_sensor`: `WLE`, `WVS`, `GTE`, `EME`, `OTE`, `SPE`,
  `S1E`, `S2E`, plus `SEE` (solar element enabled).
- Unknown fields as `sensor`: `Vem`, `UPD`, `PV`, `ST`, `Hst`, `Hed`, `Vel`
  (`Vel`=10 likely firmware/protocol version).

### Enabled diagnostic

- `binary_sensor.easiwise_heating` — `GON` (element currently heating), fairly
  confident.

### Deliberately NOT exposed

- `/wifi` (sets the geyser's own SSID/password — one wrong write and HA loses the
  device permanently). Future: expose behind a strong warning **and** auto-update
  the integration's stored SSID/host in the same action.
- `/setdt` clock sync — skipped for v0.1; easy to add later as a service.

## Behavior & data flow

- **Reads:** `DataUpdateCoordinator` polls `/index` every `scan_interval`
  (default 30s); `/energy` and `/timer` on a slower cadence (rarely change,
  device is a weak embedded server). Entities read from `coordinator.data`.
  Connection failure → `UpdateFailed` (entities unavailable, HA retries).
- **Writes:** entity → `EasiWiseClient` write. Writes return no state, so every
  write is followed by `request_refresh` (re-poll `/index`) after a short delay
  to reflect the change. Write failure → `HomeAssistantError` surfaced in UI.
- **Stateless toggles (`/boost`, `/holiday`):** read current state first, only
  toggle if a flip is needed to reach the desired state, then `request_refresh`
  after a short delay (accommodates the observed polling lag where an effect
  shows up one cycle late).
- **Holiday → boost coupling:** turning holiday **off** is observed to also set
  `Bst=1` (firmware treats "cancel holiday" and "boost" as the same action).
  **v0.1 decision: reflect reality** — re-poll and show boost ON; do not
  auto-correct. Rationale: coming back from holiday the tank is cold so a reheat
  is likely wanted, and a corrective second toggle adds race surface on a laggy
  device. **May change after hardware testing** confirms how reliable/conditional
  the coupling actually is.

## Device identity

- `unique_id` = the geyser's hotspot SSID (`wapn`), **user-entered** in the
  config flow (not API-readable). Stable across IP changes — decouples HA entity
  history from the bridge's addressing.
- Host/IP is a separate connection setting, editable in the options flow, so an
  IP change doesn't lose identity/history.
- Device: single device, `(DOMAIN, wapn)`.
- **Documented limitation:** changing the SSID/password in the EasiWise app
  without updating the integration breaks **both** connectivity and identity.

## Config & options flow

- **Config flow (single step):** host/IP + hotspot SSID. Validates by hitting
  `/index`; friendly `cannot_connect` on failure. `unique_id` = SSID (aborts on
  duplicate).
- **Options flow:** `scan_interval` (default 30s), and host/IP (for IP changes).

## Architecture (files under `custom_components/easiwise/`)

- `api.py` — `EasiWiseClient`: thin `aiohttp` wrapper over HA's shared session.
  One method per endpoint + JSON parser (string→typed per field).
- `coordinator.py` — `EasiWiseDataUpdateCoordinator`: polls `/index` each cycle,
  `/energy` + `/timer` on a slower multiple; holds parsed state; provides the
  toggle-if-needed helper.
- `config_flow.py` — config + options flows above.
- `const.py` — `DOMAIN`, defaults, field maps.
- `__init__.py` — setup/unload entry, `PLATFORMS` forwarding.
- Platform files: `water_heater.py`, `switch.py`, `number.py`, `time.py`,
  `sensor.py`, `binary_sensor.py`.

## Testing

`pytest` + `pytest-homeassistant-custom-component` (dev deps via poetry). Tests
only where logic is non-trivial:

- Response **parser** (against the captured sample).
- **Toggle-if-needed** logic for `/boost` and `/holiday`.
- **Timer `off > on` validation** (accept valid, reject invalid, no write on
  reject).

No broader test scaffolding.

## HACS publishing (from notes §8)

- Public GitHub repo, code at `custom_components/easiwise/`, `hacs.json` at root.
- Tag a release (`v0.1.0`) — HACS installs from tags.
- Add via HACS → Custom repositories → repo URL, category "Integration".
- Never commit `.flow`/`.har` captures or the hotspot SSID/password.

## Open items to verify on hardware (carried from notes §9)

- D-index ordering: is `D1` today or 31 days ago?
- Holiday→boost coupling: reliable, or conditional on tank temp?
- Weekday/weekend slot mapping (affects future timer labeling).
- GBT allowed range (assumed 45–85; confirm).
- Whether the device tolerates overnight timer windows (`off < on`).
- Bridge reachability/latency/IP-stability before trusting 30s polling.

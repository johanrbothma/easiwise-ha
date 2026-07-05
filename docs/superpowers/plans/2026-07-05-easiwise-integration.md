# EasiWise Integration Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A HACS custom integration exposing full view/control of an EasiWise smart geyser over its local HTTP API.

**Architecture:** A thin async `EasiWiseClient` wraps the geyser's JSON HTTP endpoints. A `DataUpdateCoordinator` polls `/index` each cycle (and `/timer`+`/energy` on a slower cadence), holds parsed state, and centralises all writes (each write re-polls after a short delay, since writes return no state). Entities are `CoordinatorEntity` subclasses reading from coordinator data: a `water_heater` unified control plus mirroring `switch`/`number`/`time` primitives, and `sensor`/`binary_sensor` for readings and faults.

**Tech Stack:** Python 3.13, Home Assistant custom integration APIs, `aiohttp` (HA's shared session), `voluptuous` (config flow), `pytest` + `pytest-homeassistant-custom-component`, Poetry for the dev venv.

## Global Constraints

- Python floor `>=3.13` (match HA's runtime; confirm against the running HA version). Do not bump to a newer Python than HA ships.
- No runtime Python dependencies — `manifest.json` `requirements: []` (uses HA's bundled `aiohttp`/`voluptuous`).
- Integration code lives at `custom_components/easiwise/` (path is load-bearing for HA + HACS).
- Never commit `.flow`/`.har` captures or the hotspot SSID/password (already in `.gitignore`).
- `DOMAIN = "easiwise"`.
- Geyser temperature range: **min 45 °C, max 85 °C**.
- Holiday→boost coupling: **reflect reality** (do not auto-correct boost when holiday is turned off).
- Timer slots stay neutrally named `slot1..slot4` (weekday/weekend mapping unconfirmed).
- Timer validation: within-slot only — `off > on`; invalid input raises, no write.
- GET responses are JSON with string values (`{"GT":"53",...}`); writes return no useful body → re-poll `/index` after every write.

---

### Task 1: Dev tooling & test harness

**Files:**
- Modify: `pyproject.toml`
- Create: `tests/conftest.py`
- Create: `tests/test_harness.py`

**Interfaces:**
- Produces: a working `pytest` invocation that can load custom integrations via the `enable_custom_integrations` fixture.

- [ ] **Step 1: Add dev dependencies to `pyproject.toml`**

Append after the `[tool.poetry]` block:

```toml
[tool.poetry.group.dev.dependencies]
homeassistant = "*"
pytest = "*"
pytest-homeassistant-custom-component = "*"

[tool.pytest.ini_options]
asyncio_mode = "auto"
testpaths = ["tests"]
```

- [ ] **Step 2: Install**

Run: `poetry install`
Expected: resolves and installs `homeassistant` + `pytest-homeassistant-custom-component`.

- [ ] **Step 3: Write `tests/conftest.py`**

```python
"""Shared test fixtures."""
import pytest


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Enable loading of the custom_components/ integration in tests."""
    yield
```

- [ ] **Step 4: Write a smoke test `tests/test_harness.py`**

```python
def test_harness_runs():
    assert True
```

- [ ] **Step 5: Run it**

Run: `poetry run pytest tests/test_harness.py -v`
Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add pyproject.toml poetry.lock tests/conftest.py tests/test_harness.py
git commit -m "chore: set up dev tooling and HA test harness"
```

---

### Task 2: Constants & response parser

**Files:**
- Create: `custom_components/easiwise/const.py`
- Create: `custom_components/easiwise/api.py`
- Create: `tests/test_api_parser.py`

**Interfaces:**
- Produces: `const.DOMAIN`, `const.CONF_SSID`, `const.DEFAULT_SCAN_INTERVAL`, `const.MIN_TEMP`, `const.MAX_TEMP`, `const.SLOW_POLL_EVERY`, `const.POST_WRITE_DELAY`, `const.STRING_FIELDS`.
- Produces: `api._coerce(raw: dict[str, str]) -> dict[str, Any]` — casts numeric strings to `int`, leaves `STRING_FIELDS` as `str`, leaves non-numeric as-is.

- [ ] **Step 1: Write the failing test `tests/test_api_parser.py`**

```python
from custom_components.easiwise.api import _coerce


def test_coerce_casts_numbers_and_keeps_bitmaps():
    raw = {"GT": "53", "Bst": "1", "Hst": "0000000000", "name": "abc"}
    assert _coerce(raw) == {"GT": 53, "Bst": 1, "Hst": "0000000000", "name": "abc"}
```

- [ ] **Step 2: Run test to verify it fails**

Run: `poetry run pytest tests/test_api_parser.py -v`
Expected: FAIL with `ModuleNotFoundError`/`ImportError`.

- [ ] **Step 3: Write `custom_components/easiwise/const.py`**

```python
"""Constants for the EasiWise integration."""

DOMAIN = "easiwise"

CONF_SSID = "ssid"

DEFAULT_SCAN_INTERVAL = 30  # seconds
SLOW_POLL_EVERY = 10        # fetch /timer + /energy every Nth /index poll
POST_WRITE_DELAY = 3        # seconds to wait before re-polling after a write

MIN_TEMP = 45
MAX_TEMP = 85

# Fields whose value must stay a string (bitmap-style, leading zeros matter).
STRING_FIELDS = {"Hst", "Hed"}
```

- [ ] **Step 4: Write `custom_components/easiwise/api.py` (parser only for now)**

```python
"""Client for the EasiWise geyser local HTTP API."""
from __future__ import annotations

from typing import Any

from .const import STRING_FIELDS


def _coerce(raw: dict[str, str]) -> dict[str, Any]:
    """Cast numeric string values to int; keep STRING_FIELDS and non-numeric as-is."""
    out: dict[str, Any] = {}
    for key, value in raw.items():
        if key in STRING_FIELDS:
            out[key] = value
            continue
        try:
            out[key] = int(value)
        except (TypeError, ValueError):
            out[key] = value
    return out
```

- [ ] **Step 5: Run test to verify it passes**

Run: `poetry run pytest tests/test_api_parser.py -v`
Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add custom_components/easiwise/const.py custom_components/easiwise/api.py tests/test_api_parser.py
git commit -m "feat: add constants and JSON response parser"
```

---

### Task 3: API client HTTP methods

**Files:**
- Modify: `custom_components/easiwise/api.py`
- Create: `tests/test_api_client.py`

**Interfaces:**
- Produces: `class EasiWiseClient(session: aiohttp.ClientSession, host: str)` with:
  - `async_get_index() -> dict[str, Any]`
  - `async_get_timer() -> dict[str, Any]`
  - `async_get_energy() -> dict[str, Any]`
  - `async_set_temp(temp: int) -> None` → `POST /settemp?GBT=`
  - `async_toggle_boost() -> None` → `POST /boost`
  - `async_toggle_holiday() -> None` → `POST /holiday`
  - `async_set_ado(on: bool) -> None` → `POST /save?ado=0|1`
  - `async_set_tariff(cents: int) -> None` → `POST /save?tar=`
  - `async_set_timer_times(params: dict[str, int]) -> None` → `POST /settimer?...`
  - `async_set_timer_temps(params: dict[str, int]) -> None` → `POST /settimer?...`

- [ ] **Step 1: Write the failing test `tests/test_api_client.py`**

```python
import pytest
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from custom_components.easiwise.api import EasiWiseClient


async def test_get_index_parses_json(hass, aioclient_mock):
    aioclient_mock.get(
        "http://192.168.4.1/index",
        json={"GT": "53", "Bst": "1", "Hst": "0000000000"},
    )
    client = EasiWiseClient(async_get_clientsession(hass), "192.168.4.1")
    data = await client.async_get_index()
    assert data == {"GT": 53, "Bst": 1, "Hst": "0000000000"}


async def test_set_temp_posts_query_param(hass, aioclient_mock):
    aioclient_mock.post("http://192.168.4.1/settemp", text="")
    client = EasiWiseClient(async_get_clientsession(hass), "192.168.4.1")
    await client.async_set_temp(60)
    assert aioclient_mock.mock_calls[0][1].query["GBT"] == "60"


async def test_set_ado_off_sends_zero(hass, aioclient_mock):
    aioclient_mock.post("http://192.168.4.1/save", text="")
    client = EasiWiseClient(async_get_clientsession(hass), "192.168.4.1")
    await client.async_set_ado(False)
    assert aioclient_mock.mock_calls[0][1].query["ado"] == "0"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `poetry run pytest tests/test_api_client.py -v`
Expected: FAIL with `ImportError` (no `EasiWiseClient`).

- [ ] **Step 3: Extend `custom_components/easiwise/api.py`**

Add imports at top and the class below `_coerce`:

```python
import aiohttp


class EasiWiseClient:
    """Thin async wrapper over the geyser's HTTP endpoints."""

    def __init__(self, session: aiohttp.ClientSession, host: str) -> None:
        self._session = session
        self._base = f"http://{host}"

    async def _get(self, path: str) -> dict[str, Any]:
        async with self._session.get(f"{self._base}{path}") as resp:
            resp.raise_for_status()
            # Embedded server may send a wrong/missing content-type.
            return _coerce(await resp.json(content_type=None))

    async def _post(self, path: str, params: dict[str, int] | None = None) -> None:
        async with self._session.post(f"{self._base}{path}", params=params) as resp:
            resp.raise_for_status()

    async def async_get_index(self) -> dict[str, Any]:
        return await self._get("/index")

    async def async_get_timer(self) -> dict[str, Any]:
        return await self._get("/timer")

    async def async_get_energy(self) -> dict[str, Any]:
        return await self._get("/energy")

    async def async_set_temp(self, temp: int) -> None:
        await self._post("/settemp", {"GBT": temp})

    async def async_toggle_boost(self) -> None:
        await self._post("/boost")

    async def async_toggle_holiday(self) -> None:
        await self._post("/holiday")

    async def async_set_ado(self, on: bool) -> None:
        await self._post("/save", {"ado": 1 if on else 0})

    async def async_set_tariff(self, cents: int) -> None:
        await self._post("/save", {"tar": cents})

    async def async_set_timer_times(self, params: dict[str, int]) -> None:
        await self._post("/settimer", params)

    async def async_set_timer_temps(self, params: dict[str, int]) -> None:
        await self._post("/settimer", params)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `poetry run pytest tests/test_api_client.py -v`
Expected: 3 PASS.

- [ ] **Step 5: Commit**

```bash
git add custom_components/easiwise/api.py tests/test_api_client.py
git commit -m "feat: add EasiWiseClient HTTP methods"
```

---

### Task 4: Coordinator (polling + write actions) + shared fixtures

**Files:**
- Create: `custom_components/easiwise/coordinator.py`
- Modify: `tests/conftest.py`
- Create: `tests/test_coordinator.py`

**Interfaces:**
- Consumes: `EasiWiseClient` (Task 3).
- Produces: `class EasiwiseDataUpdateCoordinator(DataUpdateCoordinator)`:
  - `__init__(hass, entry, client, scan_interval: int)`; attribute `.client`.
  - `data` shape: `{"index": {...}, "timer": {...}, "energy": {...}}`.
  - `async_set_temp(temp: int)`, `async_set_boost(on: bool)`, `async_set_holiday(on: bool)`, `async_set_ado(on: bool)`, `async_set_tariff_rand(rand: float)`, `async_set_slot_time(slot: int, *, on: time | None = None, off: time | None = None)`, `async_set_slot_temp(slot: int, temp: int)`.
- Produces (test fixtures in `conftest.py`): `SAMPLE_INDEX`, `SAMPLE_TIMER`, `SAMPLE_ENERGY` (raw string dicts), `FakeClient`, and an async `coordinator` fixture.

- [ ] **Step 1: Add shared fixtures to `tests/conftest.py`**

Append:

```python
from datetime import time  # noqa: E402

import pytest  # noqa: E402
from pytest_homeassistant_custom_component.common import MockConfigEntry  # noqa: E402

from custom_components.easiwise.api import _coerce  # noqa: E402
from custom_components.easiwise.const import CONF_SSID, DOMAIN  # noqa: E402
from custom_components.easiwise.coordinator import EasiwiseDataUpdateCoordinator  # noqa: E402
from homeassistant.const import CONF_HOST  # noqa: E402

SAMPLE_INDEX = {
    "hh": "22", "mm": "30", "DD": "4", "MM": "7", "YY": "26",
    "GT": "53", "GBT": "58", "ST": "0", "Bst": "1", "Hol": "0",
    "SEE": "1", "WLE": "0", "WVS": "0", "GTE": "0", "EME": "0",
    "OTE": "0", "SPE": "0", "S1E": "0", "S2E": "0", "GON": "0",
    "ADO": "0", "Vem": "0", "Vel": "10", "UPD": "0", "PV": "0",
    "Hst": "0000000000", "Hed": "0000000000",
}
SAMPLE_TIMER = {
    "T1hn": "4", "T1mn": "30", "T1hf": "7", "T1mf": "0", "T1t": "60",
    "T2hn": "17", "T2mn": "0", "T2hf": "20", "T2mf": "0", "T2t": "60",
    "T3hn": "5", "T3mn": "30", "T3hf": "8", "T3mf": "0", "T3t": "55",
    "T4hn": "17", "T4mn": "0", "T4hf": "20", "T4mf": "0", "T4t": "55",
}
SAMPLE_ENERGY = {**{f"D{n}": str(n) for n in range(1, 32)}, "TA": "303"}


class FakeClient:
    """In-memory stand-in for EasiWiseClient."""

    def __init__(self, index, timer, energy):
        self._index, self._timer, self._energy = index, timer, energy
        self.calls: list[tuple] = []

    async def async_get_index(self):
        return dict(self._index)

    async def async_get_timer(self):
        return dict(self._timer)

    async def async_get_energy(self):
        return dict(self._energy)

    async def async_set_temp(self, temp):
        self.calls.append(("set_temp", temp))

    async def async_toggle_boost(self):
        self.calls.append(("toggle_boost",))

    async def async_toggle_holiday(self):
        self.calls.append(("toggle_holiday",))

    async def async_set_ado(self, on):
        self.calls.append(("set_ado", on))

    async def async_set_tariff(self, cents):
        self.calls.append(("set_tariff", cents))

    async def async_set_timer_times(self, params):
        self.calls.append(("times", params))

    async def async_set_timer_temps(self, params):
        self.calls.append(("temps", params))


@pytest.fixture
async def coordinator(hass):
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_HOST: "192.168.4.1", CONF_SSID: "EasiWise-1234"},
        unique_id="EasiWise-1234",
    )
    entry.add_to_hass(hass)
    client = FakeClient(_coerce(SAMPLE_INDEX), _coerce(SAMPLE_TIMER), _coerce(SAMPLE_ENERGY))
    coord = EasiwiseDataUpdateCoordinator(hass, entry, client, 30)
    await coord.async_config_entry_first_refresh()
    yield coord
    # Writes schedule a delayed refresh; cancel it so no timer lingers past the test.
    coord.cancel_pending_refresh()
```

- [ ] **Step 2: Write the failing test `tests/test_coordinator.py`**

```python
from datetime import time

import pytest
from homeassistant.exceptions import HomeAssistantError


async def test_first_refresh_populates_all_sections(coordinator):
    assert coordinator.data["index"]["GT"] == 53
    assert coordinator.data["timer"]["T1hn"] == 4
    assert coordinator.data["energy"]["TA"] == 303


async def test_set_boost_only_toggles_when_needed(coordinator):
    # Sample has Bst=1 (on). Asking for on => no toggle.
    await coordinator.async_set_boost(True)
    assert ("toggle_boost",) not in coordinator.client.calls
    # Asking for off => toggle.
    await coordinator.async_set_boost(False)
    assert ("toggle_boost",) in coordinator.client.calls


async def test_set_ado_is_explicit(coordinator):
    await coordinator.async_set_ado(True)
    assert ("set_ado", True) in coordinator.client.calls


async def test_slot_time_rejects_off_before_on(coordinator):
    with pytest.raises(HomeAssistantError):
        await coordinator.async_set_slot_time(1, on=time(8, 0), off=time(7, 0))
    assert not any(c[0] == "times" for c in coordinator.client.calls)


async def test_slot_time_valid_writes_all_four_slots(coordinator):
    await coordinator.async_set_slot_time(1, on=time(5, 0))
    call = next(c for c in coordinator.client.calls if c[0] == "times")
    params = call[1]
    assert params["T1hn"] == 5 and params["T1mn"] == 0
    # all four slots present
    assert {f"T{s}hf" for s in (1, 2, 3, 4)} <= set(params)


async def test_set_tariff_rand_converts_to_cents(coordinator):
    await coordinator.async_set_tariff_rand(3.03)
    assert ("set_tariff", 303) in coordinator.client.calls
```

- [ ] **Step 3: Run test to verify it fails**

Run: `poetry run pytest tests/test_coordinator.py -v`
Expected: FAIL (`ImportError` — no coordinator module).

- [ ] **Step 4: Write `custom_components/easiwise/coordinator.py`**

```python
"""DataUpdateCoordinator for EasiWise."""
from __future__ import annotations

import logging
from datetime import time, timedelta
from typing import Any

from aiohttp import ClientError
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import EasiWiseClient
from .const import DOMAIN, POST_WRITE_DELAY, SLOW_POLL_EVERY

_LOGGER = logging.getLogger(__name__)


class EasiwiseDataUpdateCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Polls the geyser and centralises writes."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        client: EasiWiseClient,
        scan_interval: int,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=timedelta(seconds=scan_interval),
            config_entry=entry,
        )
        self.client = client
        self._poll_count = 0
        self._timer: dict[str, Any] = {}
        self._energy: dict[str, Any] = {}
        self._refresh_unsub = None

    async def _async_update_data(self) -> dict[str, Any]:
        try:
            index = await self.client.async_get_index()
            if self._poll_count % SLOW_POLL_EVERY == 0:
                self._timer = await self.client.async_get_timer()
                self._energy = await self.client.async_get_energy()
        except ClientError as err:
            raise UpdateFailed(f"Error communicating with EasiWise: {err}") from err
        self._poll_count += 1
        return {"index": index, "timer": self._timer, "energy": self._energy}

    def _schedule_refresh(self) -> None:
        """Re-poll after a short delay (writes return no state; effects lag one cycle).

        Cancellable + tracked so tests (and unload) don't leave a lingering timer.
        """
        if self._refresh_unsub is not None:
            self._refresh_unsub()
        self._refresh_unsub = async_call_later(
            self.hass, POST_WRITE_DELAY, self._async_delayed_refresh
        )

    async def _async_delayed_refresh(self, _now) -> None:
        self._refresh_unsub = None
        await self.async_request_refresh()

    def cancel_pending_refresh(self) -> None:
        """Cancel a scheduled post-write refresh, if any."""
        if self._refresh_unsub is not None:
            self._refresh_unsub()
            self._refresh_unsub = None

    # --- write actions -----------------------------------------------------

    async def async_set_temp(self, temp: int) -> None:
        await self.client.async_set_temp(temp)
        self._schedule_refresh()

    async def async_set_boost(self, on: bool) -> None:
        if bool(self.data["index"]["Bst"]) != on:
            await self.client.async_toggle_boost()
        self._schedule_refresh()

    async def async_set_holiday(self, on: bool) -> None:
        if bool(self.data["index"]["Hol"]) != on:
            await self.client.async_toggle_holiday()
        self._schedule_refresh()

    async def async_set_ado(self, on: bool) -> None:
        await self.client.async_set_ado(on)
        self._schedule_refresh()

    async def async_set_tariff_rand(self, rand: float) -> None:
        await self.client.async_set_tariff(round(rand * 100))
        self._schedule_refresh()

    async def async_set_slot_temp(self, slot: int, temp: int) -> None:
        current = dict(self.data["timer"])
        current[f"T{slot}t"] = temp
        params = {f"T{s}t": current[f"T{s}t"] for s in (1, 2, 3, 4)}
        await self.client.async_set_timer_temps(params)
        self._schedule_refresh()

    async def async_set_slot_time(
        self, slot: int, *, on: time | None = None, off: time | None = None
    ) -> None:
        current = dict(self.data["timer"])
        if on is not None:
            current[f"T{slot}hn"], current[f"T{slot}mn"] = on.hour, on.minute
        if off is not None:
            current[f"T{slot}hf"], current[f"T{slot}mf"] = off.hour, off.minute
        on_min = current[f"T{slot}hn"] * 60 + current[f"T{slot}mn"]
        off_min = current[f"T{slot}hf"] * 60 + current[f"T{slot}mf"]
        if off_min <= on_min:
            raise HomeAssistantError("Timer off-time must be after on-time")
        params = {
            f"T{s}{field}": current[f"T{s}{field}"]
            for s in (1, 2, 3, 4)
            for field in ("hn", "mn", "hf", "mf")
        }
        await self.client.async_set_timer_times(params)
        self._schedule_refresh()
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `poetry run pytest tests/test_coordinator.py -v`
Expected: 6 PASS.

- [ ] **Step 6: Commit**

```bash
git add custom_components/easiwise/coordinator.py tests/conftest.py tests/test_coordinator.py
git commit -m "feat: add coordinator with polling and write actions"
```

---

### Task 5: Config flow, strings, manifest

**Files:**
- Create: `custom_components/easiwise/config_flow.py`
- Modify: `custom_components/easiwise/manifest.json`
- Create: `custom_components/easiwise/strings.json`
- Create: `custom_components/easiwise/translations/en.json`
- Create: `tests/test_config_flow.py`

**Interfaces:**
- Consumes: `EasiWiseClient` (Task 3).
- Produces: `class EasiwiseConfigFlow(ConfigFlow, domain=DOMAIN)` with `async_step_user`; `class EasiwiseOptionsFlow(OptionsFlow)` with `async_step_init` (fields `CONF_HOST`, `CONF_SCAN_INTERVAL`).

- [ ] **Step 1: Add `config_flow: true` to `manifest.json`**

Result should read:

```json
{
  "domain": "easiwise",
  "name": "EasiWise Geyser",
  "version": "0.1.0",
  "config_flow": true,
  "documentation": "https://github.com/johanrbothma/easiwise-ha",
  "issue_tracker": "https://github.com/johanrbothma/easiwise-ha/issues",
  "codeowners": ["@johanrbothma"],
  "iot_class": "local_polling",
  "requirements": []
}
```

- [ ] **Step 2: Write the failing test `tests/test_config_flow.py`**

```python
from unittest.mock import patch

from homeassistant.config_entries import SOURCE_USER
from homeassistant.const import CONF_HOST
from homeassistant.data_entry_flow import FlowResultType

from custom_components.easiwise.const import CONF_SSID, DOMAIN


async def test_user_flow_success(hass):
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["type"] == FlowResultType.FORM

    with patch(
        "custom_components.easiwise.config_flow.EasiWiseClient.async_get_index",
        return_value={"GT": 50},
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_HOST: "192.168.4.1", CONF_SSID: "EasiWise-1234"},
        )

    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert result["title"] == "EasiWise-1234"
    assert result["data"] == {CONF_HOST: "192.168.4.1", CONF_SSID: "EasiWise-1234"}


async def test_user_flow_cannot_connect(hass):
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    with patch(
        "custom_components.easiwise.config_flow.EasiWiseClient.async_get_index",
        side_effect=ConnectionError,
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_HOST: "1.2.3.4", CONF_SSID: "EasiWise-1234"},
        )
    assert result["type"] == FlowResultType.FORM
    assert result["errors"] == {"base": "cannot_connect"}
```

- [ ] **Step 3: Run test to verify it fails**

Run: `poetry run pytest tests/test_config_flow.py -v`
Expected: FAIL (`ImportError` — no config_flow).

- [ ] **Step 4: Write `custom_components/easiwise/config_flow.py`**

```python
"""Config and options flow for EasiWise."""
from __future__ import annotations

import asyncio
from typing import Any

import voluptuous as vol
from aiohttp import ClientError
from homeassistant.config_entries import (
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.const import CONF_HOST, CONF_SCAN_INTERVAL
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import EasiWiseClient
from .const import CONF_SSID, DEFAULT_SCAN_INTERVAL, DOMAIN

STEP_USER_SCHEMA = vol.Schema(
    {vol.Required(CONF_HOST): str, vol.Required(CONF_SSID): str}
)


class EasiwiseConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for EasiWise."""

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            await self.async_set_unique_id(user_input[CONF_SSID])
            self._abort_if_unique_id_configured()
            client = EasiWiseClient(
                async_get_clientsession(self.hass), user_input[CONF_HOST]
            )
            try:
                await client.async_get_index()
            except (ClientError, ConnectionError, asyncio.TimeoutError):
                errors["base"] = "cannot_connect"
            else:
                return self.async_create_entry(
                    title=user_input[CONF_SSID], data=user_input
                )
        return self.async_show_form(
            step_id="user", data_schema=STEP_USER_SCHEMA, errors=errors
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry) -> OptionsFlow:
        return EasiwiseOptionsFlow()


class EasiwiseOptionsFlow(OptionsFlow):
    """Handle options (host + scan interval)."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)
        entry = self.config_entry
        schema = vol.Schema(
            {
                vol.Required(
                    CONF_HOST,
                    default=entry.options.get(CONF_HOST, entry.data[CONF_HOST]),
                ): str,
                vol.Required(
                    CONF_SCAN_INTERVAL,
                    default=entry.options.get(
                        CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL
                    ),
                ): int,
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)
```

- [ ] **Step 5: Write `custom_components/easiwise/strings.json`**

```json
{
  "config": {
    "step": {
      "user": {
        "description": "Enter the geyser's IP (via your network bridge) and its hotspot SSID. The SSID is used as the device's stable identity.",
        "data": {
          "host": "Host / IP address",
          "ssid": "Hotspot SSID"
        }
      }
    },
    "error": {
      "cannot_connect": "Failed to connect. Check the bridge and that the IP is reachable."
    },
    "abort": {
      "already_configured": "This geyser is already configured."
    }
  },
  "options": {
    "step": {
      "init": {
        "data": {
          "host": "Host / IP address",
          "scan_interval": "Polling interval (seconds)"
        }
      }
    }
  }
}
```

- [ ] **Step 6: Copy strings to `custom_components/easiwise/translations/en.json`**

Run: `mkdir -p custom_components/easiwise/translations && cp custom_components/easiwise/strings.json custom_components/easiwise/translations/en.json`
Expected: `en.json` exists identical to `strings.json`.

- [ ] **Step 7: Run tests to verify they pass**

Run: `poetry run pytest tests/test_config_flow.py -v`
Expected: 2 PASS.

- [ ] **Step 8: Commit**

```bash
git add custom_components/easiwise/config_flow.py custom_components/easiwise/manifest.json custom_components/easiwise/strings.json custom_components/easiwise/translations/en.json tests/test_config_flow.py
git commit -m "feat: add config and options flow"
```

---

### Task 6: Integration setup, unload, and entity base

**Files:**
- Modify: `custom_components/easiwise/__init__.py`
- Create: `custom_components/easiwise/entity.py`
- Create: `tests/test_init.py`

**Interfaces:**
- Consumes: coordinator (Task 4), config flow (Task 5).
- Produces: `async_setup_entry`, `async_unload_entry`, `PLATFORMS`. Stores coordinator at `hass.data[DOMAIN][entry.entry_id]`.
- Produces: `class EasiwiseEntity(CoordinatorEntity[EasiwiseDataUpdateCoordinator])` with `_attr_has_entity_name = True`, device info keyed on SSID, and a `_index`/`_timer`/`_energy` convenience.

- [ ] **Step 1: Write the failing test `tests/test_init.py`**

```python
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_HOST
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.easiwise.const import CONF_SSID, DOMAIN
from tests.conftest import SAMPLE_ENERGY, SAMPLE_INDEX, SAMPLE_TIMER


async def test_setup_and_unload(hass, aioclient_mock):
    aioclient_mock.get("http://192.168.4.1/index", json=SAMPLE_INDEX)
    aioclient_mock.get("http://192.168.4.1/timer", json=SAMPLE_TIMER)
    aioclient_mock.get("http://192.168.4.1/energy", json=SAMPLE_ENERGY)

    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_HOST: "192.168.4.1", CONF_SSID: "EasiWise-1234"},
        unique_id="EasiWise-1234",
    )
    entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    assert DOMAIN in hass.data and entry.entry_id in hass.data[DOMAIN]

    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.NOT_LOADED
```

- [ ] **Step 2: Run test to verify it fails**

Run: `poetry run pytest tests/test_init.py -v`
Expected: FAIL (setup returns nothing / no platforms).

- [ ] **Step 3: Write `custom_components/easiwise/__init__.py`**

```python
"""EasiWise geyser custom integration for Home Assistant."""
from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_SCAN_INTERVAL, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import EasiWiseClient
from .const import DEFAULT_SCAN_INTERVAL, DOMAIN
from .coordinator import EasiwiseDataUpdateCoordinator

PLATFORMS: list[Platform] = [
    Platform.WATER_HEATER,
    Platform.SWITCH,
    Platform.NUMBER,
    Platform.TIME,
    Platform.SENSOR,
    Platform.BINARY_SENSOR,
]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    host = entry.options.get(CONF_HOST, entry.data[CONF_HOST])
    scan_interval = entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)

    client = EasiWiseClient(async_get_clientsession(hass), host)
    coordinator = EasiwiseDataUpdateCoordinator(hass, entry, client, scan_interval)
    await coordinator.async_config_entry_first_refresh()

    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    return True


async def _async_reload(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        coordinator = hass.data[DOMAIN].pop(entry.entry_id)
        coordinator.cancel_pending_refresh()
    return unload_ok
```

- [ ] **Step 4: Write `custom_components/easiwise/entity.py`**

```python
"""Base entity for EasiWise."""
from __future__ import annotations

from typing import Any

from homeassistant.helpers.device_info import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_SSID, DOMAIN
from .coordinator import EasiwiseDataUpdateCoordinator


class EasiwiseEntity(CoordinatorEntity[EasiwiseDataUpdateCoordinator]):
    """Common device info + data accessors."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: EasiwiseDataUpdateCoordinator) -> None:
        super().__init__(coordinator)
        ssid = coordinator.config_entry.data[CONF_SSID]
        self._ssid = ssid
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, ssid)},
            name="EasiWise Geyser",
            manufacturer="EasiWise",
            model="Smart Geyser Controller",
            sw_version=str(coordinator.data["index"].get("Vel", "")),
        )

    @property
    def _index(self) -> dict[str, Any]:
        return self.coordinator.data["index"]

    @property
    def _timer(self) -> dict[str, Any]:
        return self.coordinator.data["timer"]

    @property
    def _energy(self) -> dict[str, Any]:
        return self.coordinator.data["energy"]
```

- [ ] **Step 5: Run test to verify it passes**

Run: `poetry run pytest tests/test_init.py -v`
Expected: PASS. (Platforms have no entities yet; setup still loads.)

- [ ] **Step 6: Commit**

```bash
git add custom_components/easiwise/__init__.py custom_components/easiwise/entity.py tests/test_init.py
git commit -m "feat: add entry setup/unload and base entity"
```

---

### Task 7: water_heater entity

**Files:**
- Create: `custom_components/easiwise/water_heater.py`
- Create: `tests/test_water_heater.py`

**Interfaces:**
- Consumes: `EasiwiseEntity` (Task 6), coordinator actions (Task 4).
- Produces: `async_setup_entry` adding one `EasiwiseWaterHeater`; class exposes `current_temperature`, `target_temperature`, `current_operation` (`"normal"`/`"boost"`), `operation_list`, `is_away_mode_on`.

- [ ] **Step 1: Write the failing test `tests/test_water_heater.py`**

```python
from custom_components.easiwise.water_heater import EasiwiseWaterHeater


def test_reads_state(coordinator):
    wh = EasiwiseWaterHeater(coordinator)
    assert wh.current_temperature == 53
    assert wh.target_temperature == 58
    assert wh.current_operation == "boost"  # Bst=1 in sample
    assert wh.is_away_mode_on is False      # Hol=0 in sample
    assert wh.min_temp == 45 and wh.max_temp == 85


async def test_set_temperature(coordinator):
    wh = EasiwiseWaterHeater(coordinator)
    await wh.async_set_temperature(temperature=62)
    assert ("set_temp", 62) in coordinator.client.calls


async def test_set_operation_mode_normal_toggles_boost_off(coordinator):
    wh = EasiwiseWaterHeater(coordinator)
    await wh.async_set_operation_mode("normal")  # Bst=1 -> needs toggle
    assert ("toggle_boost",) in coordinator.client.calls


async def test_away_on_toggles_holiday(coordinator):
    wh = EasiwiseWaterHeater(coordinator)
    await wh.async_turn_away_mode_on()  # Hol=0 -> needs toggle
    assert ("toggle_holiday",) in coordinator.client.calls
```

- [ ] **Step 2: Run test to verify it fails**

Run: `poetry run pytest tests/test_water_heater.py -v`
Expected: FAIL (`ImportError`).

- [ ] **Step 3: Write `custom_components/easiwise/water_heater.py`**

```python
"""Water heater platform for EasiWise."""
from __future__ import annotations

from homeassistant.components.water_heater import (
    WaterHeaterEntity,
    WaterHeaterEntityFeature,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import ATTR_TEMPERATURE, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN, MAX_TEMP, MIN_TEMP
from .entity import EasiwiseEntity

MODE_NORMAL = "normal"
MODE_BOOST = "boost"


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([EasiwiseWaterHeater(coordinator)])


class EasiwiseWaterHeater(EasiwiseEntity, WaterHeaterEntity):
    """Unified geyser control."""

    _attr_name = None  # use the device name
    _attr_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_operation_list = [MODE_NORMAL, MODE_BOOST]
    _attr_min_temp = MIN_TEMP
    _attr_max_temp = MAX_TEMP
    _attr_supported_features = (
        WaterHeaterEntityFeature.TARGET_TEMPERATURE
        | WaterHeaterEntityFeature.OPERATION_MODE
        | WaterHeaterEntityFeature.AWAY_MODE
    )

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{self._ssid}_water_heater"

    @property
    def current_temperature(self) -> float:
        return self._index["GT"]

    @property
    def target_temperature(self) -> float:
        return self._index["GBT"]

    @property
    def current_operation(self) -> str:
        return MODE_BOOST if self._index["Bst"] else MODE_NORMAL

    @property
    def is_away_mode_on(self) -> bool:
        return bool(self._index["Hol"])

    async def async_set_temperature(self, **kwargs) -> None:
        await self.coordinator.async_set_temp(int(kwargs[ATTR_TEMPERATURE]))

    async def async_set_operation_mode(self, operation_mode: str) -> None:
        await self.coordinator.async_set_boost(operation_mode == MODE_BOOST)

    async def async_turn_away_mode_on(self) -> None:
        await self.coordinator.async_set_holiday(True)

    async def async_turn_away_mode_off(self) -> None:
        await self.coordinator.async_set_holiday(False)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `poetry run pytest tests/test_water_heater.py -v`
Expected: 4 PASS.

- [ ] **Step 5: Commit**

```bash
git add custom_components/easiwise/water_heater.py tests/test_water_heater.py
git commit -m "feat: add water_heater entity"
```

---

### Task 8: switch entities (boost, holiday, ADO)

**Files:**
- Create: `custom_components/easiwise/switch.py`
- Create: `tests/test_switch.py`

**Interfaces:**
- Consumes: `EasiwiseEntity`, coordinator actions.
- Produces: `async_setup_entry` adding three switches with unique_id suffixes `boost`, `holiday`, `ado`.

- [ ] **Step 1: Write the failing test `tests/test_switch.py`**

```python
from custom_components.easiwise.switch import async_get_switches


def _by_suffix(coordinator, suffix):
    return next(s for s in async_get_switches(coordinator) if s.unique_id.endswith(suffix))


def test_boost_reflects_state(coordinator):
    assert _by_suffix(coordinator, "boost").is_on is True   # Bst=1


def test_holiday_reflects_state(coordinator):
    assert _by_suffix(coordinator, "holiday").is_on is False  # Hol=0


async def test_ado_turn_on_is_explicit(coordinator):
    await _by_suffix(coordinator, "ado").async_turn_on()
    assert ("set_ado", True) in coordinator.client.calls


async def test_boost_turn_off_toggles(coordinator):
    await _by_suffix(coordinator, "boost").async_turn_off()  # Bst=1 -> toggle
    assert ("toggle_boost",) in coordinator.client.calls
```

- [ ] **Step 2: Run test to verify it fails**

Run: `poetry run pytest tests/test_switch.py -v`
Expected: FAIL (`ImportError`).

- [ ] **Step 3: Write `custom_components/easiwise/switch.py`**

```python
"""Switch platform for EasiWise."""
from __future__ import annotations

from collections.abc import Callable, Coroutine
from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .coordinator import EasiwiseDataUpdateCoordinator
from .entity import EasiwiseEntity


class EasiwiseSwitch(EasiwiseEntity, SwitchEntity):
    """A geyser boolean control."""

    def __init__(
        self,
        coordinator: EasiwiseDataUpdateCoordinator,
        *,
        key: str,
        name: str,
        field: str,
        setter: Callable[[bool], Coroutine[Any, Any, None]],
    ) -> None:
        super().__init__(coordinator)
        self._field = field
        self._setter = setter
        self._attr_name = name
        self._attr_unique_id = f"{self._ssid}_{key}"

    @property
    def is_on(self) -> bool:
        return bool(self._index[self._field])

    async def async_turn_on(self, **kwargs) -> None:
        await self._setter(True)

    async def async_turn_off(self, **kwargs) -> None:
        await self._setter(False)


def async_get_switches(
    coordinator: EasiwiseDataUpdateCoordinator,
) -> list[EasiwiseSwitch]:
    return [
        EasiwiseSwitch(
            coordinator, key="boost", name="Boost", field="Bst",
            setter=coordinator.async_set_boost,
        ),
        EasiwiseSwitch(
            coordinator, key="holiday", name="Holiday", field="Hol",
            setter=coordinator.async_set_holiday,
        ),
        EasiwiseSwitch(
            coordinator, key="ado", name="Auto drop-out", field="ADO",
            setter=coordinator.async_set_ado,
        ),
    ]


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(async_get_switches(coordinator))
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `poetry run pytest tests/test_switch.py -v`
Expected: 4 PASS.

- [ ] **Step 5: Commit**

```bash
git add custom_components/easiwise/switch.py tests/test_switch.py
git commit -m "feat: add boost/holiday/ado switches"
```

---

### Task 9: number entities (tariff + slot temps)

**Files:**
- Create: `custom_components/easiwise/number.py`
- Create: `tests/test_number.py`

**Interfaces:**
- Consumes: `EasiwiseEntity`, `coordinator.async_set_tariff_rand`, `coordinator.async_set_slot_temp`.
- Produces: `async_get_numbers(coordinator) -> list`; unique_id suffixes `tariff`, `slot1_temp`..`slot4_temp`.

- [ ] **Step 1: Write the failing test `tests/test_number.py`**

```python
from custom_components.easiwise.number import async_get_numbers


def _by_suffix(coordinator, suffix):
    return next(n for n in async_get_numbers(coordinator) if n.unique_id.endswith(suffix))


def test_tariff_reads_rand(coordinator):
    # TA=303 cents -> R3.03
    assert _by_suffix(coordinator, "tariff").native_value == 3.03


def test_slot_temp_reads(coordinator):
    assert _by_suffix(coordinator, "slot1_temp").native_value == 60


async def test_tariff_set_converts_to_cents(coordinator):
    await _by_suffix(coordinator, "tariff").async_set_native_value(2.5)
    assert ("set_tariff", 250) in coordinator.client.calls


async def test_slot_temp_set(coordinator):
    await _by_suffix(coordinator, "slot2_temp").async_set_native_value(65)
    call = next(c for c in coordinator.client.calls if c[0] == "temps")
    assert call[1]["T2t"] == 65
```

- [ ] **Step 2: Run test to verify it fails**

Run: `poetry run pytest tests/test_number.py -v`
Expected: FAIL (`ImportError`).

- [ ] **Step 3: Write `custom_components/easiwise/number.py`**

```python
"""Number platform for EasiWise (tariff + per-slot target temps)."""
from __future__ import annotations

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN, MAX_TEMP, MIN_TEMP
from .coordinator import EasiwiseDataUpdateCoordinator
from .entity import EasiwiseEntity


class EasiwiseTariff(EasiwiseEntity, NumberEntity):
    """Electricity tariff in R/kWh (stored on device in cents)."""

    _attr_name = "Tariff"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_native_unit_of_measurement = "R/kWh"
    _attr_native_min_value = 0
    _attr_native_max_value = 20
    _attr_native_step = 0.01
    _attr_mode = NumberMode.BOX

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{self._ssid}_tariff"

    @property
    def native_value(self) -> float:
        return self._energy["TA"] / 100

    async def async_set_native_value(self, value: float) -> None:
        await self.coordinator.async_set_tariff_rand(value)


class EasiwiseSlotTemp(EasiwiseEntity, NumberEntity):
    """Target temperature for a timer slot."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_native_min_value = MIN_TEMP
    _attr_native_max_value = MAX_TEMP
    _attr_native_step = 1

    def __init__(self, coordinator, slot: int) -> None:
        super().__init__(coordinator)
        self._slot = slot
        self._attr_name = f"Slot {slot} temperature"
        self._attr_unique_id = f"{self._ssid}_slot{slot}_temp"

    @property
    def native_value(self) -> int:
        return self._timer[f"T{self._slot}t"]

    async def async_set_native_value(self, value: float) -> None:
        await self.coordinator.async_set_slot_temp(self._slot, int(value))


def async_get_numbers(coordinator: EasiwiseDataUpdateCoordinator) -> list[NumberEntity]:
    entities: list[NumberEntity] = [EasiwiseTariff(coordinator)]
    entities += [EasiwiseSlotTemp(coordinator, s) for s in (1, 2, 3, 4)]
    return entities


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(async_get_numbers(coordinator))
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `poetry run pytest tests/test_number.py -v`
Expected: 4 PASS.

- [ ] **Step 5: Commit**

```bash
git add custom_components/easiwise/number.py tests/test_number.py
git commit -m "feat: add tariff and slot-temperature number entities"
```

---

### Task 10: time entities (slot on/off)

**Files:**
- Create: `custom_components/easiwise/time.py`
- Create: `tests/test_time.py`

**Interfaces:**
- Consumes: `EasiwiseEntity`, `coordinator.async_set_slot_time`.
- Produces: `async_get_times(coordinator) -> list`; unique_id suffixes `slot{n}_on` / `slot{n}_off` for n=1..4.

- [ ] **Step 1: Write the failing test `tests/test_time.py`**

```python
from datetime import time

from custom_components.easiwise.time import async_get_times


def _by_suffix(coordinator, suffix):
    return next(t for t in async_get_times(coordinator) if t.unique_id.endswith(suffix))


def test_slot1_on_reads(coordinator):
    assert _by_suffix(coordinator, "slot1_on").native_value == time(4, 30)


def test_slot1_off_reads(coordinator):
    assert _by_suffix(coordinator, "slot1_off").native_value == time(7, 0)


async def test_set_slot1_on(coordinator):
    await _by_suffix(coordinator, "slot1_on").async_set_value(time(5, 0))
    call = next(c for c in coordinator.client.calls if c[0] == "times")
    assert call[1]["T1hn"] == 5 and call[1]["T1mn"] == 0
```

- [ ] **Step 2: Run test to verify it fails**

Run: `poetry run pytest tests/test_time.py -v`
Expected: FAIL (`ImportError`).

- [ ] **Step 3: Write `custom_components/easiwise/time.py`**

```python
"""Time platform for EasiWise (per-slot on/off times)."""
from __future__ import annotations

from datetime import time

from homeassistant.components.time import TimeEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .coordinator import EasiwiseDataUpdateCoordinator
from .entity import EasiwiseEntity


class EasiwiseSlotTime(EasiwiseEntity, TimeEntity):
    """A timer slot on- or off-time."""

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator, slot: int, edge: str) -> None:
        super().__init__(coordinator)
        self._slot = slot
        self._edge = edge  # "on" or "off"
        self._hkey = f"T{slot}{'hn' if edge == 'on' else 'hf'}"
        self._mkey = f"T{slot}{'mn' if edge == 'on' else 'mf'}"
        self._attr_name = f"Slot {slot} {edge}"
        self._attr_unique_id = f"{self._ssid}_slot{slot}_{edge}"

    @property
    def native_value(self) -> time:
        return time(self._timer[self._hkey], self._timer[self._mkey])

    async def async_set_value(self, value: time) -> None:
        if self._edge == "on":
            await self.coordinator.async_set_slot_time(self._slot, on=value)
        else:
            await self.coordinator.async_set_slot_time(self._slot, off=value)


def async_get_times(coordinator: EasiwiseDataUpdateCoordinator) -> list[TimeEntity]:
    return [
        EasiwiseSlotTime(coordinator, slot, edge)
        for slot in (1, 2, 3, 4)
        for edge in ("on", "off")
    ]


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(async_get_times(coordinator))
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `poetry run pytest tests/test_time.py -v`
Expected: 3 PASS.

- [ ] **Step 5: Commit**

```bash
git add custom_components/easiwise/time.py tests/test_time.py
git commit -m "feat: add per-slot on/off time entities"
```

---

### Task 11: sensor entities (temp, energy today, diagnostics)

**Files:**
- Create: `custom_components/easiwise/sensor.py`
- Create: `tests/test_sensor.py`

**Interfaces:**
- Consumes: `EasiwiseEntity`.
- Produces: `async_get_sensors(coordinator) -> list`; suffixes `temperature`, `energy_today`, and diagnostic `diag_<field>` for each of `Vem, UPD, PV, ST, Hst, Hed, Vel`.

- [ ] **Step 1: Write the failing test `tests/test_sensor.py`**

```python
from custom_components.easiwise.sensor import async_get_sensors


def _by_suffix(coordinator, suffix):
    return next(s for s in async_get_sensors(coordinator) if s.unique_id.endswith(suffix))


def test_temperature_sensor(coordinator):
    assert _by_suffix(coordinator, "temperature").native_value == 53


def test_energy_today_value_and_attrs(coordinator):
    sensor = _by_suffix(coordinator, "energy_today")
    # D1 assumed to be today (unconfirmed); sample D1="1".
    assert sensor.native_value == 1
    assert len(sensor.extra_state_attributes["daily"]) == 31


def test_diagnostic_disabled_by_default(coordinator):
    diag = _by_suffix(coordinator, "diag_Vel")
    assert diag.native_value == 10
    assert diag.entity_registry_enabled_default is False
```

- [ ] **Step 2: Run test to verify it fails**

Run: `poetry run pytest tests/test_sensor.py -v`
Expected: FAIL (`ImportError`).

- [ ] **Step 3: Write `custom_components/easiwise/sensor.py`**

```python
"""Sensor platform for EasiWise."""
from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory, UnitOfEnergy, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .coordinator import EasiwiseDataUpdateCoordinator
from .entity import EasiwiseEntity

# Never-changed / unknown fields, surfaced for reverse-engineering. Off by default.
DIAG_FIELDS = ("Vem", "UPD", "PV", "ST", "Hst", "Hed", "Vel")


class EasiwiseTemperature(EasiwiseEntity, SensorEntity):
    _attr_name = "Temperature"
    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{self._ssid}_temperature"

    @property
    def native_value(self) -> int:
        return self._index["GT"]


class EasiwiseEnergyToday(EasiwiseEntity, SensorEntity):
    """Today's kWh. NOTE: D-index-for-today is unconfirmed (assumed D1)."""

    _attr_name = "Energy today"
    _attr_device_class = SensorDeviceClass.ENERGY
    _attr_state_class = SensorStateClass.TOTAL_INCREASING
    _attr_native_unit_of_measurement = UnitOfEnergy.KILO_WATT_HOUR

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{self._ssid}_energy_today"

    @property
    def native_value(self) -> int:
        return self._energy["D1"]

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"daily": [self._energy[f"D{n}"] for n in range(1, 32)]}


class EasiwiseDiagSensor(EasiwiseEntity, SensorEntity):
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_entity_registry_enabled_default = False

    def __init__(self, coordinator, field: str) -> None:
        super().__init__(coordinator)
        self._field = field
        self._attr_name = field
        self._attr_unique_id = f"{self._ssid}_diag_{field}"

    @property
    def native_value(self) -> Any:
        return self._index.get(self._field)


def async_get_sensors(coordinator: EasiwiseDataUpdateCoordinator) -> list[SensorEntity]:
    entities: list[SensorEntity] = [
        EasiwiseTemperature(coordinator),
        EasiwiseEnergyToday(coordinator),
    ]
    entities += [EasiwiseDiagSensor(coordinator, f) for f in DIAG_FIELDS]
    return entities


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(async_get_sensors(coordinator))
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `poetry run pytest tests/test_sensor.py -v`
Expected: 3 PASS.

- [ ] **Step 5: Commit**

```bash
git add custom_components/easiwise/sensor.py tests/test_sensor.py
git commit -m "feat: add temperature, energy, and diagnostic sensors"
```

---

### Task 12: binary_sensor entities (heating, faults, solar-element)

**Files:**
- Create: `custom_components/easiwise/binary_sensor.py`
- Create: `tests/test_binary_sensor.py`

**Interfaces:**
- Consumes: `EasiwiseEntity`.
- Produces: `async_get_binary_sensors(coordinator) -> list`; `heating` enabled by default, fault/`SEE` sensors diagnostic + disabled by default.

- [ ] **Step 1: Write the failing test `tests/test_binary_sensor.py`**

```python
from custom_components.easiwise.binary_sensor import async_get_binary_sensors


def _by_suffix(coordinator, suffix):
    return next(
        b for b in async_get_binary_sensors(coordinator) if b.unique_id.endswith(suffix)
    )


def test_heating_enabled_by_default(coordinator):
    heating = _by_suffix(coordinator, "heating")
    assert heating.is_on is False  # GON=0
    assert heating.entity_registry_enabled_default is True


def test_fault_disabled_by_default(coordinator):
    leak = _by_suffix(coordinator, "fault_WLE")
    assert leak.is_on is False  # WLE=0
    assert leak.entity_registry_enabled_default is False
```

- [ ] **Step 2: Run test to verify it fails**

Run: `poetry run pytest tests/test_binary_sensor.py -v`
Expected: FAIL (`ImportError`).

- [ ] **Step 3: Write `custom_components/easiwise/binary_sensor.py`**

```python
"""Binary sensor platform for EasiWise."""
from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .coordinator import EasiwiseDataUpdateCoordinator
from .entity import EasiwiseEntity

# Guessed fault flags (see notes §5). Diagnostic, off by default.
FAULT_FIELDS = {
    "WLE": "Water leak",
    "WVS": "Water valve",
    "GTE": "Geyser temp sensor",
    "EME": "Element",
    "OTE": "Over-temperature",
    "SPE": "Solar panel",
    "S1E": "Sensor 1",
    "S2E": "Sensor 2",
    "SEE": "Solar element enabled",
}


class EasiwiseHeating(EasiwiseEntity, BinarySensorEntity):
    _attr_name = "Heating"
    _attr_device_class = BinarySensorDeviceClass.HEAT

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{self._ssid}_heating"

    @property
    def is_on(self) -> bool:
        return bool(self._index["GON"])


class EasiwiseFault(EasiwiseEntity, BinarySensorEntity):
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_entity_registry_enabled_default = False
    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    def __init__(self, coordinator, field: str, name: str) -> None:
        super().__init__(coordinator)
        self._field = field
        self._attr_name = name
        self._attr_unique_id = f"{self._ssid}_fault_{field}"

    @property
    def is_on(self) -> bool:
        return bool(self._index.get(self._field))


def async_get_binary_sensors(
    coordinator: EasiwiseDataUpdateCoordinator,
) -> list[BinarySensorEntity]:
    entities: list[BinarySensorEntity] = [EasiwiseHeating(coordinator)]
    entities += [
        EasiwiseFault(coordinator, field, name) for field, name in FAULT_FIELDS.items()
    ]
    return entities


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(async_get_binary_sensors(coordinator))
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `poetry run pytest tests/test_binary_sensor.py -v`
Expected: 2 PASS.

- [ ] **Step 5: Full suite + commit**

Run: `poetry run pytest -v`
Expected: all tests PASS.

```bash
git add custom_components/easiwise/binary_sensor.py tests/test_binary_sensor.py
git commit -m "feat: add heating and fault binary sensors"
```

---

### Task 13: README (hardware/network prerequisites + HACS) and final polish

**Files:**
- Modify: `README.md`

**Interfaces:** none (documentation).

- [ ] **Step 1: Write `README.md`**

```markdown
# EasiWise Geyser — Home Assistant integration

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

## Do not commit

Never commit `.flow`/`.har` captures or the hotspot SSID/password.
```

- [ ] **Step 2: Run the full test suite one last time**

Run: `poetry run pytest -v`
Expected: all PASS.

- [ ] **Step 3: Commit**

```bash
git add README.md
git commit -m "docs: add README with hardware bridge and HACS instructions"
```

- [ ] **Step 4: Tag the first release (for HACS)**

```bash
git tag v0.1.0
```
(Push the tag when ready to publish: `git push origin main --tags`.)

---

## Notes carried forward (verify on hardware, not blocking)

- D-index ordering (is `D1` today?) — affects `sensor.easiwise_energy_today`.
- Holiday→boost coupling reliability.
- Weekday/weekend slot mapping (future timer labelling).
- GBT range (assumed 45–85).
- Overnight timer windows (current `off > on` rule forbids them).
- Multiple `/save` params in one call; whether `/settimer` accepts partial writes.

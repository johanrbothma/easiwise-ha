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

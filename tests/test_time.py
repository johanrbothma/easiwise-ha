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

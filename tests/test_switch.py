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

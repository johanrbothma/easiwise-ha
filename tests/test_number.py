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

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

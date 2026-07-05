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

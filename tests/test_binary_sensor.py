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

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

"""Constants for the Victor Smart-Kill (Local) integration."""

DOMAIN = "victor_local"
MANUFACTURER = "VictorPest.com"

# Config / options keys
CONF_TRAP_ID = "trap_id"
CONF_TOKEN = "token"
CONF_NAME = "name"
CONF_PORT = "port"
CONF_FORWARD = "forward_upstream"
CONF_OFFLINE_HOURS = "offline_after_hours"

# Defaults
DEFAULT_PORT = 443
DEFAULT_FORWARD = False
# fw 2.x traps report roughly once a day; allow a margin before "offline".
DEFAULT_OFFLINE_HOURS = 30

# The hostname the trap connects to (used for the self-signed certificate SAN).
TRAP_HOSTNAMES = [
    "www.victorsmartkill.com",
    "www.victorsmarthost.com",
    "local.victorsmartkill.com",
]

# Dispatcher signal, formatted with the trap id.
SIGNAL_UPDATE = DOMAIN + "_update_{}"

# Event fired on the Home Assistant bus when a catch is detected.
EVENT_CATCH = DOMAIN + "_catch"

# Keys inside the shared data store.
DATA_SERVER = "server"
DATA_ENTRIES = "entries"
DATA_LOCK = "lock"

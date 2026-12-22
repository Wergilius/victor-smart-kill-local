"""Constants for the Victor Smart-Kill Local integration."""

DOMAIN = "victor_local"
MANUFACTURER = "VictorPest.com"

# Config / options keys
CONF_TRAP_ID = "trap_id"
CONF_TOKEN = "token"
CONF_NAME = "name"
CONF_PORT = "port"
CONF_FORWARD = "forward_upstream"
CONF_OFFLINE_HOURS = "offline_after_hours"
# The trap's serial (sticker / app). It is the username the trap sends when it
# re-authenticates, so it lets us hand the right token back.
CONF_SERIAL = "serial"
# The trap's own IP address, if the user wants to pin it. Re-authentication is
# only answered from a trap's known address (this one or the last reported one).
CONF_ADDRESS = "address"
# Entry kind. Trap entries have no kind (older entries) or KIND_TRAP; the one
# optional server entry runs the local server without any trap configured, so
# the first trap can be discovered.
CONF_KIND = "kind"
KIND_SERVER = "server"
KIND_TRAP = "trap"
SERVER_UNIQUE_ID = "local_server"

# Provisioning (changing the trap's Wi-Fi) over its own setup access point.
SERVICE_PROVISION = "provision"
# Admin-only action that returns each trap's token, for keeping a copy.
SERVICE_SHOW_TOKENS = "show_tokens"
ATTR_SSID = "ssid"
ATTR_PASSWORD = "password"
ATTR_TRAP_HOST = "trap_host"
ATTR_AP_ADDRESS = "ap_address"
DEFAULT_TRAP_HOST = "www.victorsmartkill.com"
DEFAULT_AP_ADDRESS = "192.168.1.1"
TRAP_HOST_SUFFIX = ".victorsmartkill.com"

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

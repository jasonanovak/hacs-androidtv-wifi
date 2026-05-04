"""Android Debug Bridge component constants."""

DOMAIN = "androidtv_wifi"

CONF_ADB_SERVER_IP = "adb_server_ip"
CONF_ADB_SERVER_PORT = "adb_server_port"
CONF_ADBKEY = "adbkey"
CONF_CONNECTION_TYPE = "connection_type"
CONF_PAIRING_CODE = "pairing_code"
CONF_PAIRING_PORT = "pairing_port"
CONF_APPS = "apps"
CONF_EXCLUDE_UNNAMED_APPS = "exclude_unnamed_apps"
CONF_GET_SOURCES = "get_sources"
CONF_SCREENCAP = "screencap"
CONF_SCREENCAP_INTERVAL = "screencap_interval"
CONF_STATE_DETECTION_RULES = "state_detection_rules"
CONF_TURN_OFF_COMMAND = "turn_off_command"
CONF_TURN_ON_COMMAND = "turn_on_command"

DEFAULT_ADB_SERVER_PORT = 5037
DEFAULT_EXCLUDE_UNNAMED_APPS = False
DEFAULT_GET_SOURCES = True
DEFAULT_PORT = 5555
DEFAULT_SCREENCAP_INTERVAL = 5

CONN_TYPE_TCP = "tcp"
CONN_TYPE_TLS = "tls"
DEFAULT_CONNECTION_TYPE = CONN_TYPE_TCP
CONNECTION_TYPES = [CONN_TYPE_TCP, CONN_TYPE_TLS]

DEVICE_AUTO = "auto"
DEVICE_ANDROIDTV = "androidtv"
DEVICE_FIRETV = "firetv"
DEVICE_CLASSES = {
    DEVICE_AUTO: "auto",
    DEVICE_ANDROIDTV: "Android TV",
    DEVICE_FIRETV: "Fire TV",
}

PROP_ETHMAC = "ethmac"
PROP_SERIALNO = "serialno"
PROP_WIFIMAC = "wifimac"

SIGNAL_CONFIG_ENTITY = "androidtv_wifi_config"

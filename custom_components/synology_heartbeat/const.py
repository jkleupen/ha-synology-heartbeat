"""Constants for Synology NAS Heartbeat."""

DOMAIN = "synology_heartbeat"
TITLE = "Synology NAS Heartbeat"

CONF_WEBHOOK_ID = "webhook_id"
CONF_OFFLINE_MINUTES = "offline_minutes"
CONF_LOW_SPACE = "low_space_percent"
CONF_DEVICES = "devices"

DEFAULT_OFFLINE_MINUTES = 45
DEFAULT_LOW_SPACE = 15
# After a start or reload, wait this long before declaring anything offline,
# so heartbeats missed while Home Assistant was down do not raise alerts.
STARTUP_GRACE_MINUTES = 20
MAX_PENDING = 20

SERVICE_REPORT = "report"

EVENT_OFFLINE = f"{DOMAIN}_offline"
EVENT_ONLINE = f"{DOMAIN}_online"
EVENT_UPDATES = f"{DOMAIN}_updates"
EVENT_VOLUME_PROBLEM = f"{DOMAIN}_volume_problem"
EVENT_LOW_SPACE = f"{DOMAIN}_low_space"
EVENT_NEW_NAS = f"{DOMAIN}_new_nas"
EVENT_ON_BATTERY = f"{DOMAIN}_on_battery"
EVENT_POWER_RESTORED = f"{DOMAIN}_power_restored"

PACKAGE_NAMES = {
    "ActiveBackup-GSuite": "Active Backup for Google Workspace",
    "ActiveBackup-Office365": "Active Backup for Microsoft 365",
}

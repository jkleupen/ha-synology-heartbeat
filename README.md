# Synology NAS Heartbeat

A Home Assistant integration for Synology NAS devices you cannot reach directly, for example at client or family sites without a VPN. Each NAS runs a small script that posts its status to a Home Assistant webhook. Nothing has to be opened on the NAS side.

## What you get

Each NAS is a device with:

| Entity | Meaning |
|---|---|
| Connectivity | Off when no heartbeat has arrived for 45 minutes (configurable) |
| Last seen | Time of the last heartbeat |
| Free space | Percent free on `/volume1` |
| DSM version | Version the NAS reports |
| Pending updates / Update available | DSM and package updates |
| Volume problem | The data volume is not mounted |
| On battery, UPS status, charge, runtime, load | Only for a NAS with a USB battery backup |

A **Problems** sensor counts NAS devices that are offline, unmounted, low on space or on battery. Its attributes list them, plus a combined updates message and any hostnames waiting for approval.

## Events

Use these as automation triggers to send whatever notifications you like.

| Event | Data |
|---|---|
| `synology_heartbeat_offline` | `nas_id`, `name`, `last_seen` |
| `synology_heartbeat_online` | `nas_id`, `name`, `down_minutes` |
| `synology_heartbeat_updates` | `nas_id`, `name`, `updates`, `message` (all NAS devices, grouped) |
| `synology_heartbeat_volume_problem` | `nas_id`, `name` |
| `synology_heartbeat_low_space` | `nas_id`, `name`, `free_percent` |
| `synology_heartbeat_new_nas` | `hostname` |
| `synology_heartbeat_on_battery` | `nas_id`, `name`, `charge`, `runtime_minutes` |
| `synology_heartbeat_power_restored` | `nas_id`, `name`, `charge`, `runtime_minutes` |

Battery events depend on the script's schedule: an outage shorter than the interval can be missed.

## Install

1. In the Marketplace (HACS), add this repository as a custom integration, download it and restart Home Assistant.
2. Go to **Settings > Devices & services > Add integration** and choose **Synology NAS Heartbeat**.
3. Open **Configure > Show the webhook URL**. With a Home Assistant Cloud subscription this is a `hooks.nabu.casa` address.

## Set up each NAS

1. Copy [`nas/ha_heartbeat.sh`](nas/ha_heartbeat.sh) and set `HOOK_URL`.
2. In DSM, go to **Control Panel > Task Scheduler**, create a scheduled user-defined script that runs as `root` every 15 minutes, and paste the script.
3. Run it once, then in Home Assistant choose **Configure > Approve a new NAS**.

The script is the same on every NAS. A NAS identifies itself by its server name. If you rename one, approve the new name as another hostname for the existing NAS.

## Moving from a webhook automation

To compare both setups first, add this action to your existing webhook automation so it forwards each heartbeat:

```yaml
action: synology_heartbeat.report
continue_on_error: true
data:
  payload: "{{ trigger.json }}"
```

When you are ready to switch, turn the old automation off, then enter its webhook ID under **Configure > Settings**. The NAS devices keep using the same URL.

## Security

The webhook URL is the only secret. Anyone who has it can send false heartbeats, so do not publish it. Unknown hostnames are never added without your approval.

#!/bin/bash

# Guard against two overlapping invocations of this script racing on the
# same PulseAudio remap sinks. This is exactly what produced
# "HD_Audio_Generic_Digital_Surround_7_1_HDMI_2_rl_rr.2"-style duplicate
# sinks (and duplicate airplay2-<name>.2 zones/services): two runs each
# unload-then-reload the same sink name, and when their unload/reload
# pairs interleave, one run's reload lands on top of a sink name the
# other run's reload just claimed -- PulseAudio doesn't error on that,
# it silently auto-suffixes the loser ".2", so the failure mode is
# extra duplicate zones, not a crash. Restarting more than one thing
# that triggers this script at close to the same time (e.g. two addons,
# or the same addon restarted twice in quick succession before the
# first run exited) is exactly the trigger -- and this script's own log
# file made it worse: it's truncated fresh (>) on every run but written
# to with >> everywhere else, so two overlapping runs' output lands in
# the same log under a single header, looking like one run did
# everything twice. Block here until any other running instance
# finishes, rather than letting both proceed at once.
exec 200>/tmp/generate_airplay2_services.lock
if ! flock -w 120 200; then
    echo "$(date) — generate_airplay2_services.sh: another instance is still running after 120s, giving up" >> /tmp/airplay2_gen_debug.log
    exit 1
fi

echo "$(date) — generate_airplay2_services.sh started" >> /tmp/airplay2_gen_debug.log
log_file="/config/shairport-sync/logs/generate_airplay2_services.log"
mkdir -p "$(dirname "$log_file")" /config/cast-bridge/logs
# Start every container start with clean logs: remove all of the previous
# run's logs (zone, manager, bridge and this generator's own) so leftovers from
# zones that no longer exist don't pile up. The log below is created after this.
find /config/shairport-sync/logs /config/cast-bridge/logs -type f -name '*.log' -delete
echo "# AirPlay 2 services generated on $(date)" > "$log_file"

# This script runs once per container start (S6_STAGE2_HOOK), before any
# service does, so it is the place to start the long-running managers' logs
# fresh. Their run scripts append (>>) so that an s6 restart of a crashed
# manager keeps the earlier output.
mkdir -p /config/shairport-sync/logs /config/cast-bridge/logs
: > /config/shairport-sync/logs/sink_zone_manager.log
: > /config/cast-bridge/logs/cast_bridge_manager.log
mkdir -p /config/ap1-bridge && : > /config/ap1-bridge/ap1_bridge_manager.log
mkdir -p /config/line-in && : > /config/line-in/linein.log
: > /config/shairport-sync/logs/web_panel.log

BASE_DIR="/etc/s6-overlay/s6-rc.d"
CONTENTS_DIR="${BASE_DIR}/user/contents.d"
CONFIG_DIR="/config/shairport-sync/config"
mkdir -p "${CONTENTS_DIR}" "${CONFIG_DIR}"

# Remove the generated shairport-sync configs. Both managers rewrite a zone's
# <name>-ap2.conf every time it starts, so these only ever hold stale zones.
# Kept on purpose: the <name>-ap2.custom files (per-zone overrides, reused),
# port_map.txt (stable ports) and its lock file.
find "${CONFIG_DIR}" -maxdepth 1 -type f -name '*-ap2.conf' -delete

# Needed early (before the avahi service block below) so avahi-daemon can
# be restricted to this interface at startup — see the airplay2-avahi
# service comment for why that restriction matters.
# Order of precedence: an AIRPLAY_INTERFACE override, else the interface carrying
# the default route (lowest metric), read from /proc/net/route so no extra tools
# are needed. If neither yields a name it stays empty: avahi is then left
# unrestricted (one pinned to a name that doesn't exist is worse), and the
# managers are not given AIRPLAY_INTERFACE, so they keep their own built-in default.
if [ -z "${AIRPLAY_INTERFACE:-}" ]; then
    AIRPLAY_INTERFACE="$(awk 'NR>1 && $2=="00000000" {print $7, $1}' /proc/net/route 2>/dev/null | sort -n | head -n1 | cut -d' ' -f2)"
fi
# --- Optional: own LAN IP in a private network namespace (ap2_ip) -------
# Music Assistant's cliairplay (also host_network:true on this host) binds
# UDP 319/320 for its own PTP engine, and so does nqptp here -- whichever
# starts second gets EADDRINUSE, and cliairplay then falls back to NTP,
# which shairport-sync rejects for AirPlay 2 (RTSP 501). Ports are per
# network namespace, so when ap2_ip is set, avahi, nqptp and both zone
# managers (and every shairport-sync/ffmpeg they spawn) run inside netns
# "ap2" on a macvlan with its own LAN IP, while MA keeps the host's.
# dbus stays in the host namespace: its socket is a filesystem path, which
# works across network namespaces (same for the PulseAudio socket).
#
# A macvlan's parent host cannot reach the macvlan itself, so a second
# macvlan ("ap2shim") with its own IP is added on the HOST side plus a /32
# route, so MA on this same host can reach the zones and hear their mDNS.
# The shim lives in the host namespace and survives addon restarts. It is
# kept and reused when it is still right (same parent, same address): Music
# Assistant's mDNS (zeroconf) binds a socket to it, and a recreated shim
# leaves that socket dead ("No such device"), so MA would stop finding the
# zones until MA itself is restarted. It stays until reboot if the addon is
# uninstalled.
#
# Any failure cleans up and falls back to the normal host-network mode.
NETNS_EXEC=""
AP2_OPTS=/data/options.json
AP2_IP="$(jq -r '.ap2_ip // empty' "$AP2_OPTS" 2>/dev/null)"
if [ -n "$AP2_IP" ]; then
    AP2_NS=ap2
    AP2_GW="$(jq -r '.ap2_gateway // empty' "$AP2_OPTS")"
    AP2_MAC="$(jq -r '.ap2_mac // empty' "$AP2_OPTS")"
    AP2_SHIM_IP="$(jq -r '.ap2_shim_ip // empty' "$AP2_OPTS")"
    AP2_PARENT="${AIRPLAY_INTERFACE}"

    # Namespace and ap2mv only; the shim is kept (see above).
    ap2_cleanup() {
        ip netns del "$AP2_NS" 2>/dev/null
        ip link del ap2mv 2>/dev/null
    }
    ap2_cleanup_all() {
        ap2_cleanup
        ip link del ap2shim 2>/dev/null
    }

    # Reuse an existing ap2shim on the right parent; otherwise (re)create it.
    ap2_shim() {
        if ip link show ap2shim >/dev/null 2>&1; then
            if ip -o link show ap2shim | grep -q "ap2shim@${AP2_PARENT}:"; then
                echo "ap2: reusing shim ap2shim"
            else
                echo "ap2: shim ap2shim is on another parent; recreating it"
                ip link del ap2shim 2>/dev/null
            fi
        fi
        if ! ip link show ap2shim >/dev/null 2>&1; then
            ip link add ap2shim link "$AP2_PARENT" type macvlan mode bridge || { echo "ap2: creating shim macvlan ap2shim failed"; return 1; }
        fi
        # Exactly the configured address, nothing stale.
        ip -4 -o addr show dev ap2shim | awk '{print $4}' | while read -r a; do
            [ "$a" = "${AP2_SHIM_IP%/*}/32" ] || ip addr del "$a" dev ap2shim
        done
        ip addr replace "${AP2_SHIM_IP%/*}/32" dev ap2shim || { echo "ap2: adding the shim address failed"; return 1; }
        ip link set ap2shim up || { echo "ap2: setting ap2shim up failed"; return 1; }
    }

    ap2_setup() {
        [ -n "$AP2_PARENT" ] || { echo "ap2: no parent interface detected"; return 1; }
        ip netns list >/dev/null 2>&1 || { echo "ap2: 'ip' has no netns support (busybox ip? install iproute2)"; return 1; }
        ap2_cleanup
        ip netns add "$AP2_NS" || { echo "ap2: 'ip netns add $AP2_NS' failed"; return 1; }
        # The previous run's ap2mv (same MAC) can outlive its namespace for a
        # few seconds after a restart, while the kernel tears that namespace
        # down; until then the MAC is "in use" (EADDRINUSE). Wait for it.
        tries=0
        # shellcheck disable=SC2086
        until ip link add ap2mv link "$AP2_PARENT" ${AP2_MAC:+address $AP2_MAC} type macvlan mode bridge; do
            tries=$((tries + 1))
            if [ "$tries" -ge 5 ]; then
                echo "ap2: creating macvlan ap2mv on ${AP2_PARENT}${AP2_MAC:+ with MAC $AP2_MAC} failed 5 times"
                return 1
            fi
            echo "ap2: macvlan ap2mv not created yet (attempt ${tries}); retrying in 2 s"
            sleep 2
        done
        [ "$tries" -gt 0 ] && echo "ap2: macvlan ap2mv created after $((tries * 2)) s"
        ip link set ap2mv netns "$AP2_NS" || { echo "ap2: moving ap2mv into the namespace failed"; return 1; }
        ip -n "$AP2_NS" link set lo up || { echo "ap2: setting lo up in the namespace failed"; return 1; }
        if ! up_err="$(ip -n "$AP2_NS" link set ap2mv up 2>&1)"; then
            echo "ap2: setting ap2mv up failed: ${up_err}"
            case "$up_err" in
                *"in use"*)
                    echo "ap2: another network interface on ${AP2_PARENT} is already up with MAC ${AP2_MAC:-(random)} --" \
                         "is a second copy of this add-on (or another add-on) running with the same ap2_mac / ap2_ip?" \
                         "Stop it, or give each copy its own ap2_mac and ap2_ip." ;;
            esac
            return 1
        fi
        ip -n "$AP2_NS" addr add "$AP2_IP" dev ap2mv || { echo "ap2: adding $AP2_IP to ap2mv failed"; return 1; }
        if [ -n "$AP2_GW" ]; then
            ip -n "$AP2_NS" route add default via "$AP2_GW" || { echo "ap2: adding the default route failed"; return 1; }
        fi
        if [ -n "$AP2_SHIM_IP" ]; then
            ap2_shim || return 1
            # Send to the zones FROM the host's real IP (not the shim's), so
            # the PTP/RTSP source matches the timing-peer IP cliairplay
            # advertises; and route replies to the host IP back via the shim,
            # since the macvlan parent can't receive frames from ap2mv.
            AP2_HOST_IP="$(ip -4 -o addr show dev "$AP2_PARENT" | awk '{print $4}' | cut -d/ -f1 | head -n1)"
            [ -n "$AP2_HOST_IP" ] || { echo "ap2: could not read host IP on ${AP2_PARENT}"; return 1; }
            ip route replace "${AP2_IP%/*}/32" dev ap2shim src "$AP2_HOST_IP" || { echo "ap2: adding the host route via the shim failed"; return 1; }
            ip -n "$AP2_NS" route add "${AP2_HOST_IP}/32" via "${AP2_SHIM_IP%/*}" dev ap2mv || { echo "ap2: adding the namespace route to the host failed"; return 1; }
        else
            ip link del ap2shim 2>/dev/null
            echo "ap2: WARNING no ap2_shim_ip set -- Music Assistant on this host will NOT be able to reach ${AP2_IP%/*}"
        fi
        echo "ap2: netns ${AP2_NS} up -- ${AP2_IP} on ap2mv (parent ${AP2_PARENT}), shim ${AP2_SHIM_IP:-none}, host ${AP2_HOST_IP:-n/a}"
        ip -n "$AP2_NS" addr show ap2mv
        ip -n "$AP2_NS" route
    }

    # Right after a restart the previous run's interfaces and namespace can
    # still be on their way out for a few seconds (seen as "RTNETLINK
    # answers: Address in use" here, while the same commands work by hand a
    # minute later). Run the whole setup again a few times before giving up.
    ap2_ok=0
    for ap2_try in 1 2 3 4 5 6; do
        if ap2_setup >> "$log_file" 2>&1; then
            ap2_ok=1
            break
        fi
        echo "ap2: setup attempt ${ap2_try} failed; cleaning up and retrying in 5 s" >> "$log_file"
        ap2_cleanup
        sleep 5
    done
    if [ "$ap2_ok" = 1 ]; then
        NETNS_EXEC="ip netns exec ${AP2_NS} "
        AIRPLAY_INTERFACE=ap2mv
    else
        echo "ap2: setup FAILED -- falling back to host network mode (see errors above)" >> "$log_file"
        ap2_cleanup_all
    fi
else
    # ap2_ip unset (host network mode): drop a shim kept from earlier runs.
    ip link del ap2shim 2>/dev/null
fi

if [ -n "${AIRPLAY_INTERFACE}" ]; then
    AIRPLAY_INTERFACE_EXPORT="export AIRPLAY_INTERFACE=\"${AIRPLAY_INTERFACE}\""
else
    AIRPLAY_INTERFACE_EXPORT=""
fi

# MQTT for Home Assistant (mqtt_zone.py): the zone managers' run scripts ask
# the Supervisor for the Mosquitto broker when they start, here on the host
# side, before exec'ing into the namespace (which can't reach the
# Supervisor). In the namespace the zones reach the broker through the host's
# LAN address, where Mosquitto publishes its port, not by its internal name.
# Unless the mqtt option is off; no broker installed = no MQTT, as before.
MQTT_EXPORT='if ! bashio::config.false mqtt && bashio::services.available mqtt; then
    export AP2_MQTT_HOST="$(bashio::services mqtt host)"
    export AP2_MQTT_PORT="$(bashio::services mqtt port)"
    export AP2_MQTT_USER="$(bashio::services mqtt username)"
    export AP2_MQTT_PASSWORD="$(bashio::services mqtt password)"
fi
# ha_package.py: Home Assistant package per zone, or none (and no folder left behind)
if bashio::config.true ha_package; then export AP2_HA_PACKAGE=1
else rm -rf /homeassistant/packages/airplay2_zones; fi'
if [ -n "${NETNS_EXEC}" ] && [ -n "${AP2_HOST_IP}" ]; then
    MQTT_EXPORT="${MQTT_EXPORT}
if [ -n \"\${AP2_MQTT_HOST:-}\" ]; then export AP2_MQTT_HOST=\"${AP2_HOST_IP}\"; fi"
fi

# --- Bounce master sinks & recreate remap sinks before generating zone services ----------------
# HDMI (and some other ALSA-card) sinks don't resume cleanly on their own
# after the receiver is power-cycled or the cable is unplugged/replugged:
# PulseAudio's sink stays "RUNNING"/"IDLE" but the underlying ALSA PCM
# device never re-opens, so no audio actually reaches the hardware again
# until something forces PulseAudio to close and reopen that PCM device.
# This is the same class of fix as suspend_resume_sink() in the local_audio
# provider's pa_simple.py: pactl suspend-sink <name> 1 followed by
# suspend-sink <name> 0 forces PulseAudio to tear down and reopen the ALSA
# PCM device, which is what actually clears a stuck HDMI resume.
#
# Every zone this script generates is a module-remap-sink, though — a
# virtual routing sink with no ALSA backing of its own. Bouncing a remap
# sink does nothing to the real hardware behind it; only bouncing its
# underlying MASTER sink (the actual hw:... ALSA sink the remap was built
# on top of) resets the PCM device.
#
# Bouncing the master alone isn't enough, though: these remap sinks are
# created by the separate Multiroom Audio Controller addon, not by this
# one, and testing showed that bouncing the master here did not restore
# sound (see generate_airplay2_services.log: the bounce ran against the
# correct master, but audio still didn't play). That addon appears to
# recreate the remap sink itself once the master's state changes, on its
# own schedule — which races this script: either it hasn't recreated the
# sink yet by the time the loop below scans for zones, or it recreates it
# in a way that isn't actually attached to the freshly-reset master.
# Rather than depend on that addon's timing, this addon now captures each
# remap sink's exact module arguments (name, master, channels, channel
# map, etc.) and unloads + reloads it itself immediately after bouncing
# its master — so the remap sink is guaranteed to exist, under its
# correct name, freshly attached to the just-reset master, before any
# zone service generation below reads the sink list.
#
# This runs unconditionally, before any zone services are (re)created.
# That's safe here specifically because this whole script only runs via
# S6_STAGE2_HOOK — i.e. on a full container start/restart — which already
# tears down and respawns every shairport-sync-pa service regardless of
# anything done here. Bouncing/recreating the sinks a little earlier in
# that same restart window doesn't newly interrupt any zone beyond what
# the restart itself was already going to do.
get_owner_module() {
    # Given a sink name, print the module number that owns it.
    local sink_name="$1"
    pactl list sinks | awk -v name="$sink_name" '
        $0 ~ "Name: "name"$" { f=1 }
        f && /Owner Module:/ { print $3; exit }
    '
}

get_module_args() {
    # Given a module number, print its exact load-time "Argument:" string
    # (e.g. "sink_name=Foo master=bar channels=2 channel_map=front-left,front-right"),
    # so the module can be unloaded and reloaded identically.
    local mod="$1"
    pactl list modules | awk -v mod="$mod" '
        $0 == "Module #"mod { f=1; next }
        f && /^Module #/ { exit }
        f && /Argument:/ {
            sub(/^[ \t]*Argument:[ \t]*/, "")
            print
            exit
        }
    '
}

bounce_sink() {
    local sink="$1"
    [[ -z "$sink" ]] && return
    pactl suspend-sink "$sink" 1
    sleep 0.5
    pactl suspend-sink "$sink" 0
}

# --- Deduplicate remap sinks left over from a prior overlapping run -----
# Before the flock fix above existed, two overlapping invocations of this
# script could each unload+reload the same sink name at the same time;
# PulseAudio doesn't error on that, it silently auto-suffixes the loser's
# sink name ".2", ".3", etc. Once such a duplicate module exists, it lingers
# in PulseAudio indefinitely (this addon restarting doesn't reset
# PulseAudio's own module state), and every subsequent run of the
# recreate loop below would just unload and reload it again using ITS OWN
# CAPTURED sink_name= argument -- which is the *original*, un-suffixed
# name -- so PulseAudio collides and re-suffixes it right back to ".2"
# every single time. That's why duplicates like "BA_790.2" kept coming
# back even after the flock fix: the flock stops NEW duplicates from
# being created by two racing runs, but does nothing to clean up ones
# that already exist, and the recreate loop has no way to tell "this is a
# duplicate of another module" from "this is a legitimately different
# zone" -- it just recreates whatever pactl currently lists, forever.
#
# Fix: before bouncing/recreating anything, group all module-remap-sink
# instances by the sink_name= they were ORIGINALLY loaded with (from
# their module arguments, not their current -- possibly auto-suffixed --
# pactl name). Any sink_name with more than one owning module is a
# duplicate: keep exactly one (preferring whichever module's current
# pactl name has no auto-suffix at all, i.e. exactly matches sink_name=)
# and unload the rest outright, without reloading them. Only then does
# the recreate loop below see one module per intended zone.
declare -A canonical_owner       # sink_name -> "module_id current_name" kept
declare -A duplicate_modules_str # sink_name -> "module_id:current_name " extras

while read -r current_name; do
    [[ -z "$current_name" ]] && continue
    owner_module="$(get_owner_module "$current_name")"
    [[ -z "$owner_module" ]] && continue
    args="$(get_module_args "$owner_module")"
    [[ -z "$args" ]] && continue
    sink_name="$(echo "$args" | grep -oE 'sink_name=[^ ]+' | cut -d= -f2)"
    [[ -z "$sink_name" ]] && continue

    if [[ -z "${canonical_owner[$sink_name]:-}" ]]; then
        canonical_owner["$sink_name"]="${owner_module} ${current_name}"
    else
        existing_module="${canonical_owner[$sink_name]%% *}"
        existing_name="${canonical_owner[$sink_name]#* }"
        if [[ "$current_name" == "$sink_name" && "$existing_name" != "$sink_name" ]]; then
            # This candidate is the unsuffixed one -- swap it in as the
            # keeper and demote the previous keeper to a duplicate.
            duplicate_modules_str["$sink_name"]+="${existing_module}:${existing_name} "
            canonical_owner["$sink_name"]="${owner_module} ${current_name}"
        else
            duplicate_modules_str["$sink_name"]+="${owner_module}:${current_name} "
        fi
    fi
done < <(pactl list sinks short | awk '/module-remap-sink/ {print $2}')

for sink_name in "${!duplicate_modules_str[@]}"; do
    for entry in ${duplicate_modules_str[$sink_name]}; do
        dup_module="${entry%%:*}"
        dup_name="${entry#*:}"
        echo "Removing duplicate remap sink ${dup_name} (module #${dup_module}), a leftover extra instance of ${sink_name}" >> "$log_file"
        pactl unload-module "$dup_module"
    done
done

declare -A bounced_masters
while read -r remap_sink; do
    [[ -z "$remap_sink" ]] && continue

    owner_module="$(get_owner_module "$remap_sink")"
    if [[ -z "$owner_module" ]]; then
        echo "Could not resolve owner module for remap sink ${remap_sink}, skipping bounce/recreate" >> "$log_file"
        continue
    fi

    remap_args="$(get_module_args "$owner_module")"
    if [[ -z "$remap_args" ]]; then
        echo "Could not resolve module arguments for ${remap_sink} (module #${owner_module}), skipping bounce/recreate" >> "$log_file"
        continue
    fi

    master_sink="$(echo "$remap_args" | grep -oE 'master=[^ ]+' | cut -d= -f2)"
    if [[ -z "$master_sink" ]]; then
        echo "Could not resolve master= for ${remap_sink} from its module arguments, skipping bounce/recreate" >> "$log_file"
        continue
    fi

    if [[ -z "${bounced_masters[$master_sink]:-}" ]]; then
        bounced_masters["$master_sink"]=1
        echo "Bouncing master sink ${master_sink} (underlies ${remap_sink}) before zone generation" >> "$log_file"
        bounce_sink "$master_sink"
    fi

    echo "Recreating remap sink ${remap_sink} (module #${owner_module}, args: ${remap_args})" >> "$log_file"
    pactl unload-module "$owner_module"
    sleep 0.2
    # Intentional word-splitting: remap_args is a captured
    # "key=value key=value ..." list and pactl load-module expects each
    # key=value as its own word, exactly as it was originally invoked.
    # shellcheck disable=SC2086
    pactl load-module module-remap-sink $remap_args >> "$log_file" 2>&1
done < <(pactl list sinks short | awk '/module-remap-sink/ {print $2}')

# --- remap_sinks option: make PulseAudio match it ------------------------
# Loads configured remap sinks that are missing, reloads ones whose entry
# changed, and unloads ones this add-on loaded whose entry was removed
# (tracked in /config/remap_sinks_state.json). Sinks it didn't create are
# never touched, and a sink whose master channels another sink already uses
# is skipped. Also writes the result to /config/custom.pa as a reference
# (/addon_configs/<slug>/custom.pa on the host). Runs after the recreate loop above
# (so it sees the final sink list) and before sink_zone_manager starts (so
# new sinks get zones on its first scan).
# --first-run: once per install, see remap_sinks.py (zones become opt-in;
# a fresh install unloads sinks a previous install left in PulseAudio).
python3 -I /usr/sbin/remap_sinks.py --first-run --load >> "$log_file" 2>&1 \
    || echo "remap_sinks.py exited $? (custom.pa not updated)" >> "$log_file"

# --- Sink-backed zones are no longer generated here ---------------------
# This script used to create one s6 service directory per remap sink. s6-rc
# compiles its service database once, at container start, so a sink that
# appeared or disappeared later (a Bluetooth speaker reconnecting, a USB
# DAC being replugged) needed a full addon restart. sink_zone_manager.py
# (started below as the "airplay2-sink-zone-manager" service) now owns
# those zones the way cast_bridge_manager.py owns the Cast ones: it
# starts one shairport-sync per module-remap-sink, restarts it if it
# dies, and starts/stops zones as sinks come and go.
#
# The persistent name -> port map moved there too (same port_map.txt,
# same "name port" format, shared with cast_bridge_manager.py under a
# flock). Keeping each zone's RTSP port stable is what keeps its AirPlay 2
# device ID, and therefore its Music Assistant player and settings,
# stable: shairport-sync derives the ID from the zone name and its port.
#
# Everything ABOVE this point still runs here, once, before any service
# starts: the master-sink bounce, remap sink recreate and duplicate
# cleanup, so the manager always sees remap sinks in their fresh state.

# --- Optional: power-cycle the Bluetooth adapter(s) (bt_reset_on_start) ---
# Before any zone starts, so Bluetooth zones come up on a freshly reset
# adapter; the sinks reconnect through their BlueZ client a few seconds later
# and sink_zone_manager picks them up then.
if [ "$(jq -r '.bt_reset_on_start // false' /data/options.json 2>/dev/null)" = "true" ]; then
    python3 /usr/sbin/bt_reset.py >> "$log_file" 2>&1 \
        || echo "bt_reset_on_start: reset failed, continuing (see above)" >> "$log_file"
fi

# --- One-time, container-wide services: dbus -> avahi -> nqptp -> castbridge-manager ---
DBUS_SERVICE="${BASE_DIR}/airplay2-dbus"
if [ ! -d "$DBUS_SERVICE" ]; then
    mkdir -p "$DBUS_SERVICE"
    echo "longrun" > "${DBUS_SERVICE}/type"
    cat > "${DBUS_SERVICE}/run" <<'EOF'
#!/usr/bin/with-contenv bashio
# Private bus for avahi/shairport-sync at /run/ap2-dbus (DBUS_SYSTEM_BUS_ADDRESS
# in the Dockerfile points every client here): /run/dbus is the HOST bus,
# bind-mounted read-only by host_dbus for bt_reset.py.
mkdir -p /run/ap2-dbus
[ -f /etc/machine-id ] || dbus-uuidgen > /etc/machine-id
exec dbus-daemon --system --nofork --nopidfile --address=unix:path=/run/ap2-dbus/system_bus_socket
EOF
    chmod +x "${DBUS_SERVICE}/run"
    touch "${CONTENTS_DIR}/airplay2-dbus"
fi

AVAHI_SERVICE="${BASE_DIR}/airplay2-avahi"
if [ ! -d "$AVAHI_SERVICE" ]; then
    mkdir -p "$AVAHI_SERVICE" "${AVAHI_SERVICE}/dependencies.d"
    echo "longrun" > "${AVAHI_SERVICE}/type"
    touch "${AVAHI_SERVICE}/dependencies.d/airplay2-dbus"
    cat > "${AVAHI_SERVICE}/run" <<EOF
#!/usr/bin/with-contenv bashio
# Deliberately no -D: that flag daemonizes/forks, which s6 (expecting a
# foreground process) interprets as an immediate crash-and-restart, while
# the actual backgrounded child from the prior attempt stays alive holding
# the PID file, producing an infinite "Daemon already running" loop.
#
# Restrict avahi-daemon to the real LAN interface. Under host_network:true
# this container sees every interface on the host, not just ${AIRPLAY_INTERFACE}
# — the hassio bridge, docker0, and one veth pair per other addon container
# on this host. Left unrestricted, avahi-daemon listens and publishes on
# all of them, and multicast reflected across the hassio bridge between
# veth peers can make avahi see its own announcement echoed back as if
# from a rival host, producing a perpetual, never-resolving "needs a
# rename" collision loop against its own name.
#
# Also give this daemon its own explicit mDNS hostname. Left unset,
# avahi-daemon defaults to the machine's system hostname — and under
# host_network:true, any OTHER addon on this host that also runs its
# own private avahi-daemon (e.g. the separate AirPlay 1 Multiroom Audio
# addon) inherits that exact same default. Two independent avahi-daemons
# both claiming the identical hostname on the same interface fight
# forever: AVAHI_CLIENT_S_COLLISION is a client/hostname-level state, so
# it resets EVERY entry group that daemon is tracking, not just one
# service — which is why previously-stable zones (not just a newly
# added one) can start cycling through "needs a rename" once a second
# daemon with the same hostname shows up.
#
# In the ap2 namespace, announce IPv4 only (use-ipv6=no). The zones there
# also get a global IPv6 address from the router, but this host reaches
# them only over IPv4 through ap2shim, so a sender on this host (MA) that
# picks the IPv6 address can't connect.
awk -v iface="${AIRPLAY_INTERFACE}" -v nov6="${NETNS_EXEC:+1}" '
    /^allow-interfaces=/ { next }
    /^host-name=/ { next }
    /^use-ipv6=/ { if (nov6) next }
    /^\[server\]/ { print; if (iface != "") print "allow-interfaces=" iface; print "host-name=airplay2-multiroom"; if (nov6) print "use-ipv6=no"; next }
    { print }
' /etc/avahi/avahi-daemon.conf > /tmp/avahi-daemon.conf.new && \
    mv /tmp/avahi-daemon.conf.new /etc/avahi/avahi-daemon.conf
exec ${NETNS_EXEC}avahi-daemon --no-drop-root --no-chroot -s
EOF
    chmod +x "${AVAHI_SERVICE}/run"
    touch "${CONTENTS_DIR}/airplay2-avahi"
fi

NQPTP_SERVICE="${BASE_DIR}/airplay2-nqptp"
if [ ! -d "$NQPTP_SERVICE" ]; then
    mkdir -p "$NQPTP_SERVICE"
    echo "longrun" > "${NQPTP_SERVICE}/type"
    # Unquoted heredoc (was 'EOF') so NETNS_EXEC is baked in.
    cat > "${NQPTP_SERVICE}/run" <<EOF
#!/usr/bin/with-contenv bashio
exec ${NETNS_EXEC}nqptp
EOF
    chmod +x "${NQPTP_SERVICE}/run"
    touch "${CONTENTS_DIR}/airplay2-nqptp"
fi

# cast_bridge_manager.py used to be a separate addon in its own
# container. That meant Cast device discovery and this container's
# nqptp/avahi could never actually reach each other (nqptp's IPC is a
# container-local POSIX shared-memory segment, not something
# host_network:true shares), so Cast Bridge's own shairport-sync
# instances silently fell back to AirPlay 1. Running it here instead —
# in the same container as nqptp/avahi/dbus — fixes that at the root,
# and also removes the need for the two addons to hand a zones file
# back and forth across a shared /config mount: this one process
# discovers Cast devices AND spawns their AirPlay 2 receivers directly,
# no intermediate file or second addon involved.
CASTBRIDGE_MANAGER_SERVICE="${BASE_DIR}/airplay2-castbridge-manager"
if [ ! -d "$CASTBRIDGE_MANAGER_SERVICE" ]; then
    mkdir -p "$CASTBRIDGE_MANAGER_SERVICE" "${CASTBRIDGE_MANAGER_SERVICE}/dependencies.d"
    echo "longrun" > "${CASTBRIDGE_MANAGER_SERVICE}/type"
    touch "${CASTBRIDGE_MANAGER_SERVICE}/dependencies.d/airplay2-dbus"
    touch "${CASTBRIDGE_MANAGER_SERVICE}/dependencies.d/airplay2-avahi"
    touch "${CASTBRIDGE_MANAGER_SERVICE}/dependencies.d/airplay2-nqptp"
    # Unquoted heredoc on purpose, like the sink zone manager's: the detected
    # interface is baked in. Before this, the cast manager never received
    # AIRPLAY_INTERFACE and always used its own built-in default.
    cat > "${CASTBRIDGE_MANAGER_SERVICE}/run" <<EOF
#!/usr/bin/with-contenv bashio
${AIRPLAY_INTERFACE_EXPORT}
${MQTT_EXPORT}
mkdir -p /config/cast-bridge/logs
exec ${NETNS_EXEC}python3 /usr/sbin/cast_bridge_manager.py >> /config/cast-bridge/logs/cast_bridge_manager.log 2>&1
EOF
    chmod +x "${CASTBRIDGE_MANAGER_SERVICE}/run"
    touch "${CONTENTS_DIR}/airplay2-castbridge-manager"
fi

# AirPlay 2 -> AirPlay 1 bridge manager: one ap1_bridge.py per AirPlay 1
# device switched on in the web panel (see ap1_bridge_manager.py). In the
# zones' network namespace, next to nqptp and avahi, like the Cast manager.
AP1_MANAGER_SERVICE="${BASE_DIR}/airplay2-ap1bridge-manager"
if [ ! -d "$AP1_MANAGER_SERVICE" ]; then
    mkdir -p "$AP1_MANAGER_SERVICE" "${AP1_MANAGER_SERVICE}/dependencies.d"
    echo "longrun" > "${AP1_MANAGER_SERVICE}/type"
    touch "${AP1_MANAGER_SERVICE}/dependencies.d/airplay2-dbus"
    touch "${AP1_MANAGER_SERVICE}/dependencies.d/airplay2-avahi"
    touch "${AP1_MANAGER_SERVICE}/dependencies.d/airplay2-nqptp"
    cat > "${AP1_MANAGER_SERVICE}/run" <<EOF
#!/usr/bin/with-contenv bashio
mkdir -p /config/ap1-bridge
exec ${NETNS_EXEC}python3 /usr/sbin/ap1_bridge_manager.py >> /config/ap1-bridge/ap1_bridge_manager.log 2>&1
EOF
    chmod +x "${AP1_MANAGER_SERVICE}/run"
    touch "${CONTENTS_DIR}/airplay2-ap1bridge-manager"
fi

# Line in -> an AirPlay receiver (linein_airplay.py), set up in the web
# panel's Line in section; idle until switched on there. On the host network
# (not the zones' namespace), where Music Assistant's own AirPlay Receiver
# plugin receivers are found and reached.
LINEIN_SERVICE="${BASE_DIR}/airplay2-linein"
if [ ! -d "$LINEIN_SERVICE" ]; then
    mkdir -p "$LINEIN_SERVICE"
    echo "longrun" > "${LINEIN_SERVICE}/type"
    cat > "${LINEIN_SERVICE}/run" <<EOF
#!/usr/bin/with-contenv bashio
mkdir -p /config/line-in
exec python3 /usr/sbin/linein_airplay.py --service >> /config/line-in/linein.log 2>&1
EOF
    chmod +x "${LINEIN_SERVICE}/run"
    touch "${CONTENTS_DIR}/airplay2-linein"
fi

# One manager for every PulseAudio-sink zone (see the comment above).
SINK_ZONE_MANAGER_SERVICE="${BASE_DIR}/airplay2-sink-zone-manager"
if [ ! -d "$SINK_ZONE_MANAGER_SERVICE" ]; then
    mkdir -p "$SINK_ZONE_MANAGER_SERVICE" "${SINK_ZONE_MANAGER_SERVICE}/dependencies.d"
    echo "longrun" > "${SINK_ZONE_MANAGER_SERVICE}/type"
    touch "${SINK_ZONE_MANAGER_SERVICE}/dependencies.d/airplay2-dbus"
    touch "${SINK_ZONE_MANAGER_SERVICE}/dependencies.d/airplay2-avahi"
    touch "${SINK_ZONE_MANAGER_SERVICE}/dependencies.d/airplay2-nqptp"
    # Unquoted heredoc on purpose: AIRPLAY_INTERFACE is baked in here, the
    # same way it was baked into each zone's generated config before.
    cat > "${SINK_ZONE_MANAGER_SERVICE}/run" <<EOF
#!/usr/bin/with-contenv bashio
${AIRPLAY_INTERFACE_EXPORT}
${MQTT_EXPORT}
mkdir -p /config/shairport-sync/logs
exec ${NETNS_EXEC}python3 /usr/sbin/sink_zone_manager.py >> /config/shairport-sync/logs/sink_zone_manager.log 2>&1
EOF
    chmod +x "${SINK_ZONE_MANAGER_SERVICE}/run"
    touch "${CONTENTS_DIR}/airplay2-sink-zone-manager"
fi

# Web panel (Ingress). Deliberately NOT under NETNS_EXEC: Ingress connects to
# the host's address, and the panel only needs the PulseAudio socket, which
# works from either network namespace. Not run with -I: it imports
# remap_sinks.py from its own directory.
WEB_PANEL_SERVICE="${BASE_DIR}/airplay2-web-panel"
if [ ! -d "$WEB_PANEL_SERVICE" ]; then
    mkdir -p "$WEB_PANEL_SERVICE"
    echo "longrun" > "${WEB_PANEL_SERVICE}/type"
    cat > "${WEB_PANEL_SERVICE}/run" <<'EOF'
#!/usr/bin/with-contenv bashio
mkdir -p /config/shairport-sync/logs
exec python3 /usr/sbin/web_panel.py >> /config/shairport-sync/logs/web_panel.log 2>&1
EOF
    chmod +x "${WEB_PANEL_SERVICE}/run"
    touch "${CONTENTS_DIR}/airplay2-web-panel"
fi

#!/usr/bin/env python3
"""
cast_bridge_manager.py — runs as a service INSIDE the AirPlay 2
Multiroom Audio addon's own container (see generate_airplay2_services.sh,
which creates the "airplay2-castbridge-manager" s6 service that execs
this script, depending on airplay2-dbus/airplay2-avahi/airplay2-nqptp).

This replaces what used to be a second, separate "Cast Bridge" addon.
That split existed because Cast device discovery/relay (pychromecast +
ffmpeg) has nothing to do with AirPlay 2/nqptp/avahi, so it seemed
natural to keep it in its own container — but nqptp's IPC to a
shairport-sync client is a POSIX shared-memory segment
(/nqptp-<name>), which is container-local even under host_network:true
(that only shares the network namespace, not /dev/shm). A
shairport-sync instance in a *different* container could never reach
this container's nqptp, so the separate Cast Bridge addon's own
AirPlay 2 receivers silently fell back to classic AirPlay 1 — its log
showed "NQPTP service not found." Splitting the work back out into a
file-based handoff between two containers (one creating AirPlay 2
receivers, the other doing Cast discovery/relay) fixed AirPlay 2 but
turned out to be its own headache: the two addons declared different
map types ("config:rw" vs "addon_config:rw"), which meant their
/config mounts were backed by two different host directories, so the
hand-off file silently never arrived where the other side looked for
it.

Running everything in one process, in one container, removes all of
that: this script discovers Cast devices, creates their AirPlay 2 pipe
receivers directly (shairport-sync subprocesses, using this
container's own already-working avahi + nqptp), and spawns the
ffmpeg/HTTP/Cast relay worker for each — no handoff file, no second
addon, no path-mismatch risk.

Each zone's shairport-sync RTSP port is persisted in the SAME
port_map.txt that sink_zone_manager.py's PulseAudio-sink zones use
(${CONFIG_DIR}/port_map.txt, "name port" per line) — reading and
writing that shared file here, in the same plain-text format, under the
same flock, means neither manager can ever hand out a port the other
one already owns. This script's own separate HTTP stream
ports are tracked in a small file of their own
(${CASTBRIDGE_DIR}/http_port_map.txt), since nothing else needs those.

Discovery keeps listening while this service runs (see Discovery): a Cast
device that appears or changes address is picked up without a restart.
"""

import fcntl
import json
import logging
import os
import re
import socket
import subprocess
import sys
import threading
import tempfile
import time
import types
from pathlib import Path

import mqtt_zone
import pychromecast
import zeroconf as zeroconf_lib

log = logging.getLogger("cast_bridge_manager")
logging.basicConfig(level=logging.INFO, format="%(asctime)s [castbridge-manager] %(levelname)s %(message)s")

# Shared with sink_zone_manager.py's sink zones — same directory, same
# port_map.txt format, so RTSP ports never collide.
CONFIG_DIR = Path("/config/shairport-sync/config")
LOG_DIR = Path("/config/shairport-sync/logs")
PORT_MAP_FILE = CONFIG_DIR / "port_map.txt"
# sink_zone_manager.py edits port_map.txt too and starts at the same time
# as this service, so every read-modify-write of that file happens under
# this one flock (same path in both files).
PORT_MAP_LOCK_FILE = CONFIG_DIR / ".port_map.lock"

# This script's own state, not shared with the shell generator.
CASTBRIDGE_DIR = Path("/config/cast-bridge")
HTTP_PORT_MAP_FILE = CASTBRIDGE_DIR / "http_port_map.txt"

# The zones' audio FIFOs (shairport-sync pipe backend -> cast_bridge_zone.py).
# On /dev/shm (tmpfs): every read or write on a FIFO updates its inode times,
# which on a disk filesystem can wait seconds for a journal commit while the
# disk is busy, stalling the audio (the same reason Music Assistant moved its
# FIFOs to /dev/shm). The zones run in the ap2 network namespace but share
# this container's /dev/shm. They used to live in /media/music/castbridge.
def _pipe_dir() -> Path:
    for base in ("/dev/shm", tempfile.gettempdir()):
        d = Path(base) / "castbridge"
        try:
            d.mkdir(parents=True, exist_ok=True)
            return d
        except OSError:
            continue
    return Path("/media/music/castbridge")


PIPE_DIR = _pipe_dir()
OLD_PIPE_DIR = Path("/media/music/castbridge")

# Set by generate_airplay2_services.sh from the default-route interface (or an
# AIRPLAY_INTERFACE override). Empty means "not restricted": no interface line
# is written to the zone configs and shairport-sync picks its own.
AIRPLAY_INTERFACE = os.environ.get("AIRPLAY_INTERFACE", "")

# shairport-sync's own verbosity (-v / -vv / -vvv), from the add-on's
# "log_level" option. Falls back to -vv, which is what it always used.
OPTIONS_FILE = Path(os.environ.get("CAST_OPTIONS_FILE", "/data/options.json"))


def shairport_verbosity() -> str:
    try:
        level = json.loads(OPTIONS_FILE.read_text()).get("log_level", "vv")
    except (OSError, ValueError, AttributeError):
        level = "vv"
    return "-" + level if level in ("v", "vv", "vvv") else "-vv"
DISCOVERY_TIMEOUT_SECONDS = int(os.environ.get("CAST_DISCOVERY_TIMEOUT", "10"))

# A Cast device seen after start waits this long before it is bridged, so
# its own _airplay._tcp advertisement (if it has native AirPlay 2) has
# arrived and it can be left alone (see Discovery below).
AIRPLAY2_MDNS_TYPE = "_airplay._tcp.local."
AIRPLAY2_PROBE_SECONDS = 5.0

# Separate range from the sink zones' 5120+, so the two generators
# don't start out racing for the same starting port. Real safety still
# comes from is_port_available()/port_map.txt regardless.
SHAIRPORT_PORT_BASE = 5150
UDP_PORT_BASE = 6800
HTTP_PORT_BASE = 8090
SUPERVISE_INTERVAL_SECONDS = 10

# shairport-sync's own documented AirPlay 2 defaults (per its
# reference config: "Default is 48000 for AirPlay 2" / "Default is
# S32_LE for AirPlay 2").
PIPE_SAMPLE_RATE = 48000
PIPE_OUTPUT_FORMAT = "S32_LE"
FFMPEG_INPUT_FORMAT = "s32le"


def safe_name(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "_", name).strip("_") or "cast"


def is_port_available(port: int) -> bool:
    for socktype in (socket.SOCK_STREAM, socket.SOCK_DGRAM):
        s = socket.socket(socket.AF_INET, socktype)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind(("0.0.0.0", port))
        except OSError:
            return False
        finally:
            s.close()
    return True


# -- shared port_map.txt (bash-format "name port" lines) --------------
def lock_port_map():
    """Takes the exclusive flock shared with sink_zone_manager.py and
    returns the open file; closing it releases the lock."""
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    fh = open(PORT_MAP_LOCK_FILE, "w")
    fcntl.flock(fh, fcntl.LOCK_EX)
    return fh


def load_name_port_map(path: Path) -> dict:
    if not path.exists():
        return {}
    m = {}
    for line in path.read_text().splitlines():
        parts = line.split()
        if len(parts) == 2:
            m[parts[0]] = int(parts[1])
    return m


def save_name_port_map(path: Path, m: dict):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(f"{name} {port}\n" for name, port in m.items()))


def get_or_assign_port(name: str, port_map: dict, base: int) -> int:
    """Reuses name's persisted port if still free and not ALSO claimed by
    a different name in port_map; otherwise finds the next free,
    unclaimed port at/after base, persists it, and returns it. Mutates
    port_map in place.

    The "still free" check used to be is_port_available() alone -- but
    that only reflects whether the OS currently has something bound to
    the port, not whether port_map.txt's own entries agree with each
    other. At generation time every shairport-sync process is typically
    down (mid-restart), so is_port_available() sees every port as free
    regardless of what the map itself says -- which is how two different
    zones (one from this script, one from generate_airplay2_services.sh,
    since both read/write the same PORT_MAP_FILE) ended up both
    persisted against port 5120 in production: whichever zone's process
    happened to bind first won the port, and the other silently never
    came up. Checking the map's own entries directly, not just the OS's
    current bind state, closes that gap.
    """
    others = {k: v for k, v in port_map.items() if k != name}
    existing = port_map.get(name)
    if existing is not None:
        if existing in others.values():
            log.warning(
                "Persisted port %d for '%s' is also claimed by another "
                "entry in the port map, reassigning", existing, name)
        elif is_port_available(existing):
            return existing
    port = base
    used = set(others.values())
    while port in used or not is_port_available(port):
        port += 1
    port_map[name] = port
    return port


class _AirPlay2NameCollector(zeroconf_lib.ServiceListener):
    """Collects the instance names of whatever's already advertising
    _airplay._tcp on the network. For mDNS service-discovery names the
    convention is "<instance name>.<type>.<domain>", and shairport-sync
    (and every real AirPlay 2 receiver, e.g. a TV or soundbar's own
    firmware) sets that instance name to its human-readable device name
    -- the same name Cast discovery reports as friendly_name for the
    same physical unit. That's what makes this a reliable, hardware-
    agnostic way to tell "this Cast device already has its own AirPlay 2
    receiver" from "this Cast device needs a bridge zone", without
    listing specific devices by name anywhere in this script.
    """

    def __init__(self):
        self.names = set()

    def _record(self, type_: str, name: str) -> None:
        suffix = f".{type_}"
        display = name[: -len(suffix)] if name.endswith(suffix) else name
        self.names.add(display.strip().lower())

    def add_service(self, zc, type_, name):
        self._record(type_, name)

    def update_service(self, zc, type_, name):
        self._record(type_, name)

    def remove_service(self, zc, type_, name):
        pass


class Discovery:
    """Listens for Cast devices and AirPlay receivers for as long as the
    manager runs (one zeroconf instance, no polling): a Cast device that
    appears or moves wakes the main loop within a moment.

    A Cast device whose friendly name is also advertised as an AirPlay
    receiver already has native AirPlay 2 (or a sink zone of this add-on
    has its name) and gets no bridge. The bridges this manager starts
    advertise too, so their own names are ignored for that check."""

    def __init__(self):
        self.zc = zeroconf_lib.Zeroconf()
        self.lock = threading.Lock()
        self.wake = threading.Event()
        self.seen = {}   # uuid -> [CastInfo, first seen (monotonic)]
        self.airplay = _AirPlay2NameCollector()
        self.ap_browser = zeroconf_lib.ServiceBrowser(self.zc, AIRPLAY2_MDNS_TYPE, self.airplay)
        listener = pychromecast.discovery.SimpleCastListener(self._cast, None, self._cast)
        self.browser = pychromecast.discovery.CastBrowser(listener, self.zc)
        self.browser.start_discovery()

    def _cast(self, uuid, _service=None):
        info = self.browser.devices.get(uuid)
        if info is None or not info.friendly_name or not info.host:
            return
        with self.lock:
            prev = self.seen.get(uuid)
            self.seen[uuid] = [info, prev[1] if prev else time.monotonic()]
        self.wake.set()

    def ready(self, settle: float):
        """(Cast devices seen at least settle seconds ago, wrapped as
        objects with .cast_info; how many are still settling)."""
        now = time.monotonic()
        with self.lock:
            items = list(self.seen.values())
        done = [types.SimpleNamespace(cast_info=i) for i, t in items if now - t >= settle]
        return done, len(items) - len(done)

    def has_airplay2(self, friendly: str, own: set) -> bool:
        n = friendly.strip().lower()
        try:
            names = set(self.airplay.names)
        except RuntimeError:   # changed size while copying; next pass sees it
            return False
        return n in names and n not in own

    def close(self):
        try:
            self.browser.stop_discovery()
            self.ap_browser.cancel()
            self.zc.close()
        except Exception:
            pass


_logs_opened = set()


def open_log(path):
    """Truncate a log the first time this process opens it, append after that
    (so a respawned worker keeps what led up to its crash)."""
    mode = "ab" if path in _logs_opened else "wb"
    _logs_opened.add(path)
    return open(path, mode)


def ensure_custom_file(custom_file: Path) -> None:
    """Per-zone user overrides, spliced into the general block via libconfig's
    @include, same as the sink zones (sink_zone_manager.py). Never overwritten
    once it exists; it must always exist, a missing @include target stops
    shairport-sync from parsing its config."""
    if not custom_file.exists():
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        custom_file.write_text(
            "// Per-zone shairport-sync overrides, included inside general = { ... }\n"
            "// To rename the zone, set name here; do not define the other\n"
            "// generated settings (port, interface, ...), libconfig rejects duplicates:\n"
            "// name = \"Kitchen\";\n")
        log.info("Created %s", custom_file)


def custom_name(custom_file: Path):
    """A `name = "...";` in the custom file replaces the generated one (libconfig
    rejects a setting defined twice) and is also passed on the command line."""
    try:
        m = re.search(r'^\s*name\s*=\s*"((?:[^"\\]|\\.)*)"\s*;',
                      custom_file.read_text(), re.M)
    except OSError:
        return None
    return re.sub(r'\\(.)', r'\1', m.group(1)) if m else None


# Cast groups (and stereo pairs) refuse to launch custom receiver apps, and a
# Nest Mini runs it but has no Web Audio to play it with, so these keep the
# Default Media Receiver unless their -cast.json says otherwise.
CAST_GROUP_MODEL = "Google Cast Group"
DEFAULT_RECEIVER_MODELS = {CAST_GROUP_MODEL, "Google Nest Mini"}


def cast_stream_options(name: str, model: str = "") -> dict:
    """
    A Cast zone's settings from /config/shairport-sync/config/<name>-cast.json,
    read when the zone starts. "receiver" is "sendspin" (the default: the
    Sendspin Cast receiver, in sync with the other zones) or "default" (the
    Default Media Receiver, a few seconds behind). For "sendspin",
    "sync_delay_ms" sets the receiver's output delay (default: by Cast model).
    For "default", "stream_format" (flac, the default, wav or mp3) and
    "stream_type" (LIVE or BUFFERED) set the stream it loads.

    A Cast group or Nest Mini defaults to "default": groups refuse to launch
    other apps, and a Nest Mini cannot play the Sendspin receiver's audio.

    :param name: The zone's system name.
    :param model: The Cast device's model name.
    """
    path = CONFIG_DIR / f"{name}-cast.json"
    out = {"receiver": "default" if model in DEFAULT_RECEIVER_MODELS else "sendspin"}
    try:
        raw = json.loads(path.read_text())
    except FileNotFoundError:
        return out
    except (OSError, ValueError) as exc:
        log.warning("Ignoring %s: %s", path, exc)
        return out
    if not isinstance(raw, dict):
        log.warning("Ignoring %s: not a JSON object", path)
        return out
    receiver = str(raw.get("receiver", "")).strip().lower()
    if receiver in ("sendspin", "default"):
        out["receiver"] = receiver
    elif receiver:
        log.warning("%s: receiver must be sendspin or default, not %r", path, receiver)
    if "sync_delay_ms" in raw:
        try:
            out["sync_delay_ms"] = int(raw["sync_delay_ms"])
        except (TypeError, ValueError):
            log.warning("%s: sync_delay_ms must be a whole number of ms", path)
    fmt = str(raw.get("stream_format", "")).strip().lower()
    typ = str(raw.get("stream_type", "")).strip().upper()
    if fmt in ("wav", "flac", "mp3"):
        out["stream_format"] = fmt
    elif fmt:
        log.warning("%s: stream_format must be wav, flac or mp3, not %r", path, fmt)
    if typ in ("LIVE", "BUFFERED"):
        out["stream_type"] = typ
    elif typ:
        log.warning("%s: stream_type must be LIVE or BUFFERED, not %r", path, typ)
    log.info("Cast settings for '%s' from %s: %s", name, path.name, out)
    return out


# A negative latency offset makes shairport-sync play that much earlier,
# which only works within the lead time the sender gives (an iPhone about
# 1.1 s), so the measured Cast delay is offset only up to this much.
CAST_OFFSET_CAP_SECONDS = 0.9


def cast_delay_file(name: str) -> Path:
    """Where cast_bridge_zone.py keeps the zone's last measured Cast delay."""
    return CONFIG_DIR / f"{name}-cast-delay.json"


# How early shairport-sync starts a Sendspin zone's audio: the time the
# bridge has to get each chunk to the receiver before it is due. Within the
# lead an iPhone gives (about 1.1 s), and above the receiver's ~0.3 s minimum.
SENDSPIN_LEAD_SECONDS = 0.6
_OFFSET_SETTING = re.compile(
    r'^\s*audio_backend_latency_offset_in_seconds\s*=\s*([-+]?[0-9.]+)', re.M)


def custom_offset(custom_file: Path) -> float | None:
    """The latency offset the zone's custom file sets, if it sets one."""
    try:
        m = _OFFSET_SETTING.search(custom_file.read_text())
    except OSError:
        return None
    return float(m.group(1)) if m else None


def sendspin_lead(name: str) -> float:
    """
    How early a Sendspin zone's audio leaves shairport-sync: the custom
    file's latency offset if it sets one, else SENDSPIN_LEAD_SECONDS.

    :param name: The zone's system name.
    """
    offset = custom_offset(CONFIG_DIR / f"{name}-ap2.custom")
    if offset is None:
        return SENDSPIN_LEAD_SECONDS
    if offset > -0.3:
        log.warning("'%s': its custom latency offset %.2f s leaves the Sendspin receiver "
                    "too little time; use -0.3 or less", name, offset)
    return max(-offset, 0.0)


def cast_offset_line(name: str, custom_file: Path, receiver: str = "default") -> str:
    """
    A latency offset line for the zone. For a Sendspin zone it starts the
    audio SENDSPIN_LEAD_SECONDS early; for the Default Media Receiver, early
    by its measured Cast delay, capped at CAST_OFFSET_CAP_SECONDS. Empty if
    the custom file sets an offset of its own (libconfig rejects a setting
    defined twice), or if no delay has been measured yet.

    :param name: The zone's system name.
    :param custom_file: The zone's -ap2.custom file.
    :param receiver: "sendspin" or "default".
    """
    if custom_offset(custom_file) is not None:
        log.info("'%s': latency offset set in %s; using it", name, custom_file.name)
        return ""
    if receiver == "sendspin":
        return f"  audio_backend_latency_offset_in_seconds = -{SENDSPIN_LEAD_SECONDS:.3f};\n"
    path = cast_delay_file(name)
    try:
        delay = float(json.loads(path.read_text())["delay_s"])
    except FileNotFoundError:
        return ""
    except (OSError, ValueError, KeyError, TypeError) as exc:
        log.warning("Ignoring %s: %s", path, exc)
        return ""
    offset = min(delay, CAST_OFFSET_CAP_SECONDS)
    if offset < 0.05:
        return ""
    log.info("'%s': measured Cast delay %.2f s; starting its audio %.2f s early "
             "(latency offset -%.2f s)", name, delay, offset, offset)
    return f"  audio_backend_latency_offset_in_seconds = -{offset:.3f};\n"


def volume_file(fifo: str) -> str:
    """Where a Cast zone's shairport-sync writes each AirPlay volume (dB,
    -30..0, -144 for mute) for cast_bridge_zone.py to set on the Cast
    device. The audio itself stays at full scale (ignore_volume_control),
    so a volume change takes effect at once instead of after the Cast
    device's playback buffer."""
    return str(Path(fifo).with_suffix(".volume"))


def start_shairport(name: str, fifo: str, port: int, udp_port_base: int,
                    receiver: str = "default") -> subprocess.Popen:
    PIPE_DIR.mkdir(parents=True, exist_ok=True)
    if not os.path.exists(fifo):
        os.mkfifo(fifo)

    config_file = CONFIG_DIR / f"{name}-ap2.conf"
    custom_file = CONFIG_DIR / f"{name}-ap2.custom"
    log_file = LOG_DIR / f"{name}-ap2.log"
    LOG_DIR.mkdir(parents=True, exist_ok=True)

    ensure_custom_file(custom_file)
    override = custom_name(custom_file)
    display_name = override or name
    if override:
        name_line = ""  # the custom file supplies `name`
    else:
        escaped = name.replace("\\", "\\\\").replace('"', '\\"')
        name_line = f'  name = "{escaped}";\n'

    iface_line = f'  interface = "{AIRPLAY_INTERFACE}";\n' if AIRPLAY_INTERFACE else ""
    offset_line = cast_offset_line(name, custom_file, receiver)
    config_file.write_text(f"""\
general :
{{
{name_line}  port = {port};
{iface_line}  output_backend = "pipe";
  udp_port_base = {udp_port_base};
  mdns_backend = "avahi";
  audio_backend_buffer_desired_length_in_seconds = 0.1;
  audio_decoded_buffer_desired_length_in_seconds = 0.35;
  audio_backend_buffer_interpolation_threshold_in_seconds = 0.05;
  ignore_volume_control = "yes";
  run_this_when_volume_is_set = "/bin/sh -c 'echo $1 > {volume_file(fifo)}' cast_volume";
{offset_line}  @include "{custom_file}"
}};
sessioncontrol :
{{
  allow_session_interruption = "yes";
}};
diagnostics :
{{
//  log_show_time_since_startup = "yes";
//  log_show_time_since_last_message = "no";
}};
pipe :
{{
  name = "{fifo}";
  output_rate = {PIPE_SAMPLE_RATE};
  output_format = "{PIPE_OUTPUT_FORMAT}";
}};
{mqtt_zone.mqtt_block(display_name)}""")

    mqtt_zone.publish_discovery(display_name)
    log.info("Starting shairport-sync for '%s' (%s) on port %d -> %s", name, display_name, port, fifo)
    log_fh = open_log(log_file)
    return subprocess.Popen(
        ["shairport-sync", "-a", display_name, "-p", str(port), "-c", str(config_file), shairport_verbosity()],
        stdout=log_fh, stderr=subprocess.STDOUT,
    )


def start_bridge_worker(zone: dict) -> subprocess.Popen:
    LOG_DIR_CB = CASTBRIDGE_DIR / "logs"
    LOG_DIR_CB.mkdir(parents=True, exist_ok=True)
    log_fh = open_log(LOG_DIR_CB / f"{safe_name(zone['name'])}-bridge.log")
    return subprocess.Popen(
        [sys.executable, "/usr/sbin/cast_bridge_zone.py", json.dumps(zone)],
        stdout=log_fh, stderr=subprocess.STDOUT,
    )


OPT_IN_FILE = Path(os.environ.get("CAST_OPT_IN_FILE", "/data/zones_opt_in"))
DISCOVERED_FILE = CASTBRIDGE_DIR / "discovered.json"


def wanted(name: str) -> bool:
    """Zones are opt-in (enabled_zones, the web panel's AirPlay checkbox)
    once remap_sinks.py --first-run has run; before that every Cast device
    found gets a zone, as it always did."""
    if not OPT_IN_FILE.exists():
        return True
    try:
        return name in (json.loads(OPTIONS_FILE.read_text()).get("enabled_zones") or [])
    except (OSError, ValueError, AttributeError):
        return False


def options_mtime() -> float:
    try:
        return OPTIONS_FILE.stat().st_mtime
    except OSError:
        return 0.0


def main():
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    CASTBRIDGE_DIR.mkdir(parents=True, exist_ok=True)
    PIPE_DIR.mkdir(parents=True, exist_ok=True)
    log.info("audio pipes in %s", PIPE_DIR)
    if PIPE_DIR != OLD_PIPE_DIR:       # FIFOs left in the old place on the disk
        for p in OLD_PIPE_DIR.glob("*.pipe"):
            try:
                p.unlink()
            except OSError:
                pass

    disc = Discovery()
    log.info("Discovering Cast devices (%ds), then listening for new ones...",
             DISCOVERY_TIMEOUT_SECONDS)
    time.sleep(DISCOVERY_TIMEOUT_SECONDS)
    devices = {}     # safe_name -> object with .cast_info, bridged or bridgeable
    excluded = set()  # safe names left alone (native AirPlay 2)

    def consider(found, own):
        """Sorts newly seen devices into devices / excluded; returns the new names."""
        new = []
        for c in found:
            name = safe_name(c.cast_info.friendly_name)
            if name in devices or name in excluded:
                continue
            if disc.has_airplay2(c.cast_info.friendly_name, own):
                excluded.add(name)
                log.info("Excluding '%s' from Cast Bridge (already advertising its own "
                         "AirPlay 2 receiver)", c.cast_info.friendly_name)
                continue
            devices[name] = c
            new.append(name)
        return new

    first, _ = disc.ready(0)
    consider(first, set())
    if devices:
        log.info("Found %d Cast device(s): %s", len(devices),
                 ", ".join(c.cast_info.friendly_name for c in devices.values()))
    else:
        log.warning("No Cast devices found yet; still listening for them.")

    def publish_devices():
        # The web panel lists these, so a Cast zone that is off can be switched on.
        tmp = DISCOVERED_FILE.with_name(DISCOVERED_FILE.name + ".tmp")
        tmp.write_text(json.dumps([{"key": k, "name": c.cast_info.friendly_name}
                                   for k, c in devices.items()]))
        os.replace(tmp, DISCOVERED_FILE)
    publish_devices()

    zones = {}  # safe_name -> {"shairport": Popen, "bridge": Popen, "zone": dict, "sp_port": int, "udp_base": int}
    udp_bases = {}

    def start_zones(names):
        # Held until the map is saved, so sink_zone_manager.py cannot add a
        # zone between our load and our save (which would then be
        # overwritten by our stale copy).
        port_map_lock_fh = lock_port_map()
        port_map = load_name_port_map(PORT_MAP_FILE)
        http_port_map = load_name_port_map(HTTP_PORT_MAP_FILE)
        for name in names:
            cast = devices[name]
            friendly = cast.cast_info.friendly_name
            sp_port = get_or_assign_port(name, port_map, SHAIRPORT_PORT_BASE)
            http_port = get_or_assign_port(name, http_port_map, HTTP_PORT_BASE)
            fifo = str(PIPE_DIR / f"{name}.pipe")
            # Each zone needs its own UDP port range (shairport-sync's AP2
            # timing/control/data channels); one per device for this run.
            udp_base = udp_bases.setdefault(name, UDP_PORT_BASE + 10 * len(udp_bases))
            options = cast_stream_options(name, cast.cast_info.model_name)
            sp_proc = start_shairport(name, fifo, sp_port, udp_base, options["receiver"])
            zone = {
                "name": friendly,
                "fifo": fifo,
                "chromecast_name": friendly,
                "chromecast_host": cast.cast_info.host,
                "chromecast_port": cast.cast_info.port,
                "chromecast_uuid": str(cast.cast_info.uuid),
                "chromecast_model_name": cast.cast_info.model_name,
                "http_port": http_port,
                "sample_rate": PIPE_SAMPLE_RATE,
                "sample_format": FFMPEG_INPUT_FORMAT,
                "channels": 2,
                "delay_file": str(cast_delay_file(name)),
            }
            zone.update(options)
            if options["receiver"] == "sendspin":
                zone["lead_s"] = sendspin_lead(name)
            bridge_proc = start_bridge_worker(zone)
            zones[name] = {"shairport": sp_proc, "bridge": bridge_proc, "zone": zone,
                           "sp_port": sp_port, "udp_base": udp_base}
        save_name_port_map(PORT_MAP_FILE, port_map)
        save_name_port_map(HTTP_PORT_MAP_FILE, http_port_map)
        port_map_lock_fh.close()  # releases the flock

    def stop_zone(name):
        entry = zones.pop(name)
        log.info("Stopping zone '%s' (switched off)", name)
        for p in (entry["shairport"], entry["bridge"]):
            p.terminate()
        for p in (entry["shairport"], entry["bridge"]):
            try:
                p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                p.kill()

    off = [n for n in devices if not wanted(n)]
    if off:
        log.info("Cast zone(s) switched off, not starting: %s", ", ".join(off))
    start_zones([n for n in devices if wanted(n)])

    log.info("All zones started (%d). Supervising.", len(zones))

    mtime = options_mtime()
    try:
        while True:
            found, settling = disc.ready(AIRPLAY2_PROBE_SECONDS)
            # Wake on a discovery event, or soon if a device is still settling.
            disc.wake.wait(2 if settling else SUPERVISE_INTERVAL_SECONDS)
            disc.wake.clear()
            found, _ = disc.ready(AIRPLAY2_PROBE_SECONDS)
            if found:
                new = consider(found, {n.lower() for n in zones})
                for c in found:
                    name = safe_name(c.cast_info.friendly_name)
                    old = devices.get(name)
                    if old is None or name in new:
                        continue
                    if c.cast_info.uuid != old.cast_info.uuid:
                        # Another device with the same name: a stereo pair
                        # advertises its own name from the speaker (port 8009)
                        # and from the pair (port 32xxx). Not a move.
                        continue
                    devices[name] = c
                    if name in zones and (old.cast_info.host, old.cast_info.port) != \
                            (c.cast_info.host, c.cast_info.port):
                        # Same device at a new address: point its bridge there.
                        log.info("Cast device '%s' moved to %s:%s; restarting its bridge",
                                 name, c.cast_info.host, c.cast_info.port)
                        entry = zones[name]
                        entry["zone"]["chromecast_host"] = c.cast_info.host
                        entry["zone"]["chromecast_port"] = c.cast_info.port
                        entry["bridge"].terminate()   # restarted below with the new address
                        try:
                            entry["bridge"].wait(timeout=5)
                        except subprocess.TimeoutExpired:
                            entry["bridge"].kill()
                if new:
                    log.info("New Cast device(s) found: %s", ", ".join(new))
                    publish_devices()
                    add = [n for n in new if wanted(n)]
                    off = [n for n in new if not wanted(n)]
                    if off:
                        log.info("Not starting (switched off; tick AirPlay in the web panel): %s",
                                 ", ".join(off))
                    if add:
                        start_zones(add)
            if options_mtime() != mtime:
                # The web panel switched a zone on or off.
                mtime = options_mtime()
                for name in [n for n in zones if not wanted(n)]:
                    stop_zone(name)
                add = [n for n in devices if n not in zones and wanted(n)]
                if add:
                    log.info("Starting switched-on Cast zone(s): %s", ", ".join(add))
                    start_zones(add)
            for name, entry in zones.items():
                if entry["shairport"].poll() is not None:
                    log.warning("shairport-sync for '%s' died, restarting", name)
                    entry["shairport"] = start_shairport(
                        name, entry["zone"]["fifo"], entry["sp_port"], entry["udp_base"],
                        entry["zone"]["receiver"])
                if entry["bridge"].poll() is not None:
                    log.warning("bridge worker for '%s' died, restarting", name)
                    entry["bridge"] = start_bridge_worker(entry["zone"])
    except KeyboardInterrupt:
        pass
    finally:
        disc.close()
        for entry in zones.values():
            entry["shairport"].terminate()
            entry["bridge"].terminate()


if __name__ == "__main__":
    main()

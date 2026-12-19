"""
Play a test tone on one Cast device through the Sendspin Cast receiver.

A standalone test, separate from the Cast Bridge. It starts a Sendspin server of
its own, launches the receiver app on the Cast device, pairs with the token the
app reports, plays a tone and logs the sync error the receiver reports.

Run it inside the add-on, while nothing else plays to the device:

    python3 cast_sendspin_test.py "Attic speaker"
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import math
import socket
import statistics
import time

import pychromecast
from pychromecast.controllers import BaseController

from aiosendspin.models.types import PairMethod
from aiosendspin.noise import Identity, InMemoryServerPairingStore
from aiosendspin.noise.pairing import PairingAttempt
from aiosendspin.noise.pairing_token import decode_psk_token
from aiosendspin.server.audio import AudioFormat
from aiosendspin.server.server import ClientConnectedEvent, SendspinServer

NAMESPACE = "urn:x-cast:sendspin"
SAMPLE_RATE = 48000
CHUNK_MS = 20
BUFFER_US = 1_500_000  # audio committed ahead of its play time

log = logging.getLogger("cast_sendspin_test")


class ReceiverChannel(BaseController):
    """The Sendspin namespace of the receiver app: identity, status and logs."""

    def __init__(self, app_id: str, loop: asyncio.AbstractEventLoop):
        super().__init__(NAMESPACE, supporting_app_id=app_id)
        self._loop = loop
        self.identity: asyncio.Future = loop.create_future()
        self.sync_errors_ms: list[float] = []
        self.playing = False

    def receive_message(self, _message, data: dict) -> bool:
        """Handles a message from the receiver app (on pychromecast's thread)."""
        self._loop.call_soon_threadsafe(self._handle, data)
        return True

    def _handle(self, data: dict):
        kind = data.get("type")
        if kind == "identity":
            if not self.identity.done():
                self.identity.set_result(data)
        elif kind == "status":
            info = data.get("syncInfo") or {}
            sync = data.get("sync") or {}
            self.playing = data.get("state") == "playing"
            if self.playing and "syncErrorMs" in info:
                self.sync_errors_ms.append(float(info["syncErrorMs"]))
            log.info(
                "Receiver %s: clock %s (offset %s, error %s), sync error %s ms, "
                "drift %s %%, resyncs %s",
                data.get("state"),
                "synced" if sync.get("synced") else "not synced",
                sync.get("offset"),
                sync.get("error"),
                info.get("syncErrorMs"),
                info.get("clockDriftPercent"),
                info.get("resyncCount"),
            )
        elif kind == "receiver_log":
            log.info("Receiver log %s: %s", data.get("level"), data.get("message"))
        else:
            log.debug("Receiver message: %s", data)


def local_ip_for(host: str) -> str:
    """The address of this host on the route to the Cast device."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.connect((host, 8009))
        return sock.getsockname()[0]


def find_cast(name: str):
    """
    Finds the Cast device by its name and connects to it. The discovery browser
    is returned too: its zeroconf instance must keep running while connected.
    """
    casts, browser = pychromecast.get_listed_chromecasts(friendly_names=[name])
    if not casts:
        browser.stop_discovery()
        raise SystemExit(f"No Cast device named {name!r} found")
    cast = casts[0]
    cast.wait(timeout=10)
    return cast, browser


def tone_chunks(freq: float, level: float):
    """Endless 16-bit stereo chunks of a sine tone, 1 s on and 1 s off."""
    frames = SAMPLE_RATE * CHUNK_MS // 1000
    n = 0
    while True:
        out = bytearray()
        for i in range(frames):
            t = (n + i) / SAMPLE_RATE
            on = int(t) % 2 == 0
            v = int(level * 32767 * math.sin(2 * math.pi * freq * t)) if on else 0
            out += v.to_bytes(2, "little", signed=True) * 2
        n += frames
        yield bytes(out)


async def run(args: argparse.Namespace):
    loop = asyncio.get_running_loop()
    cast, browser = await asyncio.to_thread(find_cast, args.name)
    ip = args.ip or local_ip_for(cast.cast_info.host)
    log.info("Found %s at %s (%s); this server is at %s:%d", args.name,
             cast.cast_info.host, cast.cast_info.model_name, ip, args.port)

    server = SendspinServer(loop, Identity.generate(), "AirPlay 2 Multiroom Cast test",
                            pairing_store=InMemoryServerPairingStore())
    await server.start_server(port=args.port, host="0.0.0.0", advertise_addresses=[],
                              discover_clients=False)

    channel = ReceiverChannel(args.app_id, loop)
    cast.register_handler(channel)
    log.info("Launching receiver app %s", args.app_id)
    await asyncio.to_thread(cast.start_app, args.app_id, True, 20)
    for attempt in range(5):
        # the app registers its message listener shortly after it starts
        await asyncio.to_thread(channel.send_message, {"type": "identify"})
        try:
            identity = await asyncio.wait_for(asyncio.shield(channel.identity), 3)
            break
        except TimeoutError:
            log.info("No identity yet (attempt %d)", attempt + 1)
    else:
        raise SystemExit("The receiver app did not report its identity")
    token = decode_psk_token(identity["pairingToken"])
    client_id = identity["clientId"]
    if token.client_id != client_id:
        raise SystemExit("The pairing token does not belong to the reported client id")
    log.info("Receiver identity %s…", client_id[:12])

    paired = asyncio.Event()

    async def pair():
        try:
            await server.initiate_pairing(client_id, PairingAttempt(
                PairMethod.PAIRING_PSK, client_id=token.client_id,
                pairing_psk=token.pairing_psk))
            log.info("Paired with the receiver")
        except Exception as exc:  # noqa: BLE001 - reported, the wait below fails
            log.error("Pairing failed: %r", exc)

    def on_event(_server, event):
        if isinstance(event, ClientConnectedEvent) and event.client_id == client_id:
            client = server.get_client(client_id)
            if client is not None and client.is_paired:
                paired.set()
            else:
                log.info("Receiver connected unpaired, pairing")
                loop.create_task(pair())

    server.add_event_listener(on_event)
    config = {"type": "config", "serverUrl": f"ws://{ip}:{args.port}",
              "playerName": f"{args.name} (test)", "syncDelay": args.sync_delay,
              "codecs": [args.codec], "receiverLogLevel": args.receiver_log}
    await asyncio.to_thread(channel.send_message, config)

    deadline = time.monotonic() + 30
    while not paired.is_set():
        client = server.get_client(client_id)
        if client is not None and client.is_paired and client.connection is not None:
            paired.set()
            break
        if time.monotonic() > deadline:
            raise SystemExit("The receiver did not connect and pair within 30 s")
        await asyncio.sleep(0.2)
    client = server.get_client(client_id)
    for _ in range(50):
        if any("player" in r for r in client.negotiated_role_ids):
            break
        await asyncio.sleep(0.2)
    log.info("Receiver roles: %s", sorted(client.negotiated_role_ids))

    stream = client.group.start_stream()
    fmt = AudioFormat(sample_rate=SAMPLE_RATE, bit_depth=16, channels=2)
    chunks = tone_chunks(args.freq, args.level)
    first_play_us = None
    end = time.monotonic() + args.seconds
    log.info("Playing a %g Hz tone (1 s on, 1 s off) for %d s", args.freq, args.seconds)
    while time.monotonic() < end:
        stream.prepare_audio(next(chunks), fmt)
        play_us = await stream.commit_audio()
        if first_play_us is None:
            first_play_us = play_us
            log.info("First chunk plays %.0f ms after it was committed",
                     (play_us - server.clock.now_us()) / 1000)
        await stream.sleep_to_limit_buffer(BUFFER_US)
    await asyncio.sleep(BUFFER_US / 1e6 + 1)
    client.group.stop_stream()

    errors = channel.sync_errors_ms
    if errors:
        log.info("Sync error while playing: median %.1f ms, %.1f to %.1f ms (%d reports)",
                 statistics.median(errors), min(errors), max(errors), len(errors))
    else:
        log.warning("The receiver reported no sync error while playing")
    await asyncio.to_thread(cast.quit_app)
    await server.close()
    cast.disconnect()
    browser.stop_discovery()


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("name", help="the Cast device's name, e.g. 'Attic speaker'")
    parser.add_argument("--app-id", default="FB2B8FD2", help="receiver app id")
    parser.add_argument("--port", type=int, default=8928,
                        help="port of this Sendspin server (MA's Sendspin uses 8927)")
    parser.add_argument("--ip", help="address the receiver connects to (default: found)")
    parser.add_argument("--codec", default="pcm", choices=["pcm", "flac"])
    parser.add_argument("--seconds", type=int, default=30)
    parser.add_argument("--freq", type=float, default=440.0)
    parser.add_argument("--level", type=float, default=0.2, help="tone level, 0 to 1")
    parser.add_argument("--sync-delay", type=int, default=0, help="receiver delay in ms")
    parser.add_argument("--receiver-log", default="warn",
                        choices=["off", "error", "warn", "info", "debug"])
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    for name in ("pychromecast", "aiosendspin", "zeroconf"):
        if not args.verbose:
            logging.getLogger(name).setLevel(logging.WARNING)
    asyncio.run(run(args))


if __name__ == "__main__":
    main()

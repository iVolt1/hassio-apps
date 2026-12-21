#!/usr/bin/env python3
"""
cast_sendspin.py — a Cast zone that plays through the Sendspin Cast receiver
instead of the Default Media Receiver.

The zone's worker runs a Sendspin server of its own on the zone's port,
launches the receiver app on the Cast device, pairs with the token the app
reports, and sends it the PCM shairport-sync writes to the zone's FIFO. Each
chunk is stamped with the time it is due: shairport-sync starts the zone's
audio `lead_s` early (its latency offset), so a chunk is due that long after
it arrives. The receiver keeps its clock in step with this server's and plays
each chunk at its time, so the zone plays in sync with the other AirPlay
zones instead of a few seconds behind them.

Run by cast_bridge_zone.py for zones whose receiver is "sendspin". If the
receiver cannot be started on the device (it refuses the app, the app cannot
play audio there, or it never connects), the zone plays through the Default
Media Receiver instead until it restarts.
"""

import asyncio
import logging
import statistics
import threading
import time
from collections import deque
from pathlib import Path

import pychromecast
from pychromecast.controllers import BaseController

from aiosendspin.models.types import PairMethod
from aiosendspin.noise import Identity, InMemoryServerPairingStore
from aiosendspin.noise.pairing import PairingAttempt
from aiosendspin.noise.pairing_token import decode_psk_token
from aiosendspin.server.audio import AudioFormat
from aiosendspin.server.server import ClientConnectedEvent, SendspinServer

from cast_bridge_zone import CastZoneWorker, PcmBroadcast, local_ip_for_route_to

log = logging.getLogger("cast_sendspin")

# The Sendspin Cast receiver, published from github.com/iVolt1/cast.
DEFAULT_APP_ID = "FB2B8FD2"
NAMESPACE = "urn:x-cast:sendspin"
# The receiver's own output delay, in ms, by Cast model (from Music Assistant).
MODEL_SYNC_DELAY_MS = {"Google Home Mini": 90, "Google Nest Mini": 227,
                       "Chromecast Audio": 135, "Google Nest Hub": 0, "LG SPx": 170}
FALLBACK_SYNC_DELAY_MS = 130

CHUNK_SECONDS = 0.02  # audio per commit
GAP_SECONDS = 0.5  # no PCM this long: a flush or pause, timed afresh
IDLE_SECONDS = 5  # no PCM this long: the session ended
# Chunk timing follows the arrival of PCM; it is set again when the
# earliest arrival of the last few seconds moves this far from it.
RETIME_WINDOW_SECONDS = 5
RETIME_THRESHOLD_US = 15_000
MIN_SEND_AHEAD_US = 150_000  # less than this ahead and the receiver may drop it
CONNECT_TIMEOUT_SECONDS = 30
SYNC_REPORT_SECONDS = 60


class ReceiverChannel(BaseController):
    """The receiver app's Sendspin namespace: its identity, status and logs."""

    def __init__(self, worker: "SendspinZoneWorker", app_id: str):
        super().__init__(NAMESPACE, supporting_app_id=app_id)
        self._worker = worker
        self._loop = None
        self._identity = None

    def bind(self, loop: asyncio.AbstractEventLoop):
        self._loop = loop

    def new_identity_future(self) -> asyncio.Future:
        self._identity = self._loop.create_future()
        return self._identity

    def receive_message(self, _message, data: dict) -> bool:
        """Runs on pychromecast's thread."""
        if self._loop is not None:
            self._loop.call_soon_threadsafe(self._handle, data)
        return True

    def _handle(self, data: dict):
        kind = data.get("type")
        if kind == "identity":
            if self._identity is not None and not self._identity.done():
                self._identity.set_result(data)
        elif kind == "status":
            self._worker.on_receiver_status(data)
        elif kind == "receiver_log":
            log.info("[%s] Receiver %s: %s", self._worker.name, data.get("level"),
                     data.get("message"))


class SendspinZoneWorker:
    def __init__(self, zone: dict):
        self._zone = zone
        self.name = zone["name"]
        self.chromecast_name = zone.get("chromecast_name")
        self.chromecast_host = zone.get("chromecast_host")
        self.chromecast_port = zone.get("chromecast_port", 8009)
        self.chromecast_uuid = zone.get("chromecast_uuid")
        self.model = zone.get("chromecast_model_name", "")
        self.port = int(zone["http_port"])
        self.sample_rate = int(zone.get("sample_rate", 48000))
        self.channels = int(zone.get("channels", 2))
        self.bit_depth = 16 if zone.get("sample_format", "s32le").startswith("s16") else 32
        self.lead_us = int(float(zone.get("lead_s", 0.6)) * 1_000_000)
        self.app_id = zone.get("app_id") or DEFAULT_APP_ID
        self.codec = zone.get("codec", "flac")
        delay = zone.get("sync_delay_ms")
        self.sync_delay_ms = int(delay) if delay is not None else MODEL_SYNC_DELAY_MS.get(
            self.model, FALLBACK_SYNC_DELAY_MS)

        self._pcm = PcmBroadcast(zone["fifo"], self.name)
        self._stop = threading.Event()
        # set when this zone stops, or stops using the Sendspin receiver
        self._done = threading.Event()
        self._fallback = None  # the Default Media Receiver worker, once falling back
        self._volume_file = Path(zone["fifo"]).with_suffix(".volume")
        self._volume = None
        self._cast = None
        self._channel = ReceiverChannel(self, self.app_id)
        self._server = None
        self._client_id = None
        self._token = None
        self._loop = None
        self._sync_errors = []
        self._receiver_state = None
        self._receiver_message = None

    # -- receiver status ------------------------------------------------
    def on_receiver_status(self, data: dict):
        state = data.get("state")
        if state != self._receiver_state:
            self._receiver_state = state
            self._receiver_message = data.get("message")
            log.info("[%s] Receiver %s%s", self.name, state,
                     f": {data['message']}" if data.get("message") else "")
        info = data.get("syncInfo") or {}
        if data.get("state") == "playing" and info.get("syncErrorMs") is not None:
            self._sync_errors.append(float(info["syncErrorMs"]))

    def _report_sync(self):
        errors, self._sync_errors = self._sync_errors, []
        if errors:
            log.info("[%s] Receiver sync error: median %.1f ms, %.1f to %.1f ms (%d reports)",
                     self.name, statistics.median(errors), min(errors), max(errors),
                     len(errors))

    # -- AirPlay volume -> Cast device volume (as the Default Media
    # Receiver path does: the audio stays at full scale) ---------------
    def _watch_volume(self):
        def mtime():
            try:
                return self._volume_file.stat().st_mtime_ns
            except OSError:
                return None
        seen = mtime()
        while not self._done.wait(0.1):
            now = mtime()
            if now is None or now == seen:
                continue
            try:
                db = float(self._volume_file.read_text().split()[0])
            except (OSError, ValueError, IndexError):
                continue
            seen = now
            level = CastZoneWorker.cast_level(db)
            if level != self._volume:
                self._volume = level
                log.info("[%s] Cast volume %.2f (AirPlay %.1f dB)", self.name, level, db)
                self._apply_volume()

    def _apply_volume(self):
        cast, level = self._cast, self._volume
        if cast is None or level is None:
            return
        try:
            cast.set_volume(level)
        except Exception:
            log.warning("[%s] Could not set the Cast device volume", self.name, exc_info=True)

    # -- Cast device ------------------------------------------------------
    def _connect_cast(self):
        """Connects to the Cast device found at the manager's discovery."""
        if not (self.chromecast_host and self.chromecast_host != "unknown"
                and self.chromecast_uuid):
            raise RuntimeError(f"no address for Cast device {self.chromecast_name!r}")
        cast = pychromecast.get_chromecast_from_host(
            (self.chromecast_host, self.chromecast_port, self.chromecast_uuid,
             self.model, self.chromecast_name), timeout=10)
        cast.wait(timeout=15)
        cast.register_handler(self._channel)
        return cast

    async def _launch_and_pair(self, loop):
        """Launches the receiver app, pairs with it and waits for its player role."""
        if self._cast is None:
            self._cast = await asyncio.to_thread(self._connect_cast)
        cast = self._cast
        log.info("[%s] Launching the Sendspin receiver (%s) on %s", self.name, self.app_id,
                 self.chromecast_name)
        try:
            await asyncio.to_thread(cast.start_app, self.app_id, True, 20)
        except pychromecast.error.RequestFailed:
            failure = cast.socket_client.receiver_controller.launch_failure
            reason = getattr(failure, "reason", None) or "no reason given"
            raise RuntimeError(f"{self.chromecast_name} refused to launch the receiver "
                               f"({reason})") from None
        for attempt in range(5):
            future = self._channel.new_identity_future()
            await asyncio.to_thread(self._channel.send_message, {"type": "identify"})
            try:
                identity = await asyncio.wait_for(future, 3)
                break
            except TimeoutError:
                log.info("[%s] No identity from the receiver yet (attempt %d)", self.name,
                         attempt + 1)
        else:
            raise RuntimeError("the receiver app did not report its identity")
        token = decode_psk_token(identity["pairingToken"])
        client_id = identity["clientId"]
        if token.client_id != client_id:
            raise RuntimeError("the receiver's pairing token is not for its client id")
        self._client_id = client_id
        self._token = token

        ip = local_ip_for_route_to(self.chromecast_host)
        self._receiver_state = None
        log.info("[%s] Receiver identity %s…; sending it ws://%s:%d", self.name,
                 client_id[:12], ip, self.port)
        await asyncio.to_thread(self._channel.send_message, {
            "type": "config", "serverUrl": f"ws://{ip}:{self.port}",
            "playerName": f"{self.name} (AirPlay)", "syncDelay": self.sync_delay_ms,
            "codecs": [self.codec], "receiverLogLevel": "info"})
        client = self._server.get_client(client_id)
        if client is not None and client.connection is not None and not client.is_paired:
            # Still running from before the add-on restarted, it reconnected by
            # itself before we knew its id, and it ignores a config with the same URL.
            log.info("[%s] The receiver is already connected; pairing with it", self.name)
            self._loop.create_task(self._pair(client_id))
        deadline = time.monotonic() + CONNECT_TIMEOUT_SECONDS
        while time.monotonic() < deadline:
            if self._receiver_state == "error":
                # e.g. a Nest Mini: "Audio output is not supported on this Cast device."
                raise RuntimeError(f"the receiver stopped: {self._receiver_message}")
            client = self._server.get_client(client_id)
            if (client is not None and client.is_paired and client.connection is not None
                    and any(r.startswith("player") for r in client.negotiated_role_ids)):
                log.info("[%s] Receiver paired and ready (sync delay %d ms)", self.name,
                         self.sync_delay_ms)
                self._apply_volume()
                return client
            await asyncio.sleep(0.2)
        raise RuntimeError("the receiver did not connect and pair in time")

    def _on_event(self, _server, event):
        if not (isinstance(event, ClientConnectedEvent) and event.client_id == self._client_id):
            return
        client = self._server.get_client(event.client_id)
        if client is None or not client.is_paired:
            self._loop.create_task(self._pair(event.client_id))

    async def _pair(self, client_id):
        token = self._token
        try:
            await self._server.initiate_pairing(client_id, PairingAttempt(
                PairMethod.PAIRING_PSK, client_id=token.client_id,
                pairing_psk=token.pairing_psk))
            log.info("[%s] Paired with the receiver", self.name)
        except Exception as exc:  # noqa: BLE001 - _launch_and_pair times out and says so
            log.warning("[%s] Pairing with the receiver failed: %r", self.name, exc)

    def _ready_client(self):
        """The receiver's client, if it is still connected, paired and a player."""
        if self._client_id is None:
            return None
        client = self._server.get_client(self._client_id)
        if (client is not None and client.is_paired and client.connection is not None
                and any(r.startswith("player") for r in client.negotiated_role_ids)):
            return client
        return None

    # -- PCM in, timed chunks out ---------------------------------------
    def _reader(self, loop, queue: asyncio.Queue):
        """Moves PCM from the FIFO broadcast to the event loop, with the
        time each read arrived (on the Sendspin server's clock)."""
        entry = self._pcm.subscribe()
        try:
            while not self._done.is_set():
                # (Broadcast.read_one waits on until data comes, whatever its timeout)
                with entry["cond"]:
                    if not entry["q"]:
                        entry["cond"].wait(GAP_SECONDS)
                    chunk = entry["q"].pop(0) if entry["q"] else None
                item = (chunk, self._server.clock.now_us()) if chunk else (None, 0)
                try:
                    loop.call_soon_threadsafe(queue.put_nowait, item)
                except RuntimeError:  # the loop closed: the zone fell back or stopped
                    break
        finally:
            self._pcm.unsubscribe(entry)

    async def _play_session(self, client, queue: asyncio.Queue):
        """Streams until the AirPlay session has been quiet for IDLE_SECONDS."""
        fmt = AudioFormat(sample_rate=self.sample_rate, bit_depth=self.bit_depth,
                          channels=self.channels)
        frame_bytes = self.bit_depth // 8 * self.channels
        batch_bytes = int(self.sample_rate * CHUNK_SECONDS) * frame_bytes
        stream = client.group.start_stream()
        stream.set_live_source(True)
        anchor_us = None  # arrival time of frame 0 of the current timing
        frames = 0  # frames read since then
        committed = 0  # frames committed since then
        window = deque()  # (arrival, arrival - expected) of recent reads
        pending = bytearray()
        quiet_since = time.monotonic()
        late_warned = False
        checked = time.monotonic()
        log.info("[%s] Streaming to the receiver (lead %.0f ms)", self.name, self.lead_us / 1000)
        try:
            while True:
                chunk, arrived_us = await queue.get()
                if chunk is None:
                    if time.monotonic() - quiet_since >= IDLE_SECONDS:
                        break
                    if anchor_us is not None:
                        log.info("[%s] PCM paused; timing afresh when it resumes", self.name)
                        anchor_us, pending = None, bytearray()
                    continue
                quiet_since = time.monotonic()
                n = len(chunk) // frame_bytes
                if anchor_us is not None and (arrived_us - anchor_us
                                              - frames * 1_000_000 // self.sample_rate
                                              > GAP_SECONDS * 1_000_000 / 2):
                    log.info("[%s] PCM resumed after a gap; timing afresh", self.name)
                    anchor_us, pending = None, bytearray()
                if anchor_us is None:
                    # when the first frame of this read left shairport-sync
                    anchor_us = arrived_us - n * 1_000_000 // self.sample_rate
                    frames = committed = 0
                    window.clear()
                frames += n
                # how much later than its timing this read arrived (0 when on time)
                lateness = arrived_us - (anchor_us + frames * 1_000_000 // self.sample_rate)
                window.append((arrived_us, lateness))
                while window and window[0][0] < arrived_us - RETIME_WINDOW_SECONDS * 1_000_000:
                    window.popleft()
                if arrived_us - window[0][0] > (RETIME_WINDOW_SECONDS - 1) * 1_000_000:
                    # the earliest read of the window arrived closest to on time
                    drift = min(x[1] for x in window)
                    if abs(drift) > RETIME_THRESHOLD_US:
                        log.info("[%s] PCM timing moved %+.1f ms; following it", self.name,
                                 drift / 1000)
                        anchor_us += drift
                        window.clear()
                pending += chunk
                if len(pending) < batch_bytes:
                    continue
                play_us = (anchor_us + committed * 1_000_000 // self.sample_rate
                           + self.lead_us)
                ahead = play_us - self._server.clock.now_us()
                if ahead < MIN_SEND_AHEAD_US and not late_warned:
                    late_warned = True
                    log.warning("[%s] Audio is due only %.0f ms after it is sent; the "
                                "receiver may drop it", self.name, ahead / 1000)
                stream.prepare_audio(bytes(pending), fmt)
                committed += len(pending) // frame_bytes
                pending = bytearray()
                await stream.commit_audio(play_start_us=play_us)
                if time.monotonic() - checked > 1:
                    checked = time.monotonic()
                    if self._ready_client() is None:
                        raise RuntimeError("the receiver disconnected")
        finally:
            client.group.stop_stream()
            log.info("[%s] AirPlay session ended; stream stopped", self.name)
            self._report_sync()

    async def _main(self):
        loop = self._loop = asyncio.get_running_loop()
        self._channel.bind(loop)
        self._server = SendspinServer(loop, Identity.generate(), f"AirPlay 2 Multiroom {self.name}",
                                      pairing_store=InMemoryServerPairingStore())
        self._server.add_event_listener(self._on_event)
        await self._server.start_server(port=self.port, host="0.0.0.0",
                                        advertise_addresses=[], discover_clients=False)
        log.info("[%s] Sendspin server on :%d for %s (%s)", self.name, self.port,
                 self.chromecast_name, self.model)
        queue: asyncio.Queue = asyncio.Queue()
        threading.Thread(target=self._reader, args=(loop, queue), daemon=True,
                         name=f"pcm-{self.name}").start()
        last_report = time.monotonic()
        while not self._done.is_set():
            chunk, _ = await queue.get()
            if time.monotonic() - last_report > SYNC_REPORT_SECONDS:
                last_report = time.monotonic()
                self._report_sync()
            if chunk is None:
                continue
            # an AirPlay session started: its first chunk is dropped, and
            # timing starts with the next ones once the receiver is ready
            try:
                client = self._ready_client() or await self._launch_and_pair(loop)
            except Exception as exc:
                log.warning("[%s] Could not start the Sendspin receiver (%s); playing "
                            "through the Default Media Receiver until the zone restarts",
                            self.name, exc, exc_info=not isinstance(exc, RuntimeError))
                await self._stop_sendspin()
                return True
            while not queue.empty():  # audio that arrived while launching is stale
                queue.get_nowait()
            try:
                await self._play_session(client, queue)
            except Exception:
                log.exception("[%s] Streaming to the receiver failed", self.name)
        return False

    async def _stop_sendspin(self):
        """Stops the Sendspin side: threads, server (freeing the port) and Cast connection."""
        self._done.set()
        await self._server.close()
        await self._server.stop_server()
        cast, self._cast = self._cast, None
        if cast is not None:
            await asyncio.to_thread(cast.disconnect, 5)

    def run(self):
        self._pcm.start()
        threading.Thread(target=self._watch_volume, daemon=True,
                         name=f"volume-{self.name}").start()
        if asyncio.run(self._main()) and not self._stop.is_set():
            # the FIFO reader carries on, so the session keeps its audio
            self._fallback = CastZoneWorker(self._zone, pcm=self._pcm)
            self._fallback.run()

    def stop(self):
        self._stop.set()
        self._done.set()
        if self._fallback is not None:
            self._fallback.stop()
        self._pcm.stop()

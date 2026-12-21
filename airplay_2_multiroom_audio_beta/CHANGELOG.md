# Changelog

All notable changes to the AirPlay 2 Multiroom Audio add-on are listed here.
Newest first. Format follows [Keep a Changelog](https://keepachangelog.com/).

## [0.240] - 2026-12-21 (beta)

### Changed

- Dockerfile cleaned up: shairport-sync is pinned to the 5.9 release tag
  (`SPS_TAG`) instead of following its master branch; the unused SSRC-0
  patch (fixed upstream in 5.9), its stale comments and `Dockerfile.txt` are
  removed.
- README: Cast stream format and volume, and the known limitations brought up
  to date for the Sendspin receiver and Nest Mini stereo pairs.

## [0.239] - 2026-12-21 (beta)

### Changed

- shairport-sync 5.9 (from 5.8.1-dev). It includes security fixes in session
  setup and pairing, and its MediaRemote relay is now built in by default,
  so iPhones, iPads and Macs can show now-playing information and controls for
  a zone. With 5.9 (and an updated Spotify app), picking a zone on an iPhone
  that is already playing no longer starts silent.

## [0.238] - 2026-12-20 (beta)

### Changed

- shairport-sync is built without the MediaRemote relay again. The 0.237 test
  answered its question: the iPhone sessions that arrive without a session key
  also lack `senderSupportsRelay`, so the relay can't be used to restart them.

## [0.237] - 2026-12-20 (beta)

### Changed

- Removed the 0.236 shairport-sync patch that refused a stream SETUP without a
  session key. iOS did reconnect at once, but it then waited for playback to be
  started again before sending the stream, so it still took two tries.
- shairport-sync is built with its experimental MediaRemote relay
  (`--with-mrp-relay`), to find out whether iPhones support relay. A zone's
  ap2 log shows "senderSupportsRelay is missing" (or "false") when the iPhone
  does not, and "TCP Remote Control event port opened" when an iPhone, iPad or
  Mac opens a remote-control connection.

## [0.236] - 2026-12-20 (beta)

### Fixed (test)

- Picking a speaker on an iPhone that was already playing could give silence
  until playback was stopped and started: iOS sent the stream SETUP without the
  session key (shk), and shairport-sync accepted a session it couldn't decrypt.
  shairport-sync is now patched to refuse that SETUP and close the connection,
  so that iOS opens a new one that has the key
  (see mikebrady/shairport-sync#2238). The log shows "no session key (shk) in
  the stream setup. Refusing it" when this happens.

## [0.235] - 2026-12-20 (beta)

### Changed

- Cast zones on the Default Media Receiver (groups, stereo pairs, Nest Minis)
  stream FLAC by default instead of WAV: lossless at about half the bitrate,
  which suits speakers on Wi-Fi. `{"stream_format": "wav"}` in the zone's
  `-cast.json` brings WAV back.

## [0.234] - 2026-12-19 (beta)

### Fixed

- After the add-on restarted, a Chromecast Audio could take about 50 s to
  start and then played through the Default Media Receiver instead of
  Sendspin. The Sendspin receiver was still running on the speaker and
  reconnected by itself before the bridge knew its ID, so it was never paired,
  and it ignores being sent the same server address again. The bridge now
  pairs with a receiver that is already connected.
- A Cast delay is saved for the next start only when its measurements agree
  (within 0.25 s) and it is under 5 s. Readings taken while a speaker was
  falling behind (up to 30 s) were being saved.

## [0.233] - 2026-12-19 (beta)

### Fixed

- A Cast stereo pair played nothing: it advertises its name twice, from the
  speaker (port 8009) and from the pair (port 32xxx), and the manager took
  each for a move to a new address and restarted the zone's bridge on every
  check, every 10 s. A zone now counts as moved only when the same Cast device
  (the same ID) turns up at a new address.

## [0.232] - 2026-12-19 (beta)

### Fixed

- Zones past the 16th started in AirPlay 1 mode, so the iPhone showed them
  without a checkbox and they couldn't join other rooms. nqptp, which keeps
  AirPlay 2 timing for every zone, has room for 16 zones and keeps a zone's
  place until the add-on restarts, so switching zones on and off or renaming
  them used places up too. It now has room for 64. A zone that hit this logs
  `NQPTP service not found` and `Startup in Classic AirPlay` in its
  `-ap2.log`.

## [0.230] - 2026-12-19 (beta)

### Fixed

- Google Nest Minis keep the Default Media Receiver too: the Sendspin receiver
  launches on them but has no Web Audio there, so it says the device does not
  work with Sendspin and closes. `{"receiver": "sendspin"}` still tries it.
- A Cast zone whose Sendspin receiver can't be started (the device refuses the
  app, the receiver reports an error such as no audio support, or it doesn't
  connect within 30 s) plays through the Default Media Receiver until the
  add-on restarts, instead of staying silent and retrying. The session keeps
  playing; the bridge log says why it fell back.

## [0.229] - 2026-12-18 (beta)

### Fixed

- Cast groups (model "Google Cast Group") keep the Default Media Receiver:
  they refuse to launch the Sendspin receiver, which left a group zone silent
  and retrying every 5 s. `{"receiver": "sendspin"}` in its `-cast.json` still
  tries it.
- A Cast zone whose receiver fails to launch tries again after 5 s, then 10,
  20 and so on up to a minute, instead of every 5 s.
- The bridge log says why a Cast device refused to launch the receiver (the
  reason it gives), the address it sends the receiver, and each change of the
  receiver's state ("connecting", "connected", "error: …"); the receiver's own
  log lines come at info level.

## [0.228] - 2026-12-18 (beta)

### Changed

- Cast zones play through the Sendspin Cast receiver (app `FB2B8FD2`,
  published from iVolt1/cast) instead of the Default Media Receiver. Each Cast
  zone's bridge runs a Sendspin server on the zone's port, launches the
  receiver, pairs with the token it reports and sends it each chunk with the
  time it is due, so the zone plays in sync with the other zones instead of
  about 3 s behind. shairport-sync starts the zone's audio 0.6 s early to give
  the bridge time to get it there. The receiver's output delay comes from the
  Cast model, or from `sync_delay_ms` in the zone's `-cast.json`.
- `{"receiver": "default"}` in a zone's `-cast.json` keeps the Default Media
  Receiver, with its measured-delay offset (0.225 to 0.227).

### Added

- `tools/cast_sendspin_test.py`, the standalone test that plays a tone through
  the receiver and reports its sync error (not part of the image).

## [0.227] - 2026-12-18 (beta)

### Added

- Cast zones offset their own measured delay. While a Cast zone plays, its
  bridge keeps the latest `Cast delay` median in
  `/config/shairport-sync/config/<zone>-cast-delay.json`. From the zone's
  next start, shairport-sync plays that much early, up to 0.9 s, since a
  sender gives only about a second of lead. The add-on log shows the offset
  used. An `audio_backend_latency_offset_in_seconds` in the zone's
  `-ap2.custom` file is used instead.

## [0.226] - 2026-12-18 (beta)

### Added

- Per-zone Cast stream settings, for finding what a Cast device buffers
  least: a file `/config/shairport-sync/config/<zone>-cast.json` (the zone's
  system name, as in its `-ap2.conf`) with `"stream_format"` (`wav`, `flac`
  or `mp3`; default `wav`) and/or `"stream_type"` (`LIVE` or `BUFFERED`;
  default `LIVE`), for example `{"stream_format": "flac"}`. Read when the
  add-on starts; the add-on log and the zone's bridge log show what is in
  use. Compare the `Cast delay` lines in the bridge log.

### Fixed

- The `Cast position …` line is logged once per stream, not again after
  each `Cast delay` report.

## [0.225] - 2026-12-18 (beta)

### Added

- Cast Bridge measures how late each Cast device plays: while playing, it
  asks the device for its position every 2 seconds and compares that with
  when the same audio left shairport-sync's pipe. The log shows the first
  measurement of each stream (`Cast position … s, … s after that audio left
  shairport-sync`) and then the median of every 30 measurements and at the
  end of a session (`Cast delay 0.62 s (median of 30, …)`). The first 10
  seconds of a stream are skipped while the device fills its buffer.
  Measurement only: nothing is changed by it yet. A zone's latency offset
  in the panel (a negative value plays earlier) can be set from it.

## [0.224] - 2026-12-18 (beta)

### Fixed

- Cast Bridge zones staying silent while the sender showed them playing.
  pychromecast could believe the Cast device's receiver app was still
  running when the device had closed it (after a bridge restart, or after
  another sender), so `play_media` went to a dead session, the device never
  fetched the stream and stayed IDLE, and every 30-second retry did the
  same. The bridge now checks that the device fetches the stream within 8
  seconds of `play_media`; if not, it relaunches the receiver app and loads
  the stream again. The log says when it does.

## [0.223] - 2026-12-18 (beta)

### Changed

- Cast Bridge zones set the Cast device's own volume instead of scaling the
  audio. AirPlay volume changes from an iPhone used to be heard only after
  the Cast device's playback buffer, a noticeable lag; now they take
  effect at once, as Music Assistant's Chromecast volume does. The audio
  stays at full scale (`ignore_volume_control`), so no resolution is lost
  to software volume. shairport-sync's `run_this_when_volume_is_set` hands
  each volume to the bridge, which maps the AirPlay slider (-30 to 0 dB,
  mute) to the Cast volume (0 to 1). A volume set on the Cast device itself
  is overridden by the next AirPlay volume change.

## [0.222] - 2026-12-18 (beta)

### Changed

- Cast Bridge streams 24-bit WAV to Cast devices instead of 16-bit. ffmpeg's
  WAV default is 16-bit, so shairport-sync's 32-bit output, which already
  carries the AirPlay volume as software attenuation, was cut to 16 bits
  without dither; at lower volumes that lost a few bits of resolution.
  Tested here only for the stream format; confirm on each Cast device
  model before promoting.

## [0.221] - 2026-12-17 (beta)

### Fixed

- Zones on one sound card dropping the first second or so of a track when
  they start together (for example the channel pairs of a multichannel
  player). With PulseAudio's timer-based scheduling the card's latency
  changed by about 350 ms while the streams joined, and each zone's
  shairport-sync resynced in turn, cutting the start. A card that plays two
  or more of the add-on's (switched-on) remap sinks is now loaded with
  `tsched=0` at start, unless its `card_options` set `tsched`. The log says
  when this is automatic. Cards with one zone, and cards the add-on doesn't
  play to, are left as they are.

### Added

- Sound cards panel: a timer scheduling select (Auto / Timer off / Timer on)
  next to sample rate and format, kept in `card_options` like them. Auto is
  off on a card with two or more zones and PulseAudio's default otherwise.
  The label shows whether the card runs with it on or off now.

## [0.219] - 2026-12-14 (beta)

### Fixed

- AirPlay 1 bridge out of step after a pause/resume: the bridge now closes
  the AirPlay 1 connection when playback stops (`--linger` defaults to 0,
  was 300 s), so a resume opens a new connection like a first start. A
  TuneAero (BA 790 TA) played every restart on a kept-open connection late,
  whatever the cliairplay version; on a new connection it stays in step
  through pause, skip and seek. A resume joins about 3 s after the other
  rooms. The temporary manager override from 0.218 is gone.

### Changed

- AirPlay 1 lead default 600 ms (was 500) for bridges without their own
  value. On the BA 790 TA (wired) 200 and 400 ms dropped out and 600 ms was
  clean. Each device may still need its own lead and offset: an Echo Dot
  over AirPlay 1 had dropouts at 600 ms.

## [0.218] - 2026-12-14 (beta)

### Changed

- cliairplay back on the newest airplay-cli release. On 0.217 (v0.5.28,
  before airplay-cli #162) Office still drifted after a pause/resume, so #162
  is not the cause; `CLIAIRPLAY_TAG` stays as a build arg (empty = newest).
- TEMPORARY TEST: the AirPlay 1 bridge closes its connection when a session
  ends (`--linger 0`) instead of keeping it open for 300 s. Every resume
  then opens a new connection, like a first start, which always plays in
  step. If resumes stay in sync, the fix is to reconnect on resume. A resume
  now joins about 3 s after the other rooms (the new-connection warm-up).

## [0.217] - 2026-12-14 (beta)

### Changed

- TEMPORARY TEST BUILD: cliairplay pinned to v0.5.28, the release just before
  airplay-cli #162 ("Fix AirPlay 1 speakers skipping the first seconds after
  a seek or next track"). v0.5.28 -> v0.5.29 contains only #162. On beta 0.216
  (v0.5.29) an AirPlay 1 bridge (TuneAero) drifted out of step with an AirPlay
  2 zone after a pause/resume on a kept-open connection, while stable (v0.5.16)
  stayed in sync. If this build holds sync, #162 is the cause; the next beta
  returns to the newest release. The RAOP lead patch still applies.

## [0.216] - 2026-12-13 (beta)

### Fixed

- AirPlay 1 bridge out of step after a pause, seek or skip: the RAOP lead
  patch is back, applied on top of the newest airplay-cli release. Without it
  cliairplay used its fixed 2000 ms lead ("player latency is 2250 ms"), more
  than the bridge ever has (about 1 s on a start, about 0.6 s after a flush),
  so the device started late by a different amount each time and no single
  offset fitted. With the panel's AirPlay 1 lead (200 ms) the device waits
  450 ms and every start is on time.

## [0.215] - 2026-12-13 (beta)

### Changed

- cliairplay is built from the newest airplay-cli release tag (pre-releases
  skipped), so the AirPlay 1 bridge follows Music Assistant's releases without
  Dockerfile edits. Its version string is that tag (v0.5.29 today), instead of
  a fixed label.

### Removed

- The cliairplay RAOP lead patch and the bridge's `CLIAIRPLAY_RAOP_LEAD_MS`
  variable: stock cliairplay doesn't read it. The panel's AirPlay 1 lead stays,
  as the bridge's start margin. Tested by ear with lead 200 and offset 0.

## [0.214] - 2026-12-13 (beta)

### Changed

- cliairplay (the AirPlay 1 bridge's sender) updated from v0.5.16 to v0.5.29.
  Fixes for AirPlay 1 speakers include: the first seconds no longer skipped
  after a seek or next track (#162), speakers that stopped responding to
  commands during playback (#137), crashes on a long track description (#152)
  or a refused connection (#130), and the bundled libraop updated (#136).
  The RAOP lead patch is kept: v0.5.29 still fixes that lead at 2000 ms.

## [0.213] - 2026-12-09 (beta)

### Fixed

- The AirPlay 1 bridge's start message said a negative offset sent the device
  "-250 ms early"; it now says "250 ms late" (a negative offset starts the
  device later, a positive one earlier).

## [0.212] - 2026-12-09 (beta)

Beta synced from stable 3.03 (everything in 3.01–3.03 below), plus:

### Changed

- shairport-sync updated to 5.8.1: development commit bedd89d4, the fix
  5.8.1 was released for ("Fix over-zealous setup stage checking"); the
  5.8.1 tag itself still points at the 5.8 commit without it. Since 5.7-dev-125:
  remote control works for senders whose DACP ID starts with 0, security
  hardening (tinyhttp and pairing memory limits, SETUP order checks), the
  AirPlay 2 control receiver stops when a connection ends without a player.
- The AirPlay 1 bridge reads shairport-sync 5.8's new `blockaudio` backend
  (the merged form of mikebrady/shairport-sync#2334) instead of the pipe
  backend of a separate, forked build of that PR. Same timing (each block's
  play time on CLOCK_MONOTONIC_RAW), new record format: `SSBA` headers with
  a CRC-32, so resynchronising after a bad header no longer relies on the
  magic alone, and a record cut short is treated as a flush and a stop.

### Removed

- The second shairport-sync build (`shairport-sync-ap1bridge`, mariusdkm's
  `ap2/s2-pipe-timing-headers` branch): the bridge runs the same
  shairport-sync as every zone.

## [3.03] - 2026-12-08

### Changed

- README brought up to date for 3.x: new **Web panel** and **Options**
  sections, sections on the AirPlay 1 bridge and line in, and corrections
  where it still described 2.x behaviour (zones now start and stop at runtime
  without an add-on restart, Bluetooth speakers get a zone of their own
  without a remap sink, Cast devices are found live, log locations).
- Add-on description updated.

## [3.02] - 2026-12-08

### Changed

- Cast zones start playing sooner: when audio arrives on a Cast zone, at the
  start of a session or after a gap in the sender's stream, the bridge starts
  the Cast device right away instead of at its next 10-second check, so each
  start and recovery is up to 10 s shorter.

## [3.01] - 2026-12-08

### Fixed

- Cast zones went silent after some hours. shairport-sync keeps a Cast zone's
  audio pipe open after a session ends, so the bridge took the open pipe for a
  session still playing: it asked the Cast device to play every 30 s, each try
  started an ffmpeg that waited 20 s for audio, and each left two file
  descriptors open. After about 500 tries (some 4 hours) the bridge could not
  start ffmpeg any more (`OSError: [Errno 24]` in `<zone>-bridge.log`), and no
  later session on that zone played. The bridge now counts a session as playing
  only while audio arrives (within the last 5 s), and closes ffmpeg's pipes
  when a connection ends.

## [3.0] - 2026-12-07

This release brings the beta channel's work since 2.0 (beta 0.114 to 0.209) to
the stable add-on, which is no longer marked experimental.

Highlights:
- **Web panel** (sidebar: AirPlay 2 Zones) for creating, renaming and switching
  remap sinks, combine sinks and zones, per-zone settings, Bluetooth adapter
  reset, restarting a zone and downloading logs.
- **MQTT and Home Assistant** (with the Mosquitto add-on): each zone is a device
  with sensors, a cover art image and buttons, takes remote commands, and
  publishes the raw metadata Music Assistant reads.
- **`ha_package` option**: a "<zone> Speaker" media player per zone that
  controls Music Assistant or the sender (an iPhone, say), whichever is playing.
- **AirPlay 2 to AirPlay 1 bridge** for AirPlay 1-only devices, kept in sync
  with the AirPlay 2 zones; **line in** to AirPlay; **combine sinks** and
  custom channel pairs.

shairport-sync for the zones is built from a fixed commit of its development
branch (`5.7-dev-125-g6eb119a6`), the one the beta was tested with, instead of
whatever the branch holds at build time.

Kept from 2.01: Cast zones have a `<zone>-ap2.custom` file too, and a
`name = "...";` there renames the zone (e.g. `Living_Room` to `Living Room`).

**Moving from the beta add-on:** stop the beta add-on, copy the contents of its
`addon_configs/<repo>_airplay_2_multiroom_audio_beta/` folder into
`addon_configs/<repo>_airplay_2_multiroom_audio/`, then start this one, so your
zones, sinks and panel settings carry over and keep their identity in Music
Assistant. Don't run both: they advertise the same zones.

The beta's own entries for those releases follow.

### Added (0.209)

- `ha_package` option (off by default): writes a Home Assistant package per
  zone to `packages/airplay2_zones/`, with a Shairport Sync Media Player
  entity (`media_player.<zone>_airplay`) and a universal "<zone> Speaker"
  player (`media_player.<zone>_speaker`) that controls Music Assistant's
  player while Music Assistant plays and the sender, such as an iPhone,
  otherwise. Maps Home Assistant's config folder for that.

### Changed (0.208)

- Each zone also publishes shairport-sync's raw metadata items under
  `airplay2/<zone>/core/<code>` and `airplay2/<zone>/ssnc/<code>`. Music
  Assistant's AirPlay provider reads these to show and control what another
  device, such as an iPhone, plays on a zone.
- Zone messages are no longer retained, so a late subscriber such as a
  restarted Music Assistant does not see a session that has already ended.
  After Home Assistant or the broker restarts, the zone sensors and Cover
  stay empty until the zone next plays. Discovery is still retained.

### Fixed (0.207)

- Music Assistant no longer loses the zones after the add-on restarts or
  updates. The host-side `ap2shim` interface was deleted and recreated on
  every start, which left MA's mDNS socket on it dead ("No such device") and
  MA stopped discovering the zones until MA itself was restarted. The shim
  is now kept and reused when it is still on the right parent with the
  right address.

### Added (0.206)

- MQTT: each zone's Home Assistant device also gets a Cover image entity
  showing the artwork of what plays, from `airplay2/<zone>/cover`. New
  buttons and cover get predictable entity ids, e.g.
  `image.airplay2_dining_room_cover`, `button.airplay2_dining_room_volumeup`.

### Added (0.205)

- MQTT: each zone's Home Assistant device also gets buttons for volume up,
  volume down, play/pause, next and previous. They publish to
  `airplay2/<zone>/remote`, so they act on the sender playing to the zone
  (e.g. the iPhone), and do nothing when nothing is playing.

### Added (0.204)

- MQTT for Home Assistant: with the Mosquitto broker add-on installed, each
  zone (sink, Bluetooth and Cast) publishes its now-playing info, cover and
  volume under `airplay2/<zone>/` (retained), shows up in Home Assistant as a
  device with sensors through MQTT discovery, and takes remote commands on
  `airplay2/<zone>/remote`. The broker is found through the Supervisor; a new
  `mqtt` option (on by default) turns it off. No broker: no change.

### Fixed (0.203)

- Build: cliairplay is built from release v0.5.16 again. The
  `shairport-start-wait` branch it was built from was merged upstream
  (airplay-cli #117, in v0.5.14+) and deleted, so the 0.202 build failed.

### Fixed (0.202)

- With the zones in their own network namespace (ap2_ip), avahi there now
  announces IPv4 addresses only. The zones also picked up a global IPv6
  address from the router; Music Assistant on this host chose it and could
  not connect ("native AirPlay 2 connect failed"), since this host reaches
  the zones only over IPv4 through ap2shim.

### Changed (0.201)

- Panel wording: the first tab and its table are "AirPlay 2 receivers and
  PulseAudio sinks"; "Restart zone" is now "Restart player"; the Sound cards
  hint says free stereo pairs can become new zones. (0.200 skipped, as it
  would read like 0.2.)

### Changed (0.199)

- Panel: tabs at the top (Zones, Sound cards, Combine sinks, Line in,
  Bluetooth) instead of one long page; it opens on Zones. The tab shown is
  kept in the address (#cards, ...), so the reload after Apply comes back
  to it, and a tab can be bookmarked.

### Added (0.198)

- Panel: "Download logs" (top right) saves one zip with every log of the
  add-on (zones, zone manager, Cast and AirPlay 1 bridges, line in, panel,
  startup), the panel's settings, the zones' overrides and a PulseAudio
  snapshot (cards, sinks, streams, sources, modules) in diagnostics.txt.

### Added (0.197)

- Zones that get stuck are restarted automatically. A zone in a session
  (playing, not paused) that stops logging its statistics for 30 s is
  receiving audio but not playing it; the zone manager restarts that zone's
  shairport-sync (at most once every 2 minutes) and notes it in the zone's
  log and its own. Seen after a skip or seek on Kitchen and Dining Room.
  Needs the default log level (vv) or higher: below that, pauses aren't
  logged and the check stays off.

### Added (0.196)

- Panel: "Restart zone" under a zone's More restarts just that zone's
  shairport-sync (within 5 s); the other zones keep playing. For a zone that
  is stuck, where before only an add-on restart helped.
- Zone logs are cut back to their last 2 MB once they pass 20 MB, with a
  note at the top (a stalled zone once logged 49 MB of one repeated line).

### Changed (0.196)

- Panel: the Sound cards hint now says what a profile, rate or format change
  does: the card reloads and its zones pause for a moment.

### Fixed (0.195)

- Panel: sound cards stay in the same order (by their PCI address, Bluetooth
  last) instead of the changed card jumping to the end after a sample rate,
  format or profile change.

### Fixed (0.194)

- Changing a sound card's sample rate, format or profile in the panel no
  longer leaves that card's zones playing through another card. While the
  card reloads, PulseAudio moves the zones' streams to the default sink and
  doesn't move them back when the card returns (e.g. Kitchen playing through
  Basement Room's speakers). The panel now moves them back and says so.

### Added (0.193)

- Line in, step 2: a Line in section in the web panel. Switch it on, choose
  the AirPlay receiver to send to (found on the network, e.g. one of Music
  Assistant's AirPlay Receiver plugin receivers), and set the signal
  threshold, how long to wait after it goes quiet, and an optional gain.
  The state and the input's level update live. linein_airplay.py now runs
  as a service with the add-on (log: /config/line-in/linein.log) and does
  nothing until switched on; it can still be run by hand for testing.
- Includes 0.192 (--gain).

### Added (0.192)

- Line in to AirPlay: --gain DB boosts a quiet input before it is sent,
  with a limiter so loud passages are turned down instead of clipping. The
  level log also shows the level sent.

### Added (0.190)

- Line in to AirPlay, step 1 (run by hand): linein_airplay.py captures
  PulseAudio's default input and sends it over AirPlay 1 (cliairplay) to a
  named AirPlay receiver, meant for one of Music Assistant's AirPlay
  Receiver plugin receivers. It connects when the input has a signal and
  disconnects after 10 s without one. Not in the web panel yet.

### Changed (0.189)

- The settings the web panel manages are no longer add-on options, so they
  no longer appear in the Configuration tab: remap sinks, combine sinks,
  card profiles, card options and which zones are on. They are kept in
  /config/panel-settings.json (/addon_configs/<slug>/panel-settings.json on
  the host, included in backups). The first start of 0.189 moves them there
  from the options; nothing changes in the panel. The Configuration tab
  keeps the log level, the Bluetooth reset and the ap2_* network settings.
- Includes 0.188 (AirPlay 1 bridge fixes).

### Fixed (0.188)

- AirPlay 1 bridge: no longer crashes with "BrokenPipeError" when the device
  drops the connection before playback starts (for example because another
  sender took it over); it starts again with the next block instead of
  restarting the whole bridge.
- AirPlay 1 bridge: when the device ends the session, the log explains the
  usual cause: Music Assistant also playing to the same device directly.

### Fixed (0.179)

- AirPlay 2 zones: the shairport-sync patch for Music Assistant also handles
  the cliairplay change in music-assistant/airplay-cli#110, which tags
  buffered audio with its format in the SSRC instead of 0. ALAC 44.1k/16
  (0x12000000) and 44.1k/24 (0x13000000) are decoded (shairport-sync 5.6.3
  only knows Apple's ALAC 48k/24), and cliairplay's 16-bit sequence numbers
  are still recognised, so flushes complete. Today's cliairplay (SSRC 0)
  works as before.

### Changed (0.178)

- AirPlay 1 bridge: cliairplay updated from 0.5.9 to 0.5.10, which includes
  re-anchoring a playing RAOP stream on a corrective START
  (music-assistant/airplay-cli#98). The RAOP lead patch applies unchanged.

### Changed (0.177)

- Panel: the sound card sample rate choice now has every 44.1 and 48 kHz
  multiple up to 384 kHz (44.1, 48, 88.2, 96, 176.4, 192, 352.8 and 384 kHz).

### Changed (0.176)

- AirPlay 2 zones: shairport-sync updated from 5.6.2 to 5.6.3. The SSRC 0
  patch (for Music Assistant, mikebrady/shairport-sync#2319) still applies
  unchanged. The AirPlay 1 bridge's own shairport-sync build is unchanged.

### Added (0.175)

- Panel: AirPlay 1 bridges have a "Remove bridge" button under More. It
  switches the bridge off and takes it off the list, even while the device
  is still on the network; "List again" under the table brings it back.
- Panel: combine sinks this add-on didn't load (unmanaged) can now be
  removed too ("Remove combine sink" unloads it). Combine sinks the add-on
  manages already had this button under More.

### Fixed (0.174)

- AirPlay 1 bridge: a device that also advertises an address on another
  network (its own hotspot, e.g. 192.168.168.1) is now reached at its
  address on your LAN. Before, the bridge could pick the other address and
  fail with "RAOP connect failed", and the manager could restart the bridge
  whenever mDNS listed the addresses in a different order.

### Changed (0.173)
- **The AirPlay 1 bridge lowers its lead to what the sender allows.** Music Assistant and
  iPhones send AirPlay 2 audio only about 1.75 s ahead, and a bigger buffer can't add to
  that, so an AirPlay 1 lead (+ offset) that needs more could never start (the bridge
  waited, and the device dropped the connection). After 5 s of that the bridge now lowers
  the AirPlay 1 lead to what fits (with a 100 ms margin), reconnects and plays, and logs
  the value to set in the panel. If even that can't fit (a large offset), the log says
  how much lead + offset may be.
### Changed (0.172)
- **A clear message when another add-on holds the zones' MAC.** If `ap2mv` can't be
  brought up because another interface on the network card is already up with the same
  MAC ("Address in use"), `generate_airplay2_services.log` now says so and suggests the
  usual cause: a second copy of this add-on (e.g. the non-beta one, started at boot)
  running with the same `ap2_mac` / `ap2_ip`. The other add-on's interface lives in its
  own network namespace, so it doesn't show in the host's interface list.

### Fixed (0.171)
- **The zones' own network setup retries as a whole.** After a restart the setup failed
  twice in a row with "Address in use", although the same commands worked by hand a
  minute later. The whole `ap2` setup (namespace, `ap2mv`, address, routes, shim) is now
  tried up to 6 times, 5 s apart, with a clean-up in between, before falling back to the
  host network. Every step logs what failed, in `generate_airplay2_services.log`.

### Fixed (0.170)
- **The zones' own network (`ap2_ip`) no longer falls back to the host IP after a quick
  restart.** The previous run's `ap2mv` interface can outlive its namespace for a few
  seconds while the kernel tears it down, and creating the new one with the same
  `ap2_mac` then fails with "Address in use". The add-on fell back to host network mode,
  where Music Assistant can only reach the zones with AirPlay 1. Setup now retries for up
  to 30 s, and the log names the step that failed (`generate_airplay2_services.log`).

### Fixed (0.169)
- **Audio pipes moved off the disk.** The Cast zones' audio FIFOs (were in
  `/media/music/castbridge`) and the AirPlay 1 bridge's FIFOs (audio, metadata,
  cliairplay commands; were in the container's `/tmp`) now live on `/dev/shm`, which is
  memory. Every read or write on a FIFO updates its inode times, and on a disk that can
  wait seconds for a journal commit while the disk is busy (recorder, backups,
  BirdNET-Go), stalling the audio. Music Assistant made the same change (server PR
  #7514). Sound-card and Bluetooth zones were not affected (they use PulseAudio's socket).
  Old FIFOs in `/media/music/castbridge` are removed at start, and the bridge now cleans
  up its temporary files when it stops.

### Fixed (0.168)
- **AirPlay 1 devices that stay silent.** The AirPlay 1 bridge now encrypts the audio when
  the device offers encryption (`et` includes 1), as Music Assistant does by default.
  Some AirPlay 1 receivers accept an unencrypted session and then play nothing (seen with
  a StellarLabs receiver). The bridge log's "audio arriving" line now says
  `(encrypted)` or `(unencrypted)`; `ap1_bridge.py --no-encrypt` turns it off.

### Changed (0.167)
- **Sample rate and format moved to the sound card.** They are card settings, so they now
  sit in each card's box under *Sound cards*, below its Profile: **Sample rate and format
  (now 192 kHz · 24 bit)**, with Auto/44.1/48/96/192 kHz, Auto/16/24/32 bit and **Set**.
  A zone's More panel no longer has them. What Set does is unchanged (0.165, 0.166).

### Added (0.166)
- **Card format next to Card rate.** A sound-card zone's **More** now also has **Card
  format** (Auto, 16, 24 or 32 bit), with the format the card runs at now. **Set** applies
  rate and format together: the card is reloaded with both (other card options and the
  profile kept), its zones' sinks come back, and both are kept in `card_options`
  (`format=s16le|s24le|s32le`). Auto removes the setting. Leave it on Auto unless a device
  needs a particular format: zone volume is done in software, so more bits keep quiet
  listening clean.

### Added (0.165)
- **Card rate in the web panel.** A sound-card zone's **More** now has **Card rate**
  (Auto, 44.1, 48, 96 or 192 kHz) with the rate the card runs at now. **Set** reloads
  that card at the new rate right away (keeping its profile and any other card options,
  e.g. the X-Fi's `mmap=no tsched=no`), loads its zones' sinks again, and keeps the rate
  in `card_options` so it is applied at every start. Every zone on that card restarts.
  Auto removes the rate. Matching the card to the music (44.1 kHz for most sources)
  avoids resampling, and a lower rate can cure dropouts on S/PDIF links.

### Added (0.163)
- **Dropout finder in the AirPlay 1 bridge log.** The bridge now logs any short
  near-silent stretch (10 ms to 3 s) in the audio it passes on, with the clock time it
  is heard in the group: `near-silence in the stream: 120 ms, heard at 09:41:07.512`.
  A line matching a dropout heard in every room means the gap was already in the
  audio the sender sent (the receivers play it faithfully); no line means the
  dropout happened after the bridge. Quiet passages and track gaps also show up, so
  match the times against what you heard.

### Added (0.162)
- **Track info on AirPlay 1 devices.** The AirPlay 1 bridge now passes on what's
  playing: title, artist, album, track length, cover art and progress, taken from
  the bridged player's shairport-sync metadata and sent to the device with each new
  track (and whenever the AirPlay 1 stream starts again). Devices show what they
  support (TuneAero on its screen, an ESPHome Echo Dot in Home Assistant). The
  bridge log has a `metadata: title / artist / album` line for each track.

### Added (0.161)
- **AirPlay 1 devices in the web panel (AirPlay 2 -> AirPlay 1 bridge).** A new service,
  `ap1_bridge_manager.py`, keeps listening for AirPlay 1-only devices on the network
  (devices that also have AirPlay 2, and this add-on's own receivers, are left out) and
  lists them in *AirPlay 2 receivers and Sinks* as **AirPlay 1** rows, named after the
  device. Tick **AirPlay** and Apply: the device gets an AirPlay 2 receiver of its own
  name that plays in step with your other rooms (`ap1_bridge.py`, now run by the
  service; no `docker exec` needed). Per device:
  - **Player name**: the bridged player's name (default: the device's own name);
  - **Offset (ms)**: how late the device plays by itself; it is started that much
    earlier (TuneAero on Windows: about 330, for Apple senders);
  - under **More**: **Buffer (s)** (default 1.0, raised automatically when lead + offset
    need more) and **AirPlay 1 lead (ms)** (default 500).
  Changes restart that device's bridge; a bridge that stops is restarted. Status shows
  Playing / Idle / Ready / Connecting / Waiting, and the log is
  `/config/shairport-sync/logs/<player name>-ap1.log` (the manager's own log is
  `/config/ap1-bridge/ap1_bridge_manager.log`). Settings live in
  `/config/ap1-bridge/settings.json`. Off by default, like Cast.

### Fixed (0.159)
- AirPlay 1 bridge: with `--offset`, a start needs blocks that much further ahead, but
  `--buffer 1.0` delivers them only ~0.99 s ahead, so with `--raop-lead 500 --offset 330`
  it never started (silently). The buffer is now raised to at least
  (minimum lead + offset) + 0.3 s when needed, and the bridge says so if blocks keep
  arriving with too little lead to start.

### Added (0.158)
- `ap1_bridge.py --offset MS`: for an AirPlay 1 device that plays late by itself (its own
  output delay; TuneAero on Windows: about 1/3 s), the stream is started that much
  earlier so it lands in step. Negative for a device that plays early. The bridge's sync
  accounting stays on the receiver's play times.

### Fixed (0.157)
- AirPlay 1 bridge: with `--raop-lead`, a stream is never started with less lead than
  the latency cliairplay gives the device (lead + 250 ms, +50 ms margin). TuneAero plays
  nothing sooner than that after it arrives, so an iPhone session (little lead at first)
  started it ~450 ms late, and it stayed late on the reused connection. The bridge now
  skips the first fraction of a second instead.

### Added (0.156)
- cliairplay is built with a small patch: `CLIAIRPLAY_RAOP_LEAD_MS` sets its AirPlay 1
  (RAOP) lead, fixed at 2000 ms upstream (the device is told that + 250 ms as its
  latency). `ap1_bridge.py --raop-lead MS` uses it, to find how short a lead (and so
  how small a `--buffer`, and how quick a volume change) each AirPlay 1 device takes.
  The status lines show the latency cliairplay tells the device.

### Added (0.155)
- `ap1_bridge.py --buffer SECONDS` (default 1.0): how far ahead of its play time the
  bridge's AirPlay 2 receiver passes audio on (its pipe output buffer, with the decoded
  buffer 0.5 s above it), which is the most lead the AirPlay 1 device's stream can get.
  Devices that report a long latency (TuneAero: 2250 ms) may need about 2.5. Volume
  changes reach the device that much later.

### Added (0.154)
- `ap1_bridge.py`: the 10 s status line shows the audio level the bridge passes on
  (dBFS, or "silence"), to tell a silent device from a muted sender; and when the device
  drops an idle connection (TuneAero does), the old connection is tidied up before
  reconnecting (no `BrokenPipeError` traceback).
- `ap1_bridge.py --send-from-host`: sends the AirPlay 1 stream from the host's address
  while the AirPlay 2 receiver stays with the zones (to compare the two addresses).

### Fixed
- `ap1_test.py` / `ap1_bridge.py`: the mDNS lookup waited only 3 s, too short for slower
  responders (TuneAero on Windows), so the device wasn't found and the port fell back to
  5000. It now waits up to 8 s (returning as soon as the device answers), and
  `ap1_test.py` stops with a message when a name isn't found.
- The mDNS lookup no longer asks devices for their details inside zeroconf's callback,
  which blocked its event loop and could kill the lookup (`EventLoopBlocked`) when one
  device was slow to answer.

### Changed
- `ap1_bridge.py` and `ap1_test.py` take the device's AirPlay name instead of an IP
  (`ap1_bridge.py "BA 790 TA"`); it is looked up over mDNS (any case, part of the name
  is enough) and gives the address, port and settings.

### Fixed
- Version 0.151 (0.150 would read as 0.15).
- AirPlay 1 bridge (`ap1_bridge.py`): the network namespace check looked for a file
  `docker exec` doesn't see, so the bridge's AirPlay 2 receiver ran on the host side
  instead of with the other zones on the add-on's own IP, next to nqptp. It now asks
  `ip netns` and logs `network: netns ap2 …`.
- AirPlay 1 bridge: the device's clock (NTP over AirPlay 1) takes a while to settle
  after each new connection, so sync started a little off and improved. The connection
  is now kept open (idle) for `--linger` seconds (default 300) after a session, so the
  next session starts warm, and on a new connection the device joins after a
  `--warmup` (default 3000 ms; it skips that much audio). `--verbose` also shows
  cliairplay's resend / missing-packet lines.

### Fixed
- AirPlay 1 bridge: when the AirPlay 2 receiver drops audio that arrived too late, its
  play times jump ahead. The bridge used to catch up a frame per block and then restart
  the device's stream; it now fills the gap with the same amount of silence (or skips
  audio for a jump back) at once, as the AirPlay 2 rooms do, and stays in step. The
  10 s log line counts the gaps. Restarts only above a 2 s error.

### Added
- AirPlay 2 -> AirPlay 1 bridge, step 2a (run by hand, one device):
  `docker exec -it app_2c14ac29_airplay_2_multiroom_audio_beta python3 /usr/sbin/ap1_bridge.py <device ip> [--name "..."]`
  starts an AirPlay 2 receiver whose audio is passed on to the AirPlay 1 device with
  cliairplay, started and kept at the play times the receiver gets from the AirPlay 2
  group, so the device plays in step with your other rooms. It uses a second
  shairport-sync build, `shairport-sync-ap1bridge`, from the unmerged
  mikebrady/shairport-sync#2334 (timing headers on the pipe output), pinned to a
  commit; every other zone keeps the 5.6.2 build. Drift is corrected a frame at a
  time; a flush from the sender, or a large error, restarts the stream at the next
  block. Logs the sync error every 10 s.
- `ap1_test.py` exits quietly on Ctrl-C.

### Added
- Groundwork for an AirPlay 2 -> AirPlay 1 bridge: the image now includes **cliairplay**
  (Music Assistant's AirPlay 1/2 sender, v0.5.9, built fully static) and a test tool,
  `ap1_test.py`, that streams a wall-clock click track to an AirPlay 1 device and
  exercises start-at-an-instant, flush/re-anchor, volume and stop. Run by hand:
  `docker exec -it app_2c14ac29_airplay_2_multiroom_audio_beta python3 /usr/sbin/ap1_test.py <device ip>`.
  Nothing runs it automatically.

### Changed
- Web panel: in a row's **More**, Delete sink / Remove combine sink / Adopt now come first
  (left), with Max volume (dB) as a fixed-width box after them, so the button is visible
  without scrolling right.

### Fixed
- Switching a card profile in the web panel could fail with `Request failed:
  SyntaxError: JSON.parse…` (a 502 from Home Assistant) and switch the card back: the
  new card output appearing made the zone manager's hotplug check (0.144) run the sink
  setup from the options before the panel had saved the new profile. The check now
  waits while the panel is changing cards and runs once it's done.

### Added
- **Card volume at start:** every sound card output a zone plays through (the master of
  a remap sink, or a card output in a combine sink) is set to its 0 dB point and
  unmuted when the add-on starts, after a PulseAudio restart, and when the card
  (re)appears, e.g. a USB adapter plugged in. The 0 dB point is PulseAudio's Base
  Volume (100% on most cards; lower on cards whose hardware mixer would otherwise be
  boosted). Zones keep their own volume control (AirPlay volume, Max volume). Each card
  is set once per appearance, so a volume you change by hand stays until the card or
  PulseAudio comes back. Bluetooth speakers are not touched. Logged as `card volume: …`.

### Changed
- Cast Bridge: discovery now **listens continuously** (one zeroconf instance for Cast
  devices and AirPlay receivers) instead of re-running a discovery pass on a timer
  (`CAST_REDISCOVER_SECONDS` is gone). A new Cast device is bridged about 5 seconds
  after it announces itself (the wait lets a device with native AirPlay 2 be recognised
  and left alone); a device that changes address gets its bridge restarted right away.
  No repeated mDNS query bursts. The bridges' own AirPlay names no longer count as
  "native AirPlay 2" for that check.

### Fixed
- Cast Bridge: Cast devices are now looked for again every 2 minutes in the background,
  not only when the add-on starts. A new device shows up in the web panel (and starts if
  its AirPlay box is ticked, or always on installs from before opt-in zones); a device
  that moved to a new IP address gets its bridge restarted with the new address. A
  device that drops off the network keeps its zone.

### Changed
- Version 0.141 (0.140 would read as 0.14, older than 0.139).
- Web panel: the first table is titled **AirPlay 2 receivers and Sinks**; the Create
  combine sink member group "Zones (remap sinks)" is now "Remap sinks"; the separate
  Create sink section is removed (possible remap sinks are rows in the first table).

- Web panel Zones table: **Player name** now shows the name the player has in AirPlay and
  Music Assistant (e.g. *Dining Room*), and editing it sets that name. For a sink this
  add-on owns, the sink is renamed to match with spaces and other characters as `_`
  (*Dining Room* -> `Dining_Room`); the exact spelling is kept as the zone's AirPlay name
  only when it isn't just the sink name with spaces. Bluetooth and unmanaged rows set the
  AirPlay name only. The separate AirPlay name field in **More** and the "AirPlay name:"
  note under the name are gone. A renamed zone keeps its AirPlay on/off.

- **Zones are opt-in.** A zone's AirPlay receiver runs only if it is in the new
  `enabled_zones` option (the web panel's AirPlay checkbox). On a fresh install
  nothing runs, Bluetooth speakers and Cast devices included, until you tick it. Cast
  devices found at start are listed in the Zones table, and their AirPlay checkbox starts
  or stops the bridge without restarting the add-on. Installs from before
  this version are migrated on their first start: every zone that ran is put in
  `enabled_zones` and `disabled_zones` is emptied (it's no longer used).
- Web panel Zones table: every **possible** remap sink is listed too, one row per free
  channel pair of each sound card (status *Not created*), so a fresh install shows all
  of them. Ticking **Sink** creates the sink (under the player name in the row, the
  system name unless you change it); ticking **AirPlay** creates it and starts its zone.
  Rows are grouped by card. Columns are now Player name, Channels, AirPlay, Sink,
  Offset, Status, System name, Card, Port.
- Sinks this add-on loads carry the PulseAudio property `airplay2_multiroom.managed=1`
  (this reloads every managed sink once, on the first start of this version). A fresh
  install unloads sinks with that property that a previous install left in
  PulseAudio, so uninstalling with *Delete data* and reinstalling starts clean.
- Web panel: the Zones and Remap sinks tables are merged into one **Zones** table with a
  row per remap sink, combine sink, Bluetooth zone and Cast zone. Columns: Player name
  (editable for managed sinks; renames the sink), Channels, AirPlay and Sink checkboxes,
  Offset (ms), Card, Port, Status, and the system name (with copy) on the far right.
  Ticking AirPlay ticks Sink; unticking Sink unticks AirPlay. Edit any number of rows and
  commit them with one **Apply** (or Discard). A row's **More** opens the AirPlay name
  override and Max volume (also saved with Apply) plus Delete / Remove / Adopt.
- Renaming a sink now keeps its zone's settings: its `-ap2.custom` file is copied to the
  new name, and `disabled_zones` and combine sink members follow the rename.

### Added
- Combine sink switch: a `combine_sinks` entry with `enabled: false` stays in the options
  but isn't loaded (if this add-on loaded it, it's unloaded, and its zone stops); it's
  marked `# SWITCHED OFF` in `custom.pa`. Web panel: Turn off / Turn on per managed
  combine sink in the Combine sinks table.
- Web panel: **Delete** button for managed remap sinks (click twice to confirm). The entry
  is removed from `remap_sinks`, its sink is unloaded and its zone stops, and its channel
  pair is free again; warns when combine sinks use it.
- Remap sink switch: a `remap_sinks` entry with `enabled: false` stays in the options
  but isn't loaded (if this add-on loaded it, it's unloaded, and its zone stops); it's
  marked `# SWITCHED OFF` in `custom.pa`, and its channel pair stays reserved. Web panel:
  Turn off / Turn on per managed sink in the Remap sinks table, warning when combine
  sinks use it.
- Zone switch: sound-card and Bluetooth zones can be switched off and on from the web
  panel (Turn off / Turn on in the Zones section). A switched-off zone's AirPlay receiver
  is stopped, so it disappears from AirPlay pickers and Music Assistant, while its sink,
  port, name and settings stay; turning it on brings the same player back. Stored in the
  new `disabled_zones` option; the zone manager acts within a few seconds of a change,
  and switched-off zones are listed as "Off".
- Web panel: **Bluetooth** section with a **Reset Bluetooth adapter** button that
  power-cycles the host's adapter(s) through BlueZ (`bt_reset.py`, via `dbus-send` on the
  host bus), for adapters that stay connected but stop passing audio after some hours.
  BlueZ clients such as Bluetooth Audio Manager reconnect the sinks afterwards.
- `bt_reset_on_start` option (default off): the same reset once at add-on start, before
  any zone starts.

### Changed
- `host_dbus: true`, so the add-on can reach BlueZ on the host bus (mounted read-only at
  `/run/dbus`). The add-on's own private D-Bus for avahi/shairport-sync moved to
  `/run/ap2-dbus` (`DBUS_SYSTEM_BUS_ADDRESS`) so the two don't collide.

### Fixed
- `card_options` option: extra `module-alsa-card` settings per sound card, e.g.
  `card: alsa_card.pci-0000_04_00.0`, `options: mmap=no tsched=no`. At every start (and
  after `ha audio restart`, via the zone manager) the card is reloaded with them, keeping
  its profile, before card profiles and sinks are applied; a card that already has them
  is left alone. `mmap=no tsched=no` works around the Creative X-Fi `snd_ctxfi` kernel
  regression where the card is RUNNING in PulseAudio but plays silence.

### Changed
- Zone logs are named after the zone's AirPlay name (`Workshop-ap2.log`, spaces as `_`)
  instead of its sink name, so the logs folder matches the Zones list. Renaming a zone
  starts a log under the new name and removes the old one (and the sink-named log from
  earlier versions), never touching a log another zone uses. Two zones with the same
  AirPlay name get `<name>__<sink>-ap2.log`. Config files stay keyed by sink name.

### Added
- Web panel: each sound card output with free channel pairs has a **Create default
  sinks** button that creates one remap sink per free pair (Front, Rear, Center/LFE, Side
  in the card's channel order; one Stereo sink on a 2-channel card), each under its
  system name, ready to be renamed. Pairs already in use are skipped.
- Web panel: **Combine sinks** section — a list of combine sinks with their members and
  whether their zone is running (Remove, or Adopt for one made elsewhere), and a form to
  create one: name, description, and checkboxes for any number of sinks, grouped as zones
  (remap sinks), sound card outputs and Bluetooth. It warns when a card's whole output and
  a zone on that same card are both picked (those speakers would play everything twice).
- Combine sinks come back by themselves when a missing member appears again, e.g. a
  Bluetooth speaker that was off: the zone manager (re)loads the combine sink, since
  PulseAudio drops a member that goes away and doesn't take it back.
  `remap_sinks.py --reload-combine NAME` forces that reload.
- Combine sinks: a `combine_sinks` option (name, comma-separated member `sinks`,
  optional description) loads PulseAudio `module-combine-sink` sinks after the remap
  sinks, and each gets its own AirPlay 2 zone — one AirPlay target that plays in several
  rooms, handy for senders that can't group zones. A combine sink is reloaded when one of
  its members is reloaded (PulseAudio drops a member that goes away), isn't loaded while a
  member is missing, and is unloaded when removed from the options (only ones this add-on
  loaded). After `ha audio restart` the zone manager reloads them too.
- Custom channel pairs: `remap_sinks` entries can use `channels: custom` with `left` and
  `right` set to any two channels of the card (e.g. `front-center` + `side-left`; the same
  channel twice makes a mono zone). System names use the channel abbreviations
  (`..._fc_sl`, `..._lfe_lfe`). The clash check, profile switches and `custom.pa` all
  handle them per channel.
- Web panel: **Create sink** has a **Custom…** choice with Left and Right lists of the
  card's free channels; each card shows its free channels; sinks with any two-channel
  map (such as an `lfe,lfe` sink) can now be adopted.

### Fixed
- Web panel: switching a card's profile no longer renames entries that use their system
  name (which comes from the old sink's description): they keep their name, now stored
  explicitly, so their zone and Music Assistant player stay the same.
- Card profiles: a `card_profiles` option (card + profile) set at every start before the
  remap sinks load; cards not listed keep the profile PulseAudio gives them.
- Web panel: each sound card's **Profile** can be changed. After a confirm step listing the
  card's zones, the profile is switched at once and saved in `card_profiles`, and the card's
  `remap_sinks` entries are moved to its new output sink where their channel pair still
  exists, so those zones come back under the same name and Music Assistant player. Entries
  whose pair the new profile lacks stay in the options and return when you switch back.
- `remap_sinks`: an entry whose master sink doesn't exist right now (e.g. its card is on
  another profile, or unplugged) is not loaded and is marked in `custom.pa`, instead of
  failing in PulseAudio.
- Web panel: the Sound cards section now lists PulseAudio's cards (including ones set to
  Off) with their active profile and the profiles they offer (unplugged ones marked), and
  each card's output sink(s) with used and free channel pairs. Read-only for now.
  `/api/state` includes it as `pa_cards`; `/api/debug/cards` returns the raw
  `pactl list cards` output.
- Web panel: sound-card and Bluetooth zones have an **Edit** form for AirPlay name, latency
  offset (ms) and max volume (dB). Saving writes them to a marked block in the zone's
  `<zone>-ap2.custom` file (an empty field leaves that setting out; your own lines outside
  the block are kept) and restarts only that zone, which the zone manager starts again at
  once with the new settings. The form shows the values in effect, including ones you set
  by hand in that file; on save, such a hand-set line is commented out (marked "moved to
  the web panel block") and its value moves into the block, since libconfig rejects a
  setting set twice. Cast Bridge zones are read-only.
- Web panel: **Zones** section listing every running AirPlay 2 receiver (sound-card,
  Bluetooth and Cast Bridge zones): name, type, what it plays to, RTSP port, overrides set
  in its `<zone>-ap2.custom` file (latency offset, max volume, custom name), whether it is
  playing, and uptime. Read from the running shairport-sync processes, so it shows what
  is actually running. `/api/state` includes it as `zones`.
- Web panel: **Create sink** — pick a sound card and one of its free channel pairs; the
  sink is added to `remap_sinks` under its system name (shown before you create it) and
  loaded at once, and its zone starts. Rename it afterwards like any other sink.
- Web panel: **Adopt** — an unmanaged remap sink (e.g. one made by the Multi-room Audio
  Controller) is added to `remap_sinks` under its current name, keeping its description,
  so its zone and Music Assistant player stay the same; it is reloaded once with this
  add-on's settings. Sinks whose channels can't be expressed in the options (such as
  `lfe,lfe`) show why they can't be adopted.
- Web panel: managed remap sinks can be renamed. Apply saves the `remap_sinks` option
  through the Supervisor (so the Configuration tab matches), then applies it at once with
  no add-on restart: the old sink is unloaded, the new one loaded, and the zone manager
  restarts the zone under its new name. The panel shows the result lines. Needs
  `hassio_api: true`, used only to save this add-on's own options.

### Fixed
- `remap_sinks`: a renamed sink was skipped as clashing with its own old copy. Sinks the
  add-on is about to unload no longer count as using their channels, and removals now run
  before loads. Runs of `remap_sinks.py` are serialized with a lock.
- Web panel in the Home Assistant sidebar ("AirPlay 2 Zones", via Ingress), read-only for
  now: sound cards with their used and free channel pairs, and every remap sink with its
  system name (with a copy button), card, channels, whether the add-on manages it, and
  whether its zone is running. `/api/state` returns the same data as JSON. Only Home
  Assistant's Ingress proxy and localhost may connect. Log: `web_panel.log`.
- `remap_sinks` entries may leave `name` empty. They then get a system name in the same
  style as the Multi-room Audio Controller: the card's description plus the pair
  (`fl_fr`, `rl_rr`, `sl_sr`, `fc_lfe`), e.g. `Creative_X_Fi_Analog_Surround_7_1_rl_rr`.
- `remap_sinks` now fully applies at every start: a sink whose entry changed is unloaded
  and reloaded with the new settings (the previous one is restored if the new one fails
  to load), and a sink this add-on loaded whose entry was removed is unloaded. The add-on
  records the sinks it manages in `remap_sinks_state.json` next to `custom.pa`, and never
  unloads or changes a sink it didn't create. This happens before zones start, so each
  zone keeps its port and Music Assistant player.
- `remap_sinks` entries that are not loaded yet are now loaded at add-on start, before
  zones are created, so each gets its AirPlay 2 zone straight away. An entry whose master
  channels are already used by another sink on the same card (configured or not) is not
  loaded, is commented out in `custom.pa` with the reason, and is logged. Sinks that are
  already loaded are never unloaded or changed.
- `remap_sinks` option. On every start the add-on writes these as `load-module
  module-remap-sink` lines to `custom.pa` in its config folder
  (`/addon_configs/<slug>/custom.pa`), inside a marked block; text outside the block is
  kept. Remap sinks that are loaded but not in the options are listed there as comments.
  Nothing is loaded into PulseAudio yet; copy the block into the audio plugin's

## [2.0] - 2026-11-02

This release brings the beta channel's work since 1.01 to the stable add-on.

### Added
- **Own LAN IP for the zones** (`ap2_ip`, `ap2_gateway`, `ap2_mac`, `ap2_shim_ip`).
  avahi, nqptp and all zones run in a private network namespace on a macvlan with
  their own address, plus a host-side shim so apps on the host can reach them. This
  lets Music Assistant on the same host use AirPlay 2 with PTP timing instead of
  falling back to compatibility mode. If setup fails, the add-on starts on the host's
  address as before. Requires the new `NET_ADMIN`/`SYS_ADMIN` privileges and runs
  without AppArmor.
- **Zones follow PulseAudio while running.** A new zone manager starts and stops zones
  as remap sinks appear and disappear (event-driven, with a 30 s re-check), restarts a
  zone's shairport-sync if it exits, and restarts all zones after a PulseAudio restart.
  Returning zones keep their port and AirPlay 2 device ID.
- **Bluetooth speakers get a zone automatically**, named after the speaker, when their
  A2DP sink appears. No remap sink needed; a remap sink on top still takes precedence.
- **`log_level` option** (`v`, `vv`, `vvv`) for the per-zone shairport-sync logs.
- **Per-zone rename**: `name = "...";` in a zone's `<zone>-ap2.custom` file replaces the
  generated name instead of causing a fatal duplicate setting.
- shairport-sync statistics in each zone log while playing.
- Option descriptions in the add-on's Configuration tab.

### Changed
- **shairport-sync is pinned to the 5.6.2 release** (previously the development
  branch), built with a compatibility patch for Music Assistant's AirPlay 2 sender:
  - derives the audio format from the stream SETUP when the sender sends SSRC 0
    (see mikebrady/shairport-sync#2319);
  - compares flush sequence numbers in the sender's 16-bit space, so track changes
    within a session play instead of going silent;
  - adds ALAC 44.1 kHz/24-bit decoding and resampling.
  Apple senders are unaffected. The patch is `sps-ssrc0-fallback.patch`.
- With `ap2_ip` set, the zones are IPv4-only.
- shairport-sync is built with metadata and MQTT support (not configured by the add-on yet).
- On every start, generated zone configs (`*-ap2.conf`) and all logs are deleted.
  `*-ap2.custom` files, `port_map.txt` and `http_port_map.txt` are kept.

### Fixed
- Duplicate PulseAudio remap sinks (names ending `.2`, `.3`) and the duplicate zones
  they produced: the service generator now takes a lock, and a cleanup pass removes
  leftovers from earlier runs.
- Zones re-registering over and over (`AVAHI_CLIENT_S_COLLISION`): avahi is restricted to
  the LAN interface (from the default route, or `AIRPLAY_INTERFACE`) and uses its own
  host name, `airplay2-multiroom`.
- HDMI-backed zones staying silent after the receiver or TV was power-cycled: master
  sinks are suspended and resumed at startup.

## [1.01] - 2026-10-05

First public release: AirPlay 2 zones for PulseAudio remap sinks and Google Cast
devices, built on shairport-sync and nqptp.

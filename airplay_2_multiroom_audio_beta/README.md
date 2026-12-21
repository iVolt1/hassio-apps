# AirPlay 2 Multiroom Audio

Turn your existing PulseAudio-backed audio hardware **and** your Google Cast (Chromecast/Google Home) speakers into AirPlay 2 receivers, so you can play to all of them — individually or grouped — from any AirPlay 2 source (iPhone, iPad, Mac).

This addon merges what used to be two separate things — AirPlay 2 receivers for local sound cards, and a bridge that relays AirPlay 2 audio to Google Cast devices — into a single Home Assistant addon.

## What it does

- Creates an [AirPlay 2](https://github.com/mikebrady/shairport-sync) receiver (via `shairport-sync`) for each PulseAudio remap sink, so each physical output (a zone, a room, a card's channel pair) shows up as its own AirPlay 2 speaker. The add-on's web panel creates and manages those sinks for you.
- Gives every connected Bluetooth speaker a zone of its own, named after the speaker.
- Scans your network for Google Cast devices (speakers, speaker groups/stereo pairs, Cast-enabled soundbars) and creates a matching AirPlay 2 receiver for each one too, relaying the audio through to Cast — so devices that don't natively speak AirPlay 2 still show up as AirPlay 2 speakers.
- Skips any Cast device that's already advertising its own, real AirPlay 2 receiver (some TVs and soundbars have this built in) — it's detected automatically, not configured by name, so you never end up with two entries for the same physical device.
- Bridges AirPlay 1-only devices (an older AirPlay speaker or receiver) into AirPlay 2, so they can be grouped and kept in step with the other rooms (see **AirPlay 1 devices** under **Advanced**).
- Can send the host's line in to an AirPlay receiver whenever there's a signal (see **Line in** under **Advanced**).
- All AirPlay 2 zones — sink-backed and Cast-backed alike — support AirPlay 2's native multi-room grouping, so you can select several speakers at once from your source device.
- This addon doesn't limit you to just the zones it creates: any other AirPlay 2 receiver already on your network (a HomePod, a smart TV, a soundbar with AirPlay 2 built in, another addon's receivers) shows up in your source's AirPlay picker right alongside this addon's zones, and can be grouped together with them the same way, since AirPlay 2 multi-room isn't specific to this addon — it's a standard feature of the protocol itself.

## Requirements

- A Home Assistant host with PulseAudio already set up and your sound hardware's sinks configured (see **Setting up a new zone** below).
- `host_network: true` — this addon needs real access to your LAN for AirPlay 2 (mDNS/Bonjour) and Cast device discovery to work.
- Google Cast devices must be on the same network/VLAN as the Home Assistant host; discovery relies on mDNS, which typically doesn't cross VLANs without an mDNS reflector.

## Web panel

The add-on adds **AirPlay 2 Zones** to Home Assistant's sidebar. It shows every zone and whether it's running, and it's where you set the zones up:

- **Sound cards:** each card's outputs and its PulseAudio remap sinks with their system names. Create a sink on a free channel pair (or one per free pair at once), rename or delete sinks the add-on manages, and adopt sinks made elsewhere (for example by hand or by the Multi-room Audio Controller add-on) so the add-on manages them too. A card's profile, sample rate, format and timer-based scheduling (tsched) are set here as well. On a card that plays two or more zones, timer scheduling is off by default (Auto): with it on, zones that start together change the card's latency as they start, and shairport-sync resyncs and drops the start of the track. Choose **Timer on** for that card to keep PulseAudio's default.
- **Zones:** every zone (sound card, Bluetooth, Cast and AirPlay 1 bridge) with a switch to turn it on or off, and per zone its AirPlay name, latency offset and maximum volume. Saving a change restarts only that zone. **Restart** restarts one zone.
- **Combine sinks:** one sink that plays on two or more other sinks at once, which then becomes a zone of its own.
- **Bluetooth:** **Reset Bluetooth adapter** power-cycles the host's adapter, for adapters that stay connected but stop passing audio.
- **Line in:** see **Line in** under **Advanced**.
- **Download logs** (under **More**): a zip of every log, the panel's settings and a snapshot of PulseAudio, for a bug report.

The panel's settings are kept in `panel-settings.json` in the add-on's config folder.

## Options

On the add-on's **Configuration** tab. Restart the add-on after changing them.

- `log_level` (`v`, `vv` or `vvv`, default `vv`): how much each zone's `shairport-sync` logs.
- `bt_reset_on_start` (default off): power-cycle the Bluetooth adapter when the add-on starts, before any zone starts. The web panel's button does the same at any time.
- `mqtt` (default on): publish the zones over MQTT, see **MQTT and Home Assistant**.
- `ha_package` (default off): a Home Assistant media player per zone, see **One Home Assistant media player per zone**.
- `ap2_ip`, `ap2_gateway`, `ap2_mac`, `ap2_shim_ip` (optional, empty by default): run the zones on a LAN address of their own, e.g. `192.168.1.60/24`, in a separate network namespace, so their PTP timing (nqptp, UDP 319/320) doesn't clash with Music Assistant's AirPlay sender on the same host. `ap2_gateway` is the LAN's gateway, `ap2_mac` a fixed MAC address for that interface (useful for a DHCP reservation), and `ap2_shim_ip` a second host address through which Music Assistant on this host reaches the zones. Leave them all empty to run on the host's own address.

## Setting up a new zone

**Sound card zones (local sound cards, USB DACs, HDMI, etc.):** this addon creates an AirPlay 2 zone for each PulseAudio sink that's a `module-remap-sink`, and names the zone after that remap sink, so the remap sink's name *is* what shows up in your AirPlay picker. A raw hardware sink on its own (even a plain stereo card) gets no zone until it has a remap sink on top of it, even a 1:1 passthrough of the card. Create the remap sinks in the web panel's **Sound cards** section (see **Web panel**); the zone starts within a few seconds, with no restart. Remap sinks made elsewhere work too, and can be adopted in the panel.

**Bluetooth speakers:** pair and connect the speaker on the host, and it gets a zone automatically, named after the speaker. See **Using a Bluetooth speaker as a zone** under **Advanced**.

**Cast-backed zones (Google/Nest speakers, Cast groups, Cast-enabled soundbars):** nothing to configure — every Cast device found on the network gets its own AirPlay 2 zone automatically, unless it's already got a native AirPlay 2 receiver of its own (see above). Devices that appear later are picked up while the add-on runs.

Any zone can be switched off in the web panel's zone list, and back on later.

## Restarting

Zones follow what's there while the add-on runs: a zone starts when its sink appears (a new remap sink, a Bluetooth speaker connecting, a USB DAC plugged in) and stops when it goes, and new Cast devices are picked up as they're found. Changes made in the web panel apply at once.

Restart the add-on after changing its options, or after editing a zone's `.custom` file by hand (or use the zone's **Restart** in the web panel).

Zone names and their AirPlay 2 ports are kept across restarts and across a zone stopping and starting, so a zone's identity in your AirPlay picker (and in Music Assistant) stays the same — it won't reappear as a "new" device.

A zone that is receiving audio but has stopped playing it (for example after an AV receiver or TV was power-cycled) is restarted automatically. If one is still silent, restart it from the web panel, or restart the add-on, which also makes PulseAudio reopen the hardware.

## Troubleshooting

The easiest way to collect everything is the web panel's **Download logs**. The logs are in the add-on's config folder (`/config` inside the add-on, `addon_configs/<addon slug>/` on Home Assistant):

- `shairport-sync/logs/generate_airplay2_services.log` — the add-on's start: which sinks were found and which ports were assigned.
- `shairport-sync/logs/sink_zone_manager.log` — sound card and Bluetooth zones starting, stopping and restarting as sinks come and go.
- `shairport-sync/logs/<zone name>-ap2.log` — each zone's own `shairport-sync` (AirPlay 2 receiver) log.
- `shairport-sync/logs/<device name>-ap1.log` — each AirPlay 1 bridge.
- `shairport-sync/logs/web_panel.log` — the web panel.
- `cast-bridge/logs/cast_bridge_manager.log` — Cast device discovery and each Cast zone's shairport-sync/relay process pair.
- `cast-bridge/logs/<zone name>-bridge.log` — a Cast zone's own relay log (its connection to the Cast device, playback start/stop).
- `line-in/` — the line in service's log and state.

**A zone doesn't show up in your AirPlay picker:**
- Sound card: confirm it's a `module-remap-sink` sink (the web panel lists them, or `pactl list sinks short`), that the zone isn't switched off in the panel, and check `sink_zone_manager.log` for its name.
- Cast-backed: check `cast_bridge_manager.log` for whether it was found on the last scan, and whether it was excluded as already having its own AirPlay 2 receiver.

**No sound from a specific zone, but it shows up fine:** check that zone's own log (`-ap2.log` for sound card and Bluetooth zones, `-bridge.log` as well for Cast zones) for connection errors, then restart the zone from the web panel.

**A zone plays briefly then goes silent, or never recovers after a receiver/TV is power-cycled:** restart the addon — this forces PulseAudio to reopen the underlying hardware device.

## Known limitations

- The iOS Spotify app's own in-app device picker initially shows these zones as classic AirPlay-1-only, regardless of what they actually support. If you hit this, use iOS's system AirPlay picker instead (tap the AirPlay icon, or the status-bar clock/Dynamic Island while something is playing) to select the zone as full AirPlay 2 at least once — after that first play, Spotify's own picker seems to pick up on its real AirPlay 2 capability and shows it correctly from then on.
- Cast zones on the Default Media Receiver (Cast groups, stereo pairs, Nest Minis, or any zone set to it) play behind the other rooms. The Cast device buffers the stream itself, typically 1–3 s, and the zone can start at most 0.9 s early to make up for it (see **Cast zones set their own offset** below). Cast zones on the Sendspin receiver, such as a Chromecast Audio, play in step with the other zones. If you group both kinds regularly, keeping Default Media Receiver speakers in a separate area of the house hides the difference.
- Google's own stereo pairs of Nest Minis can fall behind after a few minutes of playing and drop the stream, or the lead speaker can drop off the network. The add-on can't keep a pair's two halves in step itself, so a pair is only as reliable as Google's pairing on those speakers.

## Advanced

### Custom `general` configuration per zone

Each zone's (sink-backed, Bluetooth or Cast) `shairport-sync` configuration is regenerated on every start, so edits made directly to `<zone name>-ap2.conf` are overwritten. To keep per-zone settings across restarts and updates, use the zone's custom file instead. It's what makes per-device tweaks possible, such as the latency offset a Bluetooth speaker or a Cast device needs to stay in sync with your other rooms (for Bluetooth, see **Using a Bluetooth speaker as a zone** below):

```
/config/shairport-sync/config/<zone name>-ap2.custom
```

(On Home Assistant this folder is the addon's config share, `addon_configs/<addon slug>/shairport-sync/config/`.)

- The file is created automatically on the first start after the zone exists, containing only comments, so it does nothing until you add settings to it. It is never overwritten once it exists, and one file is created per zone.
- It is spliced into that zone's `general` block with libconfig's `@include`, so put only bare `general` settings in it, each ending with a semicolon. Don't add a `general = { ... }` wrapper, and don't use it for other groups such as `sessioncontrol` or `pulseaudio`.
- `name = "...";` renames the zone. For a Cast zone this replaces the underscored name derived from the Cast device, e.g. `Living_Room` → `Living Room`. A renamed zone gets a new AirPlay 2 device ID, so Music Assistant sees it as a new player.
- Don't set anything else the addon already writes into `general`: `port`, `interface`, `output_backend`, `udp_port_base`, or `mdns_backend`. A key defined twice stops that zone's `shairport-sync` from starting.
- A syntax error in the file also stops that one zone from starting. The error appears in `<zone name>-ap2.log`.
- The web panel's AirPlay name, latency offset and maximum volume for a zone are kept in a managed block of this same file. Edit those in the panel; anything else you add by hand outside that block is left alone.
- Restart the zone (web panel) or the addon after editing the file by hand.

**Example: compensating for a Bluetooth speaker or a Cast device.** Both add delay of their own that AirPlay 2 doesn't know about, so they play late when grouped with your other rooms. To make one zone play 250 ms early, put this in that zone's `.custom` file and restart:

```
audio_backend_latency_offset_in_seconds = -0.25;
```

The value is in seconds, and a negative value makes the zone play earlier. Because each zone has its own file, the offset applies only to that zone.

**Cast zones play through the Sendspin Cast receiver.** The bridge launches a Sendspin receiver app on the Cast device (published from [iVolt1/cast](https://github.com/iVolt1/cast), app ID `FB2B8FD2`), pairs with it and sends it each chunk of audio with the time it is due. The receiver keeps its clock in step with the bridge's and plays each chunk on time, so a Cast zone plays in sync with the other zones. Its zone starts 0.6 s early (a latency offset of −0.6 s) to give the bridge time to get the audio there; an offset in the zone's `.custom` file is used instead, and must be −0.3 or less. The receiver's own output delay comes from the Cast model; to set it yourself, put `{"sync_delay_ms": 150}` (for example) in `<zone name>-cast.json` in the same folder, and restart the add-on.

Cast groups refuse to launch other apps, and a Google Nest Mini runs the receiver but has no Web Audio to play it with (it says so aloud). So group and Nest Mini zones keep the Default Media Receiver unless their `-cast.json` sets `"receiver": "sendspin"`.

If the receiver can't be started on a device (the device refuses the app, the receiver reports it can't play there, or it doesn't connect within 30 s), the zone plays through the Default Media Receiver instead, behind the other rooms, until the add-on restarts. The bridge log says why, in a line starting `Could not start the Sendspin receiver`.

**To use the Default Media Receiver instead,** put `{"receiver": "default"}` in `<zone name>-cast.json`. A Cast device buffers a few seconds of the stream it loads there, so the zone plays behind the other rooms. With it, the following applies.

**Stream format.** The Default Media Receiver gets a live 24-bit FLAC stream from the bridge: lossless, at about half the size of WAV, which suits speakers on Wi-Fi. `"stream_format"` (`flac`, `wav` or `mp3`) and `"stream_type"` (`LIVE` or `BUFFERED`) in `<zone name>-cast.json` change it, for example `{"receiver": "default", "stream_format": "wav"}`. `cast_bridge_manager.log` shows the settings each zone starts with.

**Volume.** A Cast zone's AirPlay volume sets the Cast device's own volume, so a change takes effect at once instead of after the device's buffer. The audio itself stays at full scale. A volume set on the device (for example in Google Home) holds until the next AirPlay volume change.

**Cast zones set their own offset.** While a Cast zone plays, its bridge measures how far behind the Cast device plays (`Cast delay` lines in `<zone name>-bridge.log`) and keeps the result in `<zone name>-cast-delay.json` in the same folder. From the zone's next start, it plays that much early, up to 0.9 s: a sender gives only about a second of lead (an iPhone about 1.1 s), so a larger offset would cut off the start of each track. A Cast device that buffers more than that still plays behind the other rooms, by the difference. An offset set in the zone's `.custom` file is used instead. Delete the `.json` file to stop the automatic offset until the next measurement.

### MQTT and Home Assistant

With the **Mosquitto broker** add-on installed, every zone publishes over MQTT. Nothing needs setting up: the add-on gets the broker's details from the Supervisor. The `mqtt` option turns it off; restart the add-on after changing it.

- **Sensors:** each zone shows up in Home Assistant as a device (manufacturer "Mike Brady", model "Shairport Sync") with sensors for title, artist, album, volume, the sender and whether it is playing, through MQTT discovery.
- **Topics:** `airplay2/<zone>/` with `artist`, `title`, `album`, `volume`, `play_start`, `play_end` and more, plus `cover` (the artwork), and the raw metadata items under `core/<code>` and `ssnc/<code>` that Music Assistant reads. Messages are not retained, so after Home Assistant or the broker restarts the sensors and Cover stay empty until the zone next plays. `<zone>` is the zone's name with spaces and other symbols as `_`, e.g. `airplay2/Dining_Room/title`.
- **Cover art:** each zone's device has a Cover image entity with the artwork of what is playing (from the `cover` topic). Senders that send no artwork leave it empty.
- **Buttons:** each zone's device also has Volume up, Volume down, Play/pause, Next and Previous buttons. They act on the sender that is playing to the zone, for example the iPhone (a volume press is one step of its AirPlay volume), and do nothing while nothing is playing.
- **Remote control:** the buttons publish to the zone's remote topic; you can also publish `play`, `pause`, `playpause`, `nextitem`, `previtem`, `volumeup`, `volumedown` or `stop` to `airplay2/<zone>/remote`. The command goes to the sender that is playing to the zone, for example the iPhone. There is no command to set an absolute volume.
- With `ap2_ip` set, the zones reach the broker on this host's LAN address, so Mosquitto's MQTT port (1883) must stay mapped to the host, as it is by default.

### One Home Assistant media player per zone (`ha_package`)

Music Assistant's media player for a zone only controls what Music Assistant plays, and the Shairport Sync Media Player integration only controls another sender, such as an iPhone. With the `ha_package` option on, the add-on writes a Home Assistant package for every zone, so one entity controls the zone whoever plays to it:

- `media_player.<zone>_airplay` ("<zone> AirPlay"): the Shairport Sync Media Player integration on the zone's MQTT topic.
- `media_player.<zone>_speaker` ("<zone> Speaker"): a universal media player over Music Assistant's player for the zone (`media_player.<zone>`) and the one above. While another sender plays, its controls go to that sender; otherwise to Music Assistant. Point a tile with a volume slider at this one.

Setup, once:

1. Install **Shairport Sync Media Player** from HACS (`parautenbach/hass-shairport-sync`). If you already added zones in it through its UI, delete those entries; the package now adds them.
2. Turn on packages in `configuration.yaml`:
   ```yaml
   homeassistant:
     packages: !include_dir_named packages
   ```
3. Turn on `ha_package`, restart the add-on, then restart Home Assistant.

The files are in `packages/airplay2_zones/`, one per zone. They're rewritten only when a zone changes, and the zone's log then says to restart Home Assistant, which reads packages only at its start. Turning the option off removes the folder. `<zone>` in the entity ids is the zone name in lower case with spaces and other symbols as `_`; a zone whose Music Assistant player is named differently gets no Music Assistant child, and its Speaker player follows the AirPlay one. A package for a zone that no longer exists stays until you delete its file.

### Using a Bluetooth speaker as a zone

A Bluetooth speaker becomes an AirPlay 2 zone as soon as PulseAudio sees it as a sink. The zone is named after the speaker (its alias), and no remap sink is needed; if you do put a remap sink on top of it, that remap sink is the zone instead.

1. **Pair and connect the speaker on the host** with `bluetoothctl` (`pair`, `trust`, `connect`). `trust` lets the speaker reconnect on its own after a reboot or power cycle. Pairing keys are stored by BlueZ and survive reboots. See **Pairing walkthrough** below for the full steps.
2. **Confirm PulseAudio created a sink for it.** `pactl list sinks short | grep bluez` should show something like `bluez_output.AA_BB_CC_DD_EE_FF.1` (PipeWire-pulse) or `bluez_sink.AA_BB_CC_DD_EE_FF.a2dp_sink` (PulseAudio). If the speaker connects but no sink appears, check that its card is on the `a2dp-sink` profile (`pactl list cards short`, then `pactl set-card-profile <card> a2dp-sink`).
3. **The zone starts by itself** within a few seconds and shows up in the web panel, where you can rename it, set its latency offset and maximum volume, or switch it off.

#### Pairing walkthrough

Pairing happens on the Home Assistant host itself, in a shell on the machine that has the Bluetooth adapter. It is not done inside this addon. The host needs a working Bluetooth adapter with BlueZ running, and PulseAudio's Bluetooth module (`module-bluetooth-discover` and `module-bluez5-discover`, or the PipeWire equivalent). You can confirm the modules are loaded with `pactl list modules short | grep blue`.

**1. Open `bluetoothctl` and get the controller ready.**

```bash
bluetoothctl
```

At the `[bluetoothctl]>` prompt:

```
power on
agent on
default-agent
scan on
```

If the controller shows up as `Powered: yes` and `Pairable: yes`, you're ready. If `power on` fails, check `rfkill list` for a blocked adapter (`sudo rfkill unblock bluetooth`).

**2. Put the speaker in pairing mode.** This is usually a long press on its Bluetooth button until a light flashes. Make sure the speaker isn't currently connected to a phone or another device, because a connected speaker stops advertising and won't show up in the scan.

**3. Find the speaker's address.** Watch the scan output for a line like:

```
[NEW] Device AA:BB:CC:DD:EE:FF Speaker Name
```

The `AA:BB:CC:DD:EE:FF` part is the speaker's address. If the scan is noisy, run `devices` once it settles to list what has been seen. Pressing Tab after `pair ` completes known addresses.

**4. Pair, trust, and connect.**

```
pair AA:BB:CC:DD:EE:FF
trust AA:BB:CC:DD:EE:FF
connect AA:BB:CC:DD:EE:FF
scan off
exit
```

Some speakers ask for confirmation or a PIN during `pair`. Answer `yes` to a confirmation request, or try `0000` (or `1234`) for a PIN.

**5. Check the result.**

```bash
bluetoothctl info AA:BB:CC:DD:EE:FF | grep -E "Paired|Trusted|Connected"
pactl list sinks short | grep bluez
```

You want `Paired: yes`, `Trusted: yes`, `Connected: yes`, and a `bluez_output...` or `bluez_sink...` entry in the sink list. The sink name contains the speaker's address and stays the same on every connection.

**If something goes wrong:**

- **The speaker never appears in the scan:** re-trigger pairing mode (the speaker may time out after a minute or two), disconnect it from any other device, and run `scan on` again.
- **`org.bluez.Error.AuthenticationFailed`, or pairing times out:** run `remove AA:BB:CC:DD:EE:FF`, put the speaker back in pairing mode, and start over from `scan on`.
- **It pairs but `connect` fails (for example `br-connection-profile-unavailable`):** PulseAudio's Bluetooth modules probably aren't loaded or aren't talking to BlueZ. Check `pactl list modules short | grep blue` and `journalctl -u bluetooth -b`.
- **It connects but there's no sink:** the card may be on the wrong profile. Run `pactl list cards short | grep bluez`, then `pactl set-card-profile <card name> a2dp-sink` (older versions call it `a2dp_sink`).
- **The adapter's address changes after a replug or reboot:** BlueZ ties pairing keys to the adapter's address, so a different address means the speaker has to be paired again. Compare `bluetoothctl list` across a reboot to check. Some inexpensive USB adapters report a default address.

For more detail on `bluetoothctl` and BlueZ, the Arch Linux wiki's Bluetooth page (https://wiki.archlinux.org/title/Bluetooth) is a good general reference, and `man bluetoothctl` lists every command.

**What happens when the speaker disconnects:** many speakers drop the link after a few minutes of silence, or when powered off or out of range. The Bluetooth sink disappears and the zone stops. When the speaker reconnects, the zone starts again with the same name and port, so it stays the same player in Music Assistant. If an adapter stays connected but stops passing audio, use **Reset Bluetooth adapter** in the web panel (or the `bt_reset_on_start` option).

**Latency and sync:** Bluetooth (A2DP) adds roughly 100–250 ms of delay that AirPlay 2 doesn't know about, so a Bluetooth zone plays late relative to the other rooms when grouped. Compensate for it with a negative latency offset, in the web panel's zone list or in the zone's custom configuration (see **Custom `general` configuration per zone**, above). The delay depends on the codec (SBC vs AAC, for example) and can differ slightly between connections, so re-tune if the speaker changes codec or you notice drift after a reconnect.

To measure the delay, play a click track (a short, sharp click once per second) to the Bluetooth zone and a non-Bluetooth zone at the same time and record both with your phone, standing about equidistant from the two. Zoom in on one click in an audio editor such as Audacity and measure the gap between the two onsets. Use that gap, as a negative number of seconds, as your starting offset, then re-record and adjust until the clicks merge into one.

### AirPlay 1 devices (AirPlay 2 → AirPlay 1 bridge)

AirPlay 1-only devices can't join an AirPlay 2 group. The add-on lists the AirPlay 1 devices it finds on the network in the web panel's zone list, leaving out any that also have AirPlay 2. Switch one on and the add-on starts an AirPlay 2 receiver for it, named after the device, and relays what it plays to the device over AirPlay 1, timed to stay in step with the AirPlay 2 group it's played in. Track information and artwork are passed on too.

Each bridge has its own settings in the panel: its name, a latency offset, a buffer, and the **AirPlay 1 lead** (how far ahead the device is sent audio). Its log is `shairport-sync/logs/<device name>-ap1.log`. A bridge only holds the device while something plays: it closes the connection when playback stops, so between sessions the device is free for other senders, and a resume opens a new connection (it joins the group about 3 s after the other rooms, then plays in step). The AirPlay 1 lead defaults to 600 ms. Each AirPlay 1 device may need its own lead and offset: raise the lead if it drops out, and use the offset if it plays early or late against your other rooms.

### Line in

The web panel's **Line in** section sends the host's default PulseAudio input (the one chosen in Home Assistant's audio settings) to an AirPlay receiver you pick, typically one of Music Assistant's **AirPlay Receiver** plugin receivers, so Music Assistant plays the line in like any other AirPlay source. It sends only while there's a signal: it connects when the input stays above the **threshold** for a moment and disconnects after the **hold** time below it, so the receiver is free in between. A **gain** setting boosts a quiet input, with a limiter so loud passages aren't clipped. The panel shows the input's level and the service's state.

### Using and synchronizing the zones in Music Assistant

Every zone this addon creates shows up in Music Assistant (MA) as an AirPlay player. MA chooses how to stream to it by default, but you can pick the streaming mode yourself, and that choice is the key to getting reliable playback and good sync when you play to several zones at once.

**1. Show the advanced settings.** Open each of this addon's players in MA and turn on **Show advanced settings**. The streaming mode option stays hidden until you do, so repeat it for every player you want to configure.

**2. Set the streaming mode.** In the player's **Configure AirPlay** section, make sure **Enable this protocol on this player** is ticked, then choose a **Streaming mode**:

- **Automatic (recommended) [default]**: MA picks the mode itself.
- **AirPlay 2 - PTP timing**
- **AirPlay 2 - NTP timing**
- **AirPlay 2 - compatibility mode**
- **AirPlay 1 (RAOP)**

For these zones, set the players to **AirPlay 2 - compatibility mode**, or use **AirPlay 1 (RAOP)** instead. Test a mode by playing to the zone, and by playing to a group of zones, before settling on it.

**3. Play to one zone or several.** Select a single player in MA to play to one zone, or group several players and play to the group to hear them together. You can also group the zones from an iPhone, iPad, or Mac with AirPlay 2's own multi-room selection, as described at the top of this README.

MA remembers each player's settings, including the streaming mode. Because this addon keeps each zone's name and AirPlay 2 port stable across restarts (see **Restarting**), the zone comes back as the same player and keeps its settings. If you rename a zone, MA treats it as a new player and its streaming mode returns to **Automatic**, so set it again.

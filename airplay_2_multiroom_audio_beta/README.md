# AirPlay 2 Multiroom Audio

Everything you need to manage the sound cards and USB audio devices on your Home Assistant, and to turn them, your Bluetooth speakers and your Chromecasts into AirPlay 2 speakers you can play to one at a time or all together from Music Assistant or your Apple devices.

- **Manage your sound cards:** choose each card's profile, sample rate and bit depth, and split a 5.1/7.1 card into separate stereo pairs, each its own room.
- **Every room becomes an AirPlay 2 speaker:** each sound card or USB audio output, each stereo pair, each Bluetooth speaker and each Chromecast.
- **Group rooms in sync:** with each other and with HomePods, TVs and other AirPlay 2 speakers.
- **Bring older speakers along:** AirPlay 1-only receivers become AirPlay 2 speakers that can join groups.
- **One room, several speakers:** a combine sink plays to several outputs as one speaker.
- **Line in:** a turntable, TV or PC plugged into the default input plays through Music Assistant in any room.
- **Set up in a web panel:** rooms on and off, names, delay and volume limits, nothing to type by hand.

## Music Assistant and Apple devices together

Play from Music Assistant for whole-house listening and from your iPhone, iPad or Mac when you just want to send something quickly; both work on the same speakers. In Music Assistant, play to every AirPlay speaker through Music Assistant's **Sendspin bridge** (the player's output set to Sendspin): the rooms from this add-on, AirPlay 1 devices, this add-on's Chromecast rooms and any other AirPlay speaker. Sendspin then keeps them all, and your other Sendspin players, in step from one clock. Your Apple devices use AirPlay 2 directly, through the AirPlay picker.

| Speaker | From Music Assistant | From an iPhone, iPad or Mac |
|---|---|---|
| A room from this add-on (sound card, stereo pair, USB audio, Bluetooth, combine sink) | the room's AirPlay player, output Sendspin | the room in the AirPlay picker |
| A Chromecast room from this add-on | its AirPlay player, output Sendspin | the room in the AirPlay picker |
| An AirPlay 1-only device (e.g. TuneAero) | **the device's own** AirPlay player, output Sendspin | **this add-on's bridge room** for it, so it can be grouped |
| Other AirPlay 2 speakers (HomePod, TV, soundbar) | their AirPlay player, output Sendspin | the AirPlay picker |
| Line in | Music Assistant's AirPlay Receiver plugin player that the Line in tab sends to | (not used) |

Tips:
- **Start playback on a wired player**, then add the others to its group. If the group's first player is on Wi-Fi or is a browser tab and it drops out, the whole group stops; as a member, only that player does.
- **Players on Wi-Fi:** set Music Assistant's Sendspin output to FLAC. It needs about half the bandwidth of uncompressed audio and rides out slow moments better.
- **An AirPlay 1 device takes one sender at a time.** Don't play to both its own player and this add-on's bridge room from Music Assistant: the two take the device from each other.
- **Taking a room over from your iPhone** works: the room switches to the iPhone, and Music Assistant can play there again afterwards.
- **Chromecasts** don't stay as tightly in step as the other rooms. They're best in their own part of the house, or in their own groups.

## Requirements

- A Home Assistant host with PulseAudio already set up and your sound hardware's sinks configured (see **Setting up a new zone** below).
- `host_network: true` — this addon needs real access to your LAN for AirPlay 2 (mDNS/Bonjour) and Cast device discovery to work.
- Google Cast devices must be on the same network/VLAN as the Home Assistant host; discovery relies on mDNS, which typically doesn't cross VLANs without an mDNS reflector.

## Setting up a new zone

**Sink-backed zones (local sound cards, USB DACs, HDMI, Bluetooth speakers, etc.):** this addon only creates an AirPlay 2 zone for a PulseAudio sink that's a `module-remap-sink` — and it names the zone after that remap sink's own name, so the remap sink's name *is* what shows up in your AirPlay picker. A raw hardware sink on its own (even a plain stereo card with nothing multi-channel about it) won't be picked up until it has a remap sink built on top of it — this applies even when the remap sink would just be a 1:1, all-channels passthrough of the card. A Bluetooth speaker works the same way once it's paired and PulseAudio shows it as a sink; see **Using a Bluetooth speaker as a zone** under **Advanced**.

The recommended way to create these remap sinks is with the **Multi-room Audio Controller** addon, rather than creating them by hand with `pactl`. Add or rename a zone there, restart this addon afterward, and it'll pick up the new remap sink and create (or rename) the matching AirPlay 2 zone for it automatically.

**Cast-backed zones (Google/Nest speakers, Cast groups, Cast-enabled soundbars):** nothing to configure — every Cast device found on the network gets its own AirPlay 2 zone automatically, unless it's already got a native AirPlay 2 receiver of its own (see above).

## Restarting

Restart this addon whenever you:
- Add, rename, or remove a PulseAudio remap sink.
- Add or remove a Google Cast device on your network.

A restart re-scans both PulseAudio and the network and regenerates the AirPlay 2 zone list to match. Zone names and their AirPlay 2 ports are persisted across restarts, so a zone's identity in your AirPlay picker stays stable — it won't reappear as a "new" device each time.

If your AV receiver or a TV was power-cycled or had its HDMI cable unplugged, restarting this addon (or just waiting for its next scheduled restart) will also recover sinks that PulseAudio otherwise leaves silently stuck.

## Troubleshooting

Logs live under `/config/shairport-sync/logs/`:

- `generate_airplay2_services.log` — what happened on the most recent sink scan/zone generation pass (which sinks were found, which ports were assigned, any sinks that had to be bounced/recreated).
- `<zone name>-ap2.log` — each zone's own `shairport-sync` (AirPlay 2 receiver) log.
- `cast_bridge_manager.log` — Cast device discovery and the overall status of each Cast Bridge zone's shairport-sync/relay process pair.
- `<zone name>-bridge.log` (under `/config/cast-bridge/logs/`) — a Cast-backed zone's own relay log (its connection to the Cast device, playback start/stop).

**A zone doesn't show up in your AirPlay picker:**
- Sink-backed: confirm it's a `module-remap-sink` sink (`pactl list sinks short`) and check `generate_airplay2_services.log` for its name.
- Cast-backed: check `cast_bridge_manager.log` for whether it was found on the last scan, and whether it was excluded as already having its own AirPlay 2 receiver.

**No sound from a specific zone, but it shows up fine:** check that zone's own log (`-ap2.log` for sink zones, `-bridge.log` for Cast zones) for connection errors, then restart the addon.

**A zone plays briefly then goes silent, or never recovers after a receiver/TV is power-cycled:** restart the addon — this forces PulseAudio to reopen the underlying hardware device.

## Known limitations

- The iOS Spotify app's own in-app device picker initially shows these zones as classic AirPlay-1-only, regardless of what they actually support. If you hit this, use iOS's system AirPlay picker instead (tap the AirPlay icon, or the status-bar clock/Dynamic Island while something is playing) to select the zone as full AirPlay 2 at least once — after that first play, Spotify's own picker seems to pick up on its real AirPlay 2 capability and shows it correctly from then on.
- A brand-new Cast device or a renamed/removed one is only picked up on the next addon restart — there's no live rescanning while it's running.
- Grouping a Cast-backed zone together with a sink-backed (true AirPlay 2) zone likely won't play in tight sync. Sink-backed zones stay tightly synced with each other because they share AirPlay 2's own timing protocol (PTP, via nqptp) directly. A Cast-backed zone's audio, by contrast, is relayed through to the Cast device rather than played by an AirPlay 2 receiver itself, so it picks up its own separate buffering/latency along the way — it should stay in sync with other Cast-backed zones reasonably well, but not with the sink-backed ones. If you're grouping across both kinds regularly, placing AP2 (sink-backed) speakers and Cast-backed speakers in different, separated areas of the house helps mask any drift between them.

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
- Restart the addon after editing the file.

**Example: compensating for a Bluetooth speaker or a Cast device.** Both add delay of their own that AirPlay 2 doesn't know about, so they play late when grouped with your other rooms. To make one zone play 250 ms early, put this in that zone's `.custom` file and restart:

```
audio_backend_latency_offset_in_seconds = -0.25;
```

The value is in seconds, and a negative value makes the zone play earlier. Because each zone has its own file, the offset applies only to that zone.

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

A Bluetooth speaker can be an AirPlay 2 zone like any other output, as long as PulseAudio sees it as a sink and a remap sink has been built on top of it.

1. **Pair and connect the speaker on the host** with `bluetoothctl` (`pair`, `trust`, `connect`). `trust` lets the speaker reconnect on its own after a reboot or power cycle. Pairing keys are stored by BlueZ and survive reboots. See **Pairing walkthrough** below for the full steps.
2. **Confirm PulseAudio created a sink for it.** `pactl list sinks short | grep bluez` should show something like `bluez_output.AA_BB_CC_DD_EE_FF.1` (PipeWire-pulse) or `bluez_sink.AA_BB_CC_DD_EE_FF.a2dp_sink` (PulseAudio). If the speaker connects but no sink appears, check that its card is on the `a2dp-sink` profile (`pactl list cards short`, then `pactl set-card-profile <card> a2dp-sink`).
3. **Create a remap sink on top of the Bluetooth sink** in the **Multi-room Audio Controller** addon, exactly as you would for a sound card (see **Setting up a new zone**).
4. **Restart this addon** with the speaker connected. The zone is built from the remap sink, so it's only generated if the Bluetooth sink and its remap sink exist at that moment.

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

**What happens when the speaker disconnects:** many speakers drop the link after a few minutes of silence, or when powered off or out of range. The Bluetooth sink disappears, and the remap sink built on it goes with it. When the speaker reconnects, the Bluetooth sink returns but the remap sink is not recreated automatically, and the zone's receiver is left pointing at a sink that no longer exists. Reconnect the speaker, make sure its remap sink is back, and restart this addon.

**Latency and sync:** Bluetooth (A2DP) adds roughly 100–250 ms of delay that AirPlay 2 doesn't know about, so a Bluetooth zone plays late relative to the other rooms when grouped. Compensate for it with a negative latency offset in the zone's custom configuration (see **Custom `general` configuration per zone**, above). The delay depends on the codec (SBC vs AAC, for example) and can differ slightly between connections, so re-tune if the speaker changes codec or you notice drift after a reconnect.

To measure the delay, play a click track (a short, sharp click once per second) to the Bluetooth zone and a non-Bluetooth zone at the same time and record both with your phone, standing about equidistant from the two. Zoom in on one click in an audio editor such as Audacity and measure the gap between the two onsets. Use that gap, as a negative number of seconds, as your starting offset, then re-record and adjust until the clicks merge into one.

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

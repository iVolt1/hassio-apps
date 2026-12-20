FROM ghcr.io/home-assistant/base:latest AS nqptp-builder
RUN apk add --no-cache build-base git autoconf automake libtool pkgconfig
WORKDIR /tmp
# nqptp serves 16 shairport-sync instances and frees a slot only when it exits;
# every zone name started since the add-on started takes one, and zones past
# the 16th start in AirPlay 1 mode ("NQPTP service not found"). Allow 64.
RUN git clone https://github.com/mikebrady/nqptp.git && \
    cd nqptp && \
    git switch development && \
    sed -i 's|#include <linux/if_packet.h>|#include <netpacket/packet.h>|' nqptp-utilities.c && \
    grep -q '^#define MAX_CLIENTS 16$' nqptp.h && \
    sed -i 's/^#define MAX_CLIENTS 16$/#define MAX_CLIENTS 64/' nqptp.h && \
    autoreconf -fi && \
    CFLAGS="-DCONFIG_FOR_LINUX" ./configure && \
    make -j$(nproc) && \
    make install DESTDIR=/tmp/nqptp-install

# cliairplay (Music Assistant's AirPlay 1/2 sender), for the AirPlay 1 bridge.
# Built fully static on Debian: its prebuilt libraop libraries are glibc
# builds, and a static binary runs on this Alpine image without gcompat.
# Only libraop's own submodules are needed (its prebuilt targets/), not the
# OpenSSL/BoringSSL sources nested below them.
FROM debian:bookworm-slim AS cliairplay-builder
RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential git ca-certificates && rm -rf /var/lib/apt/lists/*
WORKDIR /tmp
# Builds the newest airplay-cli release tag (vX.Y.Z, pre-releases skipped), so
# each rebuild follows Music Assistant's releases with no edits here. The
# binary's version string is that tag.
# Patch: CLIAIRPLAY_RAOP_LEAD_MS sets the RAOP lead, which is fixed at 2000 ms
# upstream. The bridge needs a short lead: TuneAero-type receivers wait their
# reported latency (lead + 250 ms) after audio arrives, and a start with less
# lead than that plays late by a different amount each time, so the group
# falls out of step after a seek or skip. If a release ever conflicts with the
# patch, the build stops here.
COPY cliairplay-raop-lead.patch /tmp/cliairplay-raop-lead.patch
# CLIAIRPLAY_TAG pins a release (e.g. v0.5.28); empty builds the newest one.
ARG CLIAIRPLAY_TAG=
RUN git clone https://github.com/music-assistant/airplay-cli.git && \
    cd airplay-cli && \
    TAG=${CLIAIRPLAY_TAG:-$(git tag -l 'v*' --sort=-v:refname | grep -E '^v[0-9]+\.[0-9]+\.[0-9]+$' | head -1)} && \
    echo "airplay-cli release: ${TAG}" && \
    git checkout -q "${TAG}" && \
    git apply /tmp/cliairplay-raop-lead.patch && \
    git submodule update --init --depth 1 libraop && \
    git -C libraop submodule update --init --depth 1 && \
    make -j$(nproc) STATIC=1 EXTRA_LDFLAGS=-static VERSION=${TAG#v} && \
    cp bin/cliairplay-linux-* /tmp/cliairplay && \
    /tmp/cliairplay --check

FROM ghcr.io/home-assistant/base:latest AS alpine-builder
RUN apk add --no-cache \
    build-base git autoconf automake libtool pkgconfig \
    libconfig-dev popt-dev openssl-dev soxr-dev pulseaudio-dev \
    avahi-dev libplist-dev libsodium-dev libgcrypt-dev \
    util-linux-dev ffmpeg-dev xxd libplist-util ca-certificates mosquitto-dev
WORKDIR /tmp
# Pinned to the 5.6.3 release, plus a local patch: for senders that send SSRC 0 on
# buffered AirPlay 2 packets (Music Assistant's cliairplay), take the audio format from
# the stream SETUP's audioFormat instead. See mikebrady/shairport-sync#2319.
COPY sps-ssrc0-fallback.patch /tmp/sps-ssrc0-fallback.patch
# Pinned to 5.8.1 (bedd89d4, "Fix over-zealous setup stage checking"; the
# 5.8.1 tag itself still points at the 5.8 commit, without that fix), so a
# rebuild can't pull in untested upstream changes. Built with the blockaudio
# backend, which the AirPlay 1 bridge reads.
# Local patch: an iOS stream SETUP without a session key (shk) can't be decrypted,
# so refuse it and close the connection; iOS then opens a new one that has the key.
# See mikebrady/shairport-sync#2238.
COPY sps-missing-shk.patch /tmp/sps-missing-shk.patch
ARG SPS_COMMIT=bedd89d4a28759fe690bca5292192d2a774e9b06
RUN git clone https://github.com/mikebrady/shairport-sync.git shairport-sync-ap2 && \
#RUN git clone --depth 1 --branch 5.6.3 https://github.com/mikebrady/shairport-sync.git shairport-sync-ap2 && \
    cd shairport-sync-ap2 && \
    git checkout ${SPS_COMMIT} && \
    #git apply /tmp/sps-ssrc0-fallback.patch && \
    git apply /tmp/sps-missing-shk.patch && \
    autoreconf -fi && \
    ./configure \
        --prefix=/usr \
        --sysconfdir=/etc \
        --with-soxr \
        --with-avahi \
        --with-ssl=openssl \
        --with-airplay-2 \
        --with-pulseaudio \
        --with-pipe \
        --with-blockaudio \
        --with-metadata \
        --with-mqtt-client \
        CFLAGS="-DCONFIG_FOR_LINUX" && \
    make -j$(nproc) && \
    strip shairport-sync && \
    make install DESTDIR=/tmp/shairport-ap2-install

FROM ghcr.io/home-assistant/base:latest AS base
# python3/py3-pip/ffmpeg (the real binary, not just ffmpeg-libs) added
# for cast_bridge_manager.py + cast_bridge_zone.py — Cast device
# discovery/relay used to live in a separate "Cast Bridge" addon, now
# folded into this one container (see generate_airplay2_services.sh
# and run_stage2_hooks.sh for why: nqptp's IPC can't cross containers,
# and the two addons' config mounts didn't actually resolve to the
# same host path either, so keeping this as one addon avoids both
# problems at the root).
RUN apk add -U -q --no-cache --no-progress \
    libconfig popt soxr openssl pulseaudio pulseaudio-utils \
    avahi dbus libplist libplist-util libsodium libgcrypt \
    util-linux ffmpeg-libs ffmpeg iproute2 libgcc libstdc++ bash curl \
    python3 py3-pip mosquitto-libs
COPY --from=nqptp-builder /tmp/nqptp-install/usr/local/bin/nqptp /usr/local/bin/nqptp
COPY --from=alpine-builder /tmp/shairport-ap2-install/usr/bin/shairport-sync /usr/bin/shairport-sync
COPY --from=cliairplay-builder /tmp/cliairplay /usr/bin/cliairplay
RUN mkdir -p /config/shairport-sync /config/cast-bridge /media/music/castbridge /run/dbus
ENV S6_BEHAVIOUR_IF_STAGE2_FAILS=2
ENV S6_KEEP_ENV=1
# The add-on's private bus (avahi, shairport-sync); /run/dbus is the host bus (host_dbus).
ENV DBUS_SYSTEM_BUS_ADDRESS=unix:path=/run/ap2-dbus/system_bus_socket

WORKDIR /usr/sbin
COPY requirements.txt .
RUN pip install --break-system-packages --no-cache-dir -r requirements.txt

COPY generate_airplay2_services.sh /usr/sbin/generate_airplay2_services.sh
COPY run_stage2_hooks.sh /usr/sbin/run_stage2_hooks.sh
COPY cast_bridge_manager.py /usr/sbin/cast_bridge_manager.py
COPY cast_bridge_zone.py /usr/sbin/cast_bridge_zone.py
COPY cast_sendspin.py /usr/sbin/cast_sendspin.py
COPY sink_zone_manager.py /usr/sbin/sink_zone_manager.py
COPY remap_sinks.py /usr/sbin/remap_sinks.py
COPY panel_settings.py /usr/sbin/panel_settings.py
COPY mqtt_zone.py /usr/sbin/mqtt_zone.py
COPY ha_package.py /usr/sbin/ha_package.py
COPY web_panel.py /usr/sbin/web_panel.py
COPY bt_reset.py /usr/sbin/bt_reset.py
COPY ap1_test.py /usr/sbin/ap1_test.py
COPY ap1_bridge.py /usr/sbin/ap1_bridge.py
COPY linein_airplay.py /usr/sbin/linein_airplay.py
COPY ap1_bridge_manager.py /usr/sbin/ap1_bridge_manager.py
RUN chmod +x /usr/sbin/generate_airplay2_services.sh \
             /usr/sbin/run_stage2_hooks.sh
ENV S6_STAGE2_HOOK=/usr/sbin/run_stage2_hooks.sh
RUN rm -rf /usr/share/man /usr/share/doc /usr/share/info /var/cache/apk/* /tmp/* /usr/share/locale/*
LABEL io.hass.arch="amd64|aarch64" io.hass.name="AirPlay 2 Local Audio"

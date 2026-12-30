#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from __future__ import annotations
import argparse
import base64
import collections
import configparser
import contextlib
import csv
import datetime as _dt
import fnmatch
import functools
import glob
import hashlib
import http.client
import io
import ipaddress
import json
import os
import pwd
import re
import secrets
import shlex
import shutil
import signal
import socket
import ssl
import stat
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import zlib
from collections import OrderedDict, deque
from decimal import Decimal, InvalidOperation
from html.parser import HTMLParser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from itertools import takewhile, zip_longest
from pathlib import Path
from types import SimpleNamespace

VERSION = "0.40.0"
DATE_STR = "2026-12-30"
APP_NAME = "DMR_1701_Gateway"
PORT = 8988

INSTALL_BIN_PATH = "/usr/local/bin/dmrgate.py"
INSTALL_DIR = "/usr/local/lib/asl_dvs/dmrgate"
SERVICE_NAME = "dmrgate.service"
SYSTEMD_SERVICE_PATH = "/etc/systemd/system/dmrgate.service"
_SYSTEMD_UNIT_DIR = "/etc/systemd/system"

CONFIG_DIR = os.environ.get("DMRGATE_CONFIG_DIR", "/etc/asl_dvs/dmrgate")
CONF_PATH = os.path.join(CONFIG_DIR, "dmrgate.json")
HOST_INI = "MMDVM-Host.ini"
NET_INI = "DMRGateway.ini"
RUN_DIR = os.environ.get("DMRGATE_RUN_DIR", "/run/asl_dvs/dmrgate")
STATE_DIR = os.environ.get("DMRGATE_STATE_DIR", "/var/lib/asl_dvs/dmrgate")
PROGRAM_DIR = os.environ.get("DMRGATE_PROGRAM_DIR", "/usr/local/lib/asl_dvs/dmrgate/hotspot")
UNIT_DIR = os.environ.get("DMRGATE_UNIT_DIR", _SYSTEMD_UNIT_DIR)
UNIT_DIRS = (UNIT_DIR, "/lib/systemd/system", "/usr/lib/systemd/system")
JOB_PATH = os.path.join(STATE_DIR, "install.json")
PROGRESS_PATH = os.path.join(RUN_DIR, "install.progress")
DVS_PATH = os.path.join(STATE_DIR, "dvswitch.json")
DVS_UNITS = ("analog_bridge.service", "Analog_Bridge.service", "mmdvm_bridge.service", "MMDVM_Bridge.service",
             "md380-emu.service", "stfu.service", "STFU.service", "ysfgateway.service", "ysfparrot.service", "p25gateway.service",
             "nxdngateway.service", "ircddbgatewayd.service", "webproxy.service")
BUILD_DIR = os.path.join(STATE_DIR, "build")
SOURCE_DIR = os.path.join(STATE_DIR, "sources")
NODE_CONF = os.environ.get("DMRGATE_NODE_CONF", "/etc/asl_dvs/asl_dvs.conf")
NODE_TLS_DIR = os.environ.get("ASL_DVS_NODE_TLS", "/etc/asl_dvs/tls/node")
TLS_SOURCES = ("/etc/asl_dvs/nodetalker_tls",)
TLS_DIR = os.path.join(CONFIG_DIR, "tls")
SYS_DIR = "/sys"
DEV_DIR = "/dev"
MAX_CONN_GLOBAL = 32
MAX_CONN_PER_IP = 12
ZIP_MIN = 1024
MAX_JSON_BYTES = 65536

RADIO_USB = ("1fc9", "0094")
HOST_UNIT = "mmdvmhost.service"
NET_UNIT = "dmrgateway.service"
HOTSPOT_UNITS = (HOST_UNIT, NET_UNIT)
UNIT_MARK = "# Written by DMR_1701_Gateway. Changes here are replaced."
JOB_UNIT = "dmrgate-install"
NET_PORT = 62031
HOST_UDP = 62052
GATE_UDP = 62051
TGIF_PREFIX = 5
ROOM_CHARS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
ROOM_FIRST = 10000
ROOM_ECHO = ("1", "ECHO", "This Pi plays back what you say", "", 0, "")
STAR_KINDS = ("XRF", "DCS", "REF")
STAR_BAND = "B"
STAR_CALL = r"(?!(?:XRF|DCS|REF|XLX)[0-9])(?=[A-Z]*[0-9])(?=[0-9]*[A-Z])[A-Z0-9]{3,6}"
STAR_LINKS = OrderedDict([("REF", "D-Plus"), ("XRF", "DExtra")])
STAR_OWN = 3000
REPEATERS_MAX = 20
M17_WORDS = SimpleNamespace(
    form=r"(?:M17-?)?([A-Z0-9]{3})", row=re.compile(r"(M17-[A-Z0-9]{3})\s+([A-Za-z0-9.-]{1,80})\s+([0-9]{1,5})\s*$"),
    count=lambda found: functools.reduce(lambda at, char: at * 36 + ROOM_CHARS.index(char), found.group(1), 0),
    spell=lambda at: "M17-" + "".join(ROOM_CHARS[at // size % 36] for size in (1296, 36, 1)))
STAR_WORDS = SimpleNamespace(
    form=r"(XRF|DCS|REF)-?([0-9]{1,3})|" + STAR_CALL, row=re.compile(r"((?:XRF|DCS|REF)[0-9]{3})\s+((?:BYTE\.){3}BYTE)()(?:\s+L)?\s*$".replace("BYTE", "(?:25[0-5]|2[0-4][0-9]|1[0-9]{2}|[1-9]?[0-9])")),
    count=lambda found: STAR_KINDS.index(found.group(1)) * 1000 + int(found.group(2)) if found.group(1) else STAR_OWN + repeater_at(found.group(0)),
    spell=lambda at: "%s%03d" % (STAR_KINDS[at // 1000], at % 1000) if at < STAR_OWN else repeater_call(at - STAR_OWN))
YSF = SimpleNamespace(
    name="DMR2YSF", mode="YSF", words=None, what="YSF (Fusion)", prefix=7, last=99999, span=999999, lends=False, level="VoiceLevel", digits=5, sample="52", rule="A YSF room has a number of up to 5 digits.",
    keys=("ysf", "link"), inis=("YSFGateway.ini", "DMR2YSF.ini"), units=("dmrgate-ysf.service", "dmrgate-dmr2ysf.service"),
    udp=62053, back=62054, link=62055, gate=62056, out=62057,
    lists=("rooms",), url=os.environ.get("DMRGATE_ROOMS_URL", "https://www.pistar.uk/downloads/YSF_Hosts.txt"),
    path=os.path.join(STATE_DIR, "YSF_Hosts.txt"), json=os.path.join(STATE_DIR, "ysf_rooms.json"), run="/run/dmrgate-ysf/rooms.json",
    least=200, tells="Linked to |Link has|Connect to |Disconnect |.re-.connection", again="every 2 minutes")
NXDN = SimpleNamespace(
    name="DMR2NXDN", mode="NXDN", words=None, what="NXDN", prefix=9, last=65535, span=999999, lends=True, level="VoiceLevel", digits=0, sample="10200", rule="An NXDN room has a number from 1 to 65535.",
    keys=("nxdn", "nxlink"), inis=("NXDNGateway.ini", "DMR2NXDN.ini"), units=("dmrgate-nxdn.service", "dmrgate-dmr2nxdn.service"),
    udp=62058, back=62059, link=62060, gate=62061, out=62062,
    lists=("nxrooms", "nxids"), url=os.environ.get("DMRGATE_NXDN_URL", "https://www.pistar.uk/downloads/NXDNHosts.json"),
    path=os.path.join(STATE_DIR, "NXDNHosts.json"), json=os.path.join(STATE_DIR, "nxdn_rooms.json"), run="/run/dmrgate-nxdn/rooms.json",
    least=100, tells="Linked to |No answer from |Switched to |Unlinking from ", again="every 5 seconds")
P25 = SimpleNamespace(
    name="DMR2P25", mode="P25", words=None, what="P25", prefix=1, last=65535, span=65535, lends=True, level="VoiceLevel", digits=0, sample="10200", rule="A P25 room has a number from 1 to 65535.",
    keys=("p25", "p25link"), inis=("P25Gateway.ini", "DMR2P25.ini"), units=("dmrgate-p25.service", "dmrgate-dmr2p25.service"),
    udp=62063, back=62064, link=62065, gate=62066, out=62067,
    lists=("p25rooms",), url=os.environ.get("DMRGATE_P25_URL", "https://www.pistar.uk/downloads/P25Hosts.json"),
    path=os.path.join(STATE_DIR, "P25Hosts.json"), json=os.path.join(STATE_DIR, "p25_rooms.json"), run="/run/dmrgate-p25/rooms.json",
    least=100, tells=NXDN.tells, again=NXDN.again)
DSTAR = SimpleNamespace(
    name="DMR2DSTAR", mode="D-Star", words=STAR_WORDS, what="D-Star", prefix=2, last=88519, span=88519, lends=True, level="VoiceLevel", digits=0, sample="10312",
    rule="A D-Star room is a reflector and a module, for example XRF012 A, or one of your repeaters.",
    keys=("dstar", "dstarlink"), inis=("DStarGateway.ini", "DMR2DSTAR.ini"), units=("dmrgate-dstar.service", "dmrgate-dmr2dstar.service"),
    udp=62073, back=62074, link=62075, gate=62076, out=62077,
    lists=("dstarrooms",), url=os.environ.get("DMRGATE_DSTAR_URL", " ".join("https://www.pistar.uk/downloads/%s_Hosts.txt" % kind for kind in ("DExtra", "DCS", "DPlus"))),
    path=os.path.join(STATE_DIR, "DStar_Hosts.txt"), json=os.path.join(STATE_DIR, "dstar_rooms.json"), run="/run/dmrgate-dstar/DStar_Hosts.json",
    least=50, tells="Link command from |Unlink command |[A-Z0-9 ]{7}[A-Z] is unknown|(DExtra|D-Plus|DCS) link to |DExtra enabled: |Unable to load/parse ", again="by itself")
M17 = SimpleNamespace(
    name="DMR2M17", mode="M17", words=M17_WORDS, what="M17", prefix=15, last=1223055, span=1777215, lends=True, level="VoiceLevel", digits=0, sample="440484", rule="An M17 room is a reflector and a module, for example M17-M17 C.",
    keys=("m17", "m17link"), inis=("M17Gateway.ini", "DMR2M17.ini"), units=("dmrgate-m17.service", "dmrgate-dmr2m17.service"),
    udp=62068, back=62069, link=62070, gate=62071, out=62072,
    lists=("m17rooms",), url=os.environ.get("DMRGATE_M17_URL", "https://www.pistar.uk/downloads/M17_Hosts.txt"),
    path=os.path.join(STATE_DIR, "M17_Hosts.txt"), json=os.path.join(STATE_DIR, "m17_rooms.txt"), run="/run/dmrgate-m17/rooms.txt",
    least=50, tells="Linked to |Linking |Link lost |Link failed |Relinking |Unlinking from |Unable to |Loaded 0 ", again="every 3 seconds")
BRIDGES = (YSF, NXDN, P25, DSTAR, M17)
LEVELS = (0, 3, 6, 9)
HELPS = OrderedDict([("auto", ("Automatic level", 1)), ("pauses", ("Quieter pauses", 2)), ("peaks", ("Loud word control", 4))])
TONES = OrderedDict([("hear_bass", "HearBass"), ("hear_treble", "HearTreble"), ("send_bass", "SendBass"), ("send_treble", "SendTreble")])
TONE_MAX = 12
BRIDGE_KEYS, BRIDGE_INIS, BRIDGE_UNITS = (tuple(name for bridge in BRIDGES for name in getattr(bridge, part)) for part in ("keys", "inis", "units"))
ROOMY_MB = 900
BM_NAME = "BrandMeister"
BM_SERVERS = ("3102.master.brandmeister.network", "3103.master.brandmeister.network", "3104.master.brandmeister.network")
NET_HINTS = ((BM_NAME, BM_SERVERS[::-1]), ("TGIF", ("tgif.network",)), ("FreeDMR", ()), ("FreeSTAR", ()), ("ADN", ()), ("AmComm", ()),
             ("Ham United", ()), ("QuadNet", ()), ("DMR+", ()))
MAIN_NETS = tuple(name for name, _servers in NET_HINTS)
MOST_USE = "passw0rd"
PREFIXES = (0, 5, 8, 4, 7, 6, 2, 1, 9, 3, 10, 11, 12, 13, 14, 15)
FAV_MAX = 120
DMR_NET_MAX = 10
NET_MAX = 20
TUNES_KEPT = 20
CALLS_KEPT = 20
OFF_TG = "4000"
TG_LAST = 16777215
DROPS_SEC = 900
DROPS_TOLD = 3
DROPS_NEAR = 15
LOST_SEC = 900
KEEP_SEC = 3
POWERS = ("250 mW", "500 mW", "1 W", "2.5 W", "5 W")
RF_LEVELS = (0, 26, 51, 76, 99)
CW_MINUTES = (0, 5, 10, 15, 30)
LIMITS = (60, 120, 180)
BANDS = ((Decimal(136), Decimal(174)), (Decimal(400), Decimal(480)))

GATEWAY_LOOKUP = """
	if (m_addrLen == 0U) {
		if (m_found.valid()) {
			if (m_found.wait_for(std::chrono::seconds(0)) != std::future_status::ready)
				return;
			std::pair<sockaddr_storage, unsigned int> found = m_found.get();
			m_addr    = found.first;
			m_addrLen = found.second;
			if (m_addrLen > 0U && open()) {
				m_retryTimer.start(0U, 200U);
				return;
			}
			m_addrLen = 0U;
			LogError("%s, Could not lookup the address of the master", m_name.c_str());
			writeJSONLinkFailed(m_name, "lookup");
			m_retryTimer.start(10U);
			return;
		}

		m_retryTimer.clock(ms);
		if (m_retryTimer.hasExpired()) {
			std::string host = m_host;
			std::string port = std::to_string(m_port);
			std::packaged_task<std::pair<sockaddr_storage, unsigned int>()> look([host, port]() -> std::pair<sockaddr_storage, unsigned int> {
				std::pair<sockaddr_storage, unsigned int> found;
				struct addrinfo hints;
				struct addrinfo* res = nullptr;
				::memset(&found.first, 0, sizeof(found.first));
				::memset(&hints, 0, sizeof(hints));
				found.second = 0U;
				hints.ai_flags = AI_NUMERICSERV;
				if (::getaddrinfo(host.c_str(), port.c_str(), &hints, &res) == 0) {
					::memcpy(&found.first, res->ai_addr, res->ai_addrlen);
					found.second = (unsigned int)res->ai_addrlen;
					::freeaddrinfo(res);
				}
				return found;
			});
			m_found = look.get_future();
			std::thread(std::move(look)).detach();
		}

		return;
	}
"""
GAIN_ROWS = """	-2.0F, -0.67F, 0.297941F, 0.663728F, 1.036829F, 1.438136F, 1.890077F, 2.227970F, 2.478289F, 2.667544F, 2.793619F,
	2.893261F, 3.020630F, 3.138586F, 3.237579F, 3.322570F, 3.432367F, 3.571863F, 3.696650F, 3.814917F, 3.920932F, 4.022503F,
	4.123569F, 4.228291F, 4.370569F, 4.543700F, 4.707695F, 4.848879F, 5.056757F, 5.326468F, 5.777581F, 6.874496F"""
VOICE_LEVEL = OrderedDict([("VoiceLevel.h", """#pragma once

#include <chrono>
#include <cmath>
#include <cstring>

class CVoiceCare {
public:
	void set(unsigned int level, unsigned int help)
	{
		if (level == m_level && help == m_help)
			return;
		m_level = level;
		m_help = help;
		m_gain = float(level);
	}

	bool idle() const { return m_level == 0U && m_help == 0U; }

	float next(float gamma, bool voice)
	{
		long long at = std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::steady_clock::now().time_since_epoch()).count();
		if (at - m_at > 1000)
			restart();
		m_at = at;

		float loud = voice ? ::fmaxf(6.0206F * gamma - 74.7F, -60.0F) : -60.0F;
		bool heard = loud > -60.0F;
		if (heard)
			m_even = m_frames == 0U ? loud : 0.5F * (m_even + loud);
		if (heard && ++m_frames > 5U) {
			if (m_frames % BLOCK == 6U)
				m_block = (m_block + 1U) % BLOCKS, m_low[m_block] = m_high[m_block] = m_even;
			m_low[m_block] = ::fminf(m_low[m_block], m_even);
			m_high[m_block] = ::fmaxf(m_high[m_block], loud);
		}
		float floor = 0.0F, top = -60.0F;
		for (unsigned int n = 0U; n < BLOCKS; n++) {
			floor = ::fminf(floor, m_low[n]);
			top = ::fmaxf(top, m_high[n]);
		}
		bool speech = top > floor + 8.0F, spoken = speech && loud > -50.0F && loud > top - 20.0F && loud > floor + 6.0F;

		if ((m_help & AUTO) != 0U && spoken) {
			m_seen += m_seen < LONG ? 1U : 0U;
			float power = ::powf(10.0F, loud / 10.0F);
			m_power += (power - m_power) / float(m_seen);
			m_call += power;
			if (++m_said == FIRST && ::fabsf(10.0F * ::log10f(m_call / float(FIRST) / m_power)) > 6.0F) {
				m_power = m_call / float(FIRST);
				m_seen = FIRST;
			}
			if (m_seen >= 10U) {
				float want = ::fminf(::fmaxf(aim() - 10.0F * ::log10f(m_power), -12.0F), MOST);
				m_gain += ::fminf(::fmaxf(want - m_gain, -0.3F), ::fminf(::fmaxf(0.04F * (want - m_gain), 0.15F), 0.5F));
			}
		}

		bool pause = speech && floor > NOISE && loud < floor + 5.0F && loud < top - 8.0F;
		m_quiet = pause ? m_quiet + 1U : 0U;
		if ((m_help & PAUSES) == 0U || !pause)
			m_cut = 0.0F;
		else if (m_quiet > HANG)
			m_cut = ::fminf(m_cut + 1.5F, CUT);

		float over = loud + m_gain - KNEE, hold = (m_help & PEAKS) != 0U && over > 0.0F ? over * 0.67F : 0.0F;
		m_held = ::fmaxf(hold, m_held - 1.0F);

		if (spoken) {
			SDone& now = done();
			now.pieces++;
			now.lift += m_gain - m_held;
			now.power += ::pow(10.0, (loud + m_gain - m_held) / 10.0);
			now.held += m_held > 1.0F ? 1U : 0U;
		}
		return m_gain - m_cut - m_held;
	}

	struct SDone {
		unsigned int pieces = 0U;
		unsigned int held = 0U;
		double       lift = 0.0;
		double       power = 0.0;
	};
	static SDone& done() { static SDone now; return now; }
	static float& aim() { static float level = -22.0F; return level; }
	static float still(float gain, float gamma, bool silent) { return silent ? ::fminf(gain, SILENT - 6.0206F * gamma + 74.7F) : gain; }

	enum { AUTO = 1U, PAUSES = 2U, PEAKS = 4U };

private:
	void restart()
	{
		m_seen = m_seen > KEEP ? KEEP : m_seen;
		m_frames = m_block = m_quiet = 0U;
		m_said = 0U;
		m_cut = m_held = m_call = 0.0F;
		for (unsigned int n = 0U; n < BLOCKS; n++) {
			m_low[n] = 0.0F;
			m_high[n] = -60.0F;
		}
	}

	static constexpr float MOST = 20.0F, KNEE = -12.0F, NOISE = -52.0F, SILENT = -60.0F, CUT = 10.0F;
	static constexpr unsigned int LONG = 200U, KEEP = 50U, FIRST = 40U, HANG = 8U, BLOCK = 25U, BLOCKS = 5U;

	unsigned int m_level = 0U;
	unsigned int m_help = 0U;
	unsigned int m_seen = 0U;
	unsigned int m_said = 0U;
	unsigned int m_quiet = 0U;
	long long    m_at = 0;
	float        m_gain = 0.0F;
	float        m_power = 0.0F;
	float        m_call = 0.0F;
	unsigned int m_frames = 0U;
	unsigned int m_block = 0U;
	float        m_even = 0.0F;
	float        m_low[BLOCKS] = {};
	float        m_high[BLOCKS] = {};
	float        m_cut = 0.0F;
	float        m_held = 0.0F;
};

class CVoiceLevel {
public:
	void set(unsigned int level, unsigned int help) { m_care.set(level, help); }
	void start() { m_was = m_now = 0.0F; }

	void raise(unsigned char* out, unsigned int offset)
	{
		static const float GAINS[32U] = {
GAIN_ROWS };
		static const unsigned int TONE_BITS[7U] = { 0U, 1U, 2U, 3U, 37U, 38U, 39U };
		static const unsigned int GAIN_BITS[5U] = { 8U, 9U, 10U, 11U, 36U };

		if (m_care.idle())
			return;

		unsigned int tone = 0U, gain = 0U;
		for (unsigned int i = 0U; i < 7U; i++)
			tone = (tone << 1) | get(out, offset + TONE_BITS[i]);
		for (unsigned int i = 0U; i < 5U; i++)
			gain = (gain << 1) | get(out, offset + GAIN_BITS[i]);
		if (tone >= 120U && tone != 124U && tone != 125U)
			return;

		m_was = GAINS[gain] + 0.5F * m_was;
		float lift = m_care.next(m_was, tone < 120U) / 6.0206F;
		if (tone < 120U) {
			float aim = m_was + lift - 0.5F * m_now;
			for (unsigned int i = 0U; i < 32U; i++) {
				if (::fabsf(GAINS[i] - aim) < ::fabsf(GAINS[gain] - aim))
					gain = i;
			}
			for (unsigned int i = 0U; i < 5U; i++)
				put(out, offset + GAIN_BITS[i], (gain >> (4U - i)) & 1U);
		}
		m_now = GAINS[gain] + 0.5F * m_now;
	}

	void burst(unsigned char* packet)
	{
		if ((packet[15U] & 0x20U) != 0U)
			start();
		else if (!m_care.idle()) {
			for (unsigned int n = 0U; n < 3U; n++)
				piece(packet + 20U, n * 72U);
		}
	}

private:
	static unsigned int get(const unsigned char* data, unsigned int at) { return (data[at >> 3] >> (7U - (at & 7U))) & 1U; }

	static void put(unsigned char* data, unsigned int at, unsigned int bit)
	{
		unsigned char mask = 0x80U >> (at & 7U);
		data[at >> 3] = bit != 0U ? data[at >> 3] | mask : data[at >> 3] & ~mask;
	}

	static unsigned int place(unsigned int start, unsigned int n)
	{
		unsigned int at = start + (n < 71U ? n * 4U % 71U : 71U);
		return at < 108U ? at : at + 48U;
	}

	static unsigned int golay(unsigned int word)
	{
		unsigned int code = word << 11, odd = 0U;
		for (unsigned int n = 23U; n-- > 11U;) {
			if ((code >> n) & 1U)
				code ^= 0xC75U << (n - 11U);
		}
		code |= word << 11;
		for (unsigned int bits = code; bits != 0U; bits >>= 1)
			odd ^= bits & 1U;
		return (code << 1) | odd;
	}

	void piece(unsigned char* data, unsigned int from)
	{
		unsigned int a = 0U;
		for (unsigned int n = 0U; n < 24U; n++)
			a = (a << 1) | get(data, place(from, n));
		if (golay(a >> 12) != a)
			return;

		unsigned char bits[7U];
		::memset(bits, 0, 7U);
		for (unsigned int n = 0U; n < 12U; n++)
			put(bits, n, get(data, place(from, n)));
		for (unsigned int n = 47U; n < 72U; n++)
			put(bits, n - 23U, get(data, place(from, n)));
		raise(bits, 0U);

		unsigned int now = 0U;
		for (unsigned int n = 0U; n < 12U; n++)
			now = (now << 1) | get(bits, n);
		unsigned int code = golay(now), old = (a >> 12) << 4, noise = now << 4;
		for (unsigned int n = 0U; n < 24U; n++)
			put(data, place(from, n), (code >> (23U - n)) & 1U);
		for (unsigned int n = 24U; n < 47U; n++) {
			old = (old * 173U + 13849U) & 0xFFFFU;
			noise = (noise * 173U + 13849U) & 0xFFFFU;
			put(data, place(from, n), get(data, place(from, n)) ^ (old >> 15) ^ (noise >> 15));
		}
		put(data, place(from, 59U), get(bits, 36U));
	}

	CVoiceCare m_care;
	float m_was = 0.0F;
	float m_now = 0.0F;
};
""".replace("GAIN_ROWS", GAIN_ROWS))])
LEVEL_HOLDER = "\tvoid setLevel(unsigned int level, unsigned int help) { m_level.set(level, help); }\n"
LEVEL_INCLUDE = ("#include \"RingBuffer.h\"\n", "#include \"RingBuffer.h\"\n#include \"VoiceLevel.h\"\n")
GATEWAY_EDITS = (
    ("DMRNetwork.h", (
        ("#include <string>\n", "#include <string>\n#include <future>\n#include <utility>\n"),
        ("#include \"RingBuffer.h\"\n", "#include \"RingBuffer.h\"\n#include \"VoiceLevel.h\"\n"),
        ("\tvoid setOptions(const std::string& options);\n", LEVEL_HOLDER + "\n\tvoid setOptions(const std::string& options);\n"),
        ("\tunsigned int     m_addrLen;\n",
         "\tCVoiceLevel      m_level;\n\tunsigned int     m_addrLen;\n\tstd::string      m_host;\n\tunsigned short   m_port;\n"
         "\tstd::future<std::pair<sockaddr_storage, unsigned int>> m_found;\n"))),
    ("DMRNetwork.cpp", (
        ("#include <cstdio>\n", "#include <chrono>\n#include <cstdio>\n#include <cstring>\n#include <thread>\n"),
        ("m_retryTimer(1000U, 10U),", "m_retryTimer(1000U, 0U, 200U),"),
        ("m_status = STATUS::WAITING_LOGIN;\n\t\t\tm_timeoutTimer.start();\n\t\t\tm_retryTimer.start();\n\t\t}\n\n\t\treturn;",
         "m_status = STATUS::WAITING_LOGIN;\n\t\t\tm_timeoutTimer.start();\n\t\t\tm_retryTimer.start(10U);\n\t\t}\n\n\t\treturn;"),
        ("m_addrLen(0U),\n", "m_addrLen(0U),\nm_host(address),\nm_port(port),\nm_found(),\n"),
        ("\tif (CUDPSocket::lookup(address, port, m_addr, m_addrLen) != 0)\n\t\tm_addrLen = 0U;\n\n", ""),
        ("\t\tLogError(\"%s, Could not lookup the address of the master\", m_name.c_str());\n\t\twriteJSONLinkFailed(m_name, \"lookup\");\n\t\treturn false;\n",
         "\t\tm_retryTimer.start();\n\t\treturn true;\n"),
        ("\tdata.getData(buffer + 20U);\n", "\tdata.getData(buffer + 20U);\n\tm_level.burst(buffer);\n"),
        ("void CDMRNetwork::clock(unsigned int ms)\n{", "void CDMRNetwork::clock(unsigned int ms)\n{" + GATEWAY_LOOKUP))),
    ("Conf.h", (
        ("\tstd::string    m_options;\n", "\tstd::string    m_options;\n\tunsigned int   m_voiceLevel;\n\tunsigned int   m_voiceHelp;\n"),
        ("\tbool         getDMRNetworkDebug(unsigned int index) const;\n", "\tbool         getDMRNetworkDebug(unsigned int index) const;\n\tunsigned int getDMRNetworkVoiceLevel(unsigned int index) const;\n\tunsigned int getDMRNetworkVoiceHelp(unsigned int index) const;\n"))),
    ("Conf.cpp", (
        ("\t\t\t\tlastDmrNet->m_debug = ::atoi(value) == 1;\n",
         "\t\t\t\tlastDmrNet->m_debug = ::atoi(value) == 1;\n\t\t\telse if (::strcmp(key, \"VoiceLevel\") == 0)\n\t\t\t\tlastDmrNet->m_voiceLevel = (unsigned int)::atoi(value);\n\t\t\telse if (::strcmp(key, \"VoiceHelp\") == 0)\n\t\t\t\tlastDmrNet->m_voiceHelp = (unsigned int)::atoi(value);\n"),
        ("\tdmrNetwork.m_debug = false;\n", "\tdmrNetwork.m_debug = false;\n\tdmrNetwork.m_voiceLevel = 0U;\n\tdmrNetwork.m_voiceHelp = 0U;\n"),
        ("bool CConf::getDMRNetworkDebug(unsigned int index) const\n",
         "unsigned int CConf::getDMRNetworkVoiceLevel(unsigned int index) const\n{\n\treturn m_dmrNetworks[index].m_voiceLevel;\n}\n\nunsigned int CConf::getDMRNetworkVoiceHelp(unsigned int index) const\n{\n\treturn m_dmrNetworks[index].m_voiceHelp;\n}\n\nbool CConf::getDMRNetworkDebug(unsigned int index) const\n"))),
    ("DMRGateway.cpp", (
        ("\tstd::string options = m_conf.getDMRNetworkOptions(index);\n",
         "\tm_dmrNetworks[index]->setLevel(m_conf.getDMRNetworkVoiceLevel(index), m_conf.getDMRNetworkVoiceHelp(index));\n\n\tstd::string options = m_conf.getDMRNetworkOptions(index);\n"),
        ("\t\t\tFLCO flco = data.getFLCO();\n\n\t\t\tif ((flco == FLCO::GROUP) && (slotNo == m_xlxSlot) && (dstId == m_xlxTG)) {\n",
         "\t\t\tFLCO flco = data.getFLCO();\n\t\t\tbool leaving = flco == FLCO::GROUP && dstId % 1000000U == 4000U;\n\n"
         "\t\t\tif (leaving && m_extStatus[slotNo].m_status == DMRGW_STATUS::DMRNETWORK)\n\t\t\t\tm_extStatus[slotNo].m_status = DMRGW_STATUS::NONE;\n\n"
         "\t\t\tif ((flco == FLCO::GROUP) && (slotNo == m_xlxSlot) && (dstId == m_xlxTG)) {\n"),
        ("\t\t\t\tif (result == PROCESS_RESULT::UNMATCHED && trace)\n\t\t\t\t\tLogDebug(\"Rule Trace,\\tnot matched so rejected\");\n\t\t\t}\n\t\t}\n",
         "\t\t\t\tif (result == PROCESS_RESULT::UNMATCHED && trace)\n\t\t\t\t\tLogDebug(\"Rule Trace,\\tnot matched so rejected\");\n\t\t\t}\n\n"
         "\t\t\tif (leaving && data.getDataType() == DT_TERMINATOR_WITH_LC && m_extStatus[slotNo].m_status == DMRGW_STATUS::DMRNETWORK) {\n"
         "\t\t\t\tm_extStatus[slotNo].m_status = DMRGW_STATUS::NONE;\n\t\t\t\ttimer[slotNo]->stop();\n\t\t\t}\n\t\t}\n"))),
)
YSF_EDITS = (
    ("YSFGateway.cpp", (
        ("\t\t\tm_linkType = LINK_TYPE::NONE;\n\t\t}\n\n\t\tif (ms < 5U)",
         "\t\t\tm_linkType = LINK_TYPE::NONE;\n\n\t\t\tif (!m_current.empty())\n\t\t\t\treconnectReflector(\"timer\", m_current);\n\t\t}\n\n\t\tif (ms < 5U)"),
        ("\tif (m_ysfNetwork != nullptr) {\n\t\tm_ysfNetwork->clearDestination();\n\t\tdelete m_ysfNetwork;",
         "\tif (m_ysfNetwork != nullptr) {\n\t\tm_ysfNetwork->writeUnlink(3U);\n\t\tm_ysfNetwork->clearDestination();\n\t\tdelete m_ysfNetwork;"))),
)
CALL_REPORT = OrderedDict([
    ("CallReport.h", """#pragma once

#include "DMRLookup.h"
#include "Golay24128.h"
#include "Log.h"
#include "VoiceLevel.h"

#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <deque>
#include <string>

class CCallReport {
public:
	explicit CCallReport(const char* way) : m_way(way) {}

	void names(CDMRLookup* lookup) { m_names = lookup; }

	void caller(const std::string& name)
	{
		if (m_bursts == 0U && now() - m_heardAt > QUIET)
			m_heard.clear();
		if (m_heard.empty() || m_heard.back().frames > 0U)
			m_heard.push_back(SHeard());
		m_heard.back().name.clear();
		for (char c : name) {
			if ((c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '/' || c == '-' || c == '.')
				m_heard.back().name += c;
			else if (!m_heard.back().name.empty())
				break;
		}
	}

	void heard(unsigned int number, unsigned int size, unsigned int length, bool out = false)
	{
		if (m_heard.empty())
			m_heard.push_back(SHeard());
		SHeard& call = m_heard.back();
		call.wrong += wrong();
		call.bits += bits();
		wrong() = bits() = 0U;
		collect(call.work, out);
		m_heardAt = now();
		call.frames++;
		call.length = length;
		unsigned int step = call.frames > 1U ? (number + size - call.last) % size : 1U;
		if (step == size - 1U && size > 8U) {
			if (call.lost > 0U)
				call.lost--;
			return;
		}
		if (step > 1U && step <= size / 2U + 1U)
			call.lost += step - 1U;
		call.last = number;
	}

	void burst(const unsigned char* packet, bool count)
	{
		unsigned int type = packet[15U] & 0x3FU;
		if (type == 0x21U || type == 0x22U)
			finish("");
		if ((type & 0x20U) != 0U)
			return;

		if (count && m_bursts == 0U) {
			work(true) = SWork();
			CVoiceCare::done() = CVoiceCare::SDone();
		}
		m_count = count;
		long long at = now();
		if (m_bursts > 0U && at - m_at > PAUSE) {
			m_pauses++;
			if (at - m_at > m_longest)
				m_longest = at - m_at;
		}
		m_at = at;
		m_bursts++;
		m_source = (packet[5U] << 16) | (packet[6U] << 8) | packet[7U];
		for (unsigned int n = 0U; n < 3U; n++)
			voice(packet + 20U, n * 72U, count);
		if (count)
			heard(type & 0x0FU, 6U, 60U, true);
	}

	void clock()
	{
		if (m_bursts > 0U && now() - m_at > QUIET)
			finish(", broke off");
	}

	static unsigned int& wrong() { static unsigned int number = 0U; return number; }
	static unsigned int& bits() { static unsigned int number = 0U; return number; }

	static void again(bool out) { work(out).again++; }
	static int& lift() { static int number = -1; return number; }
	static unsigned int& help() { static unsigned int number = 0U; return number; }

	static void aside(bool on)
	{
		static unsigned int kept[4U];
		unsigned int* now[4U] = { &wrong(), &bits(), &work(false).again, &work(true).again };
		for (unsigned int n = 0U; n < 4U; n++)
			(on ? kept[n] : *now[n]) = on ? *now[n] : kept[n];
	}

	static void shape(bool out, const float* before, const float* after)
	{
		SWork& now = work(out);
		for (unsigned int n = 0U; n < 4U && now.loud; n++) {
			now.before[n] += before[n];
			now.after[n] += after[n];
		}
		now.shapes += now.loud ? 1U : 0U;
	}

	static void carried(bool out, float power, float change, bool top)
	{
		SWork& now = work(out);
		bool loud = power > 300.0F;
		if (loud) {
			float level = 10.0F * ::log10f(change + 1e-6F);
			now.pieces++;
			now.held += top ? 1U : 0U;
			if (now.loud) {
				now.jumps++;
				now.jump += ::fabsf(level - now.last);
			}
			now.last = level;
		}
		now.loud = loud;
	}

private:
	struct SWork {
		unsigned int pieces = 0U;
		unsigned int held = 0U;
		unsigned int again = 0U;
		unsigned int jumps = 0U;
		float        jump = 0.0F;
		float        last = 0.0F;
		bool         loud = false;
		unsigned int shapes = 0U;
		double       before[4U] = {};
		double       after[4U] = {};
	};

	struct SHeard {
		SWork        work;
		std::string  name;
		unsigned int frames = 0U;
		unsigned int length = 0U;
		unsigned int lost = 0U;
		unsigned int last = 0U;
		unsigned int wrong = 0U;
		unsigned int bits = 0U;
	};

	static const long long PAUSE = 150;
	static const long long QUIET = 1500;

	const char*        m_way;
	CDMRLookup*        m_names = NULL;
	std::deque<SHeard> m_heard;
	long long          m_heardAt = 0;
	long long          m_at = 0;
	long long          m_longest = 0;
	unsigned int       m_pauses = 0U;
	unsigned int       m_bursts = 0U;
	unsigned int       m_source = 0U;
	unsigned int       m_voiced = 0U;
	bool               m_count = false;
	unsigned int       m_pieces = 0U;
	unsigned int       m_levels[50U] = {};
	float              m_gain = 0.0F;
	double             m_power = 0.0;

	static long long now()
	{
		return std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::steady_clock::now().time_since_epoch()).count();
	}

	static SWork& work(bool out) { static SWork works[2U]; return works[out ? 1U : 0U]; }

	static void collect(SWork& call, bool out)
	{
		SWork& now = work(out);
		call.pieces += now.pieces;
		call.held += now.held;
		call.again += now.again;
		call.jumps += now.jumps;
		call.jump += now.jump;
		call.shapes += now.shapes;
		now.pieces = now.held = now.again = now.jumps = now.shapes = 0U;
		now.jump = 0.0F;
		for (unsigned int n = 0U; n < 4U; n++) {
			call.before[n] += now.before[n];
			call.after[n] += now.after[n];
			now.before[n] = now.after[n] = 0.0;
		}
	}

	static unsigned int ones(unsigned int number)
	{
		unsigned int count = 0U;
		for (; number != 0U; number &= number - 1U)
			count++;
		return count;
	}

	void voice(const unsigned char* data, unsigned int start, bool count)
	{
		static const float GAINS[32U] = {
GAIN_ROWS };

		bool bit[72U];
		for (unsigned int n = 0U; n < 72U; n++) {
			unsigned int at = start + (n < 71U ? n * 4U % 71U : 71U);
			if (at >= 108U)
				at += 48U;
			bit[n] = (data[at >> 3] & (0x80U >> (at & 7U))) != 0U;
		}

		unsigned int a = 0U, b = 0U, mask = 0U;
		for (unsigned int n = 0U; n < 24U; n++)
			a = (a << 1) | (bit[n] ? 1U : 0U);
		unsigned int first = CGolay24128::decode24128(a);
		unsigned int noise = first << 4;
		for (unsigned int n = 24U; n < 47U; n++) {
			noise = (noise * 173U + 13849U) & 0xFFFFU;
			mask = (mask << 1) | (noise >> 15);
			b = (b << 1) | (bit[n] ? 1U : 0U);
		}
		b ^= mask;
		unsigned int bad = ones(a ^ CGolay24128::encode24128(first)) + ones(b ^ (CGolay24128::encode23127(CGolay24128::decode23127(b)) >> 1));
		if (count) {
			wrong() += bad;
			bits() += 47U;
		}

		unsigned int tone = ((first >> 8) << 3) | (bit[60U] ? 4U : 0U) | (bit[61U] ? 2U : 0U) | (bit[62U] ? 1U : 0U);
		if (bad > 4U || (tone >= 120U && tone != 124U && tone != 125U))
			return;
		m_gain = GAINS[((first & 0x0FU) << 1) | (bit[59U] ? 1U : 0U)] + 0.5F * m_gain;
		double power = ::pow(2.0, 2.0 * m_gain);
		int step = int((10.0 * ::log10(power) + 25.3) / 2.0);
		m_levels[tone >= 120U || step < 0 ? 0 : step > 49 ? 49 : step]++;
		m_pieces++;
		if (tone < 120U && power > 300.0) {
			m_power += power;
			m_voiced++;
		}
	}

	static int whole(double number) { return int(::lround(number)); }

	static double power(const SWork& work, bool before)
	{
		const double* sums = before ? work.before : work.after;
		return 10.0 * ::log10((sums[0U] + sums[1U] + sums[2U]) / work.shapes + 1e-6) - 89.3;
	}

	static void shift(char* out, const char* name, const double* before, const double* after, unsigned int part, double usual)
	{
		int was = whole(10.0 * ::log10((before[part] + 1.0) / (before[1U] + 1.0)) - usual), now = whole(10.0 * ::log10((after[part] + 1.0) / (after[1U] + 1.0)) - usual);
		::snprintf(out, 50U, ", %s %+d dB (%+d before)", name, now, was);
	}

	double loudness(const SWork& work) const
	{
		return work.shapes > 0U ? power(work, m_count) : 10.0 * ::log10(m_power / m_voiced) - 74.7;
	}

	void details(const SWork& work, const std::string& name) const
	{
		const CVoiceCare::SDone& done = CVoiceCare::done();
		bool helped = m_count && help() != 0U && done.pieces > 0U, automatic = helped && (help() & CVoiceCare::AUTO) != 0U;
		double level = loudness(work), room = work.shapes > 0U ? power(work, !m_count) : helped ? 10.0 * ::log10(done.power / done.pieces) : level + (m_count && lift() > 0 ? lift() : 0);

		char there[40U] = "", bass[50U] = "", treble[50U] = "", buzz[50U] = "", noise[40U] = ", no noise between words", tip[60U] = "", care[80U] = "", held[40U] = "";
		if (helped && done.held > 0U)
			::snprintf(held, sizeof(held), ", loud words held %d%% of the time", whole(100.0 * done.held / done.pieces));
		if (automatic)
			::snprintf(care, sizeof(care), ", automatic %+d dB", whole(done.lift / done.pieces));
		if (work.shapes > 0U || lift() > 0 || helped)
			::snprintf(there, sizeof(there), ", %d dB in the room", whole(room));
		if (work.shapes > 0U) {
			shift(bass, "bass", work.before, work.after, 0U, REF_BASS);
			shift(treble, "treble", work.before, work.after, 2U, REF_TREBLE);
			::snprintf(buzz, sizeof(buzz), ", buzz %d%% (%d%% before)", whole(100.0 * work.after[3U] / work.shapes), whole(100.0 * work.before[3U] / work.shapes));
		}

		unsigned int step = 0U;
		for (unsigned int seen = m_levels[0U]; step < 49U && seen * 10U < m_pieces;)
			seen += m_levels[++step];
		if (step >= 27U)
			::snprintf(noise, sizeof(noise), ", noise %d dB", int(step) * 2 - 114);

		int more = lift() < 0 ? 0 : lift() + 3 * whole((-22.0 - room) / 3.0);
		more = more < 0 ? 0 : more > 9 ? 9 : more;
		int less = more < lift() ? more : lift() - 3;
		if (automatic && level <= -13.0 && done.lift / done.pieces < 12.0)
			tip[0U] = 0;
		else if (!automatic && m_count && room < -27.0 && more > lift() && lift() >= 0 && level >= -32.0)
			::snprintf(tip, sizeof(tip), " Set your voice to +%d dB.", more);
		else if (m_count && room < -27.0)
			::snprintf(tip, sizeof(tip), " Raise the mic gain or speak closer.");
		else if (!automatic && m_count && lift() > 0 && (room > -13.0 || work.held * 5U > work.pieces))
			::snprintf(tip, sizeof(tip), less > 0 ? " Set your voice to +%d dB." : " Set your voice to \\"As it comes\\".", less);
		else if (m_count && (automatic ? level : room) > -13.0)
			::snprintf(tip, sizeof(tip), " Lower the mic gain or speak from further away.");
		LogMessage("Voice %s the room, %s: %d dB%s%s%s%s%s%s%s.%s", m_count ? "to" : "from", name.c_str(), whole(level), there, care, held, bass, treble, buzz, noise, tip);
	}

	void finish(const char* ending)
	{
		if (m_bursts == 0U)
			return;

		SHeard call;
		if (!m_heard.empty()) {
			call = m_heard.front();
			m_heard.pop_front();
		}
		if (call.name.empty() && m_names != NULL)
			call.name = m_names->findCS(m_source);
		if (m_count)
			collect(call.work, true);

		char loss[60U] = "", pauses[60U] = "", errors[40U] = "", loud[40U] = ", only silence", again[30U] = "", jumps[30U] = "", held[30U] = "";
		float seconds = float(m_bursts) * 0.06F;
		if (call.frames > 0U) {
			seconds = float((call.frames + call.lost) * call.length) / 1000.0F;
			::snprintf(loss, sizeof(loss), ", %u voice frames, %u lost", call.frames * call.length / 20U, call.lost * call.length / 20U);
		}
		if (m_pauses > 0U)
			::snprintf(pauses, sizeof(pauses), ", %u pause%s (longest %.2f seconds)", m_pauses, m_pauses == 1U ? "" : "s", float(m_longest) / 1000.0F);
		if (call.bits > 0U)
			::snprintf(errors, sizeof(errors), ", %.1f%% wrong bits", 100.0F * float(call.wrong) / float(call.bits));
		if (m_voiced > 0U) {
			double level = loudness(call.work);
			::snprintf(loud, sizeof(loud), ", loudness %.0f dB%s", level, level > -13.0 ? " (too loud)" : level < -30.0 ? " (quiet)" : "");
		}
		if (call.work.again > 0U)
			::snprintf(again, sizeof(again), ", %u repeated", call.work.again);
		if (call.work.jumps > 0U)
			::snprintf(jumps, sizeof(jumps), ", %.1f dB jumps", call.work.jump / float(call.work.jumps));
		if (call.work.held > 0U)
			::snprintf(held, sizeof(held), ", %.0f%% at the top", 100.0F * float(call.work.held) / float(call.work.pieces));
		LogMessage("%s %s, %.1f seconds%s%s%s%s%s%s%s%s", m_way, call.name.c_str(), seconds, loss, again, pauses, errors, loud, jumps, held, ending);
		if (m_voiced >= 25U)
			details(call.work, call.name);

		m_longest = 0;
		m_pauses = m_bursts = m_voiced = m_pieces = 0U;
		::memset(m_levels, 0, sizeof(m_levels));
		m_gain = 0.0F;
		m_power = 0.0;
	}
};
""".replace("GAIN_ROWS", GAIN_ROWS).replace("REF_BASS", "6.0").replace("REF_TREBLE", "-13.0")),
])
REPACK_TEST = {"VoiceTest.h": """#pragma once

#include "ModeConv.h"
#include "Golay24128.h"

#include <cstdio>
#include <cstdlib>
#include <cstring>

static void testBurst(unsigned char* burst)
{
	::memset(burst, 0, 33U);
	for (unsigned int start = 0U; start < 216U; start += 72U) {
		unsigned int first = ::rand() & 0x0FFFU, second = ::rand() & 0x0FFFU, noise = first << 4, mask = 0U;
		for (unsigned int n = 0U; n < 23U; n++) {
			noise = (noise * 173U + 13849U) & 0xFFFFU;
			mask = (mask << 1) | (noise >> 15);
		}
		unsigned int a = CGolay24128::encode24128(first), b = (CGolay24128::encode23127(second) >> 1) ^ mask, c = ::rand() & 0x1FFFFFFU;
		for (unsigned int n = 0U; n < 72U; n++) {
			unsigned int at = start + (n < 71U ? n * 4U % 71U : 71U);
			if (at >= 108U)
				at += 48U;
			if ((n < 24U ? a >> (23U - n) : n < 47U ? b >> (46U - n) : c >> (71U - n)) & 1U)
				burst[at >> 3] |= 0x80U >> (at & 7U);
		}
	}
}

static void voiceTest(unsigned int (CModeConv::*take)(unsigned char*), void (CModeConv::*give)(unsigned char*))
{
	unsigned char sent[100U][33U], frame[200U], burst[33U];
	unsigned int back = 0U, same = 0U;
	CModeConv conv;
	::srand(1U);
	for (unsigned int n = 0U; n < 100U; n++) {
		testBurst(sent[n]);
		conv.putDMR(sent[n]);
		::memset(frame, 0, sizeof(frame));
		while ((conv.*take)(frame) == TAG_DATA)
			(conv.*give)(frame);
		::memset(burst, 0, sizeof(burst));
		for (; back < 100U && conv.getDMR(burst) == TAG_DATA; back++) {
			same += ::memcmp(burst, sent[back], sizeof(burst)) == 0 ? 1U : 0U;
			::memset(burst, 0, sizeof(burst));
		}
	}
	::printf("same: %u of 100\\n", same);
}
"""}


def call_names(name, lookup="m_dmrlookup"):
    start = "\tLogMessage(\"Starting %s-%%s\", VERSION);\n" % name
    return start, start + "\tm_dmrNetwork->names(%s);\n" % lookup


def test_switch(line):
    other = "\t\t\t} else if (arg.substr(0, 1) == \"-\") {\n"
    return other, "\t\t\t} else if (arg == \"--test\") {\n\t\t\t\t%s\n\t\t\t\treturn 0;\n" % line + other


NEW_CALL = ("\t\t\t\tif((DataType == DT_VOICE_LC_HEADER) && (DataType != m_dmrLastDT)) {\n",
            "\t\t\t\tstatic unsigned int headTo = 0U;\n"
            "\t\t\t\tif((DataType == DT_VOICE_LC_HEADER) && (DataType != m_dmrLastDT || tx_dmrdata.getDstId() != headTo)) {\n"
            "\t\t\t\t\theadTo = tx_dmrdata.getDstId();\n\n")


LEVEL_EDITS = OrderedDict([
    ("Conf.h", (
        ("  bool         getDMRDebug() const;\n", "  bool         getDMRDebug() const;\n  unsigned int getVoiceLevel() const;\n  unsigned int getVoiceHelp() const;\n"),
        ("  bool         m_dmrDebug;\n", "  bool         m_dmrDebug;\n  unsigned int m_voiceLevel;\n  unsigned int m_voiceHelp;\n"))),
    ("Conf.cpp", (
        ("m_dmrDebug(false),\n", "m_dmrDebug(false),\nm_voiceLevel(0U),\nm_voiceHelp(0U),\n"),
        ("\t\t\tm_dmrDebug = ::atoi(value) == 1;\n",
         "\t\t\tm_dmrDebug = ::atoi(value) == 1;\n\t\telse if (::strcmp(key, \"VoiceHelp\") == 0)\n\t\t\tm_voiceHelp = (unsigned int)::atoi(value);\n\t\telse if (::strcmp(key, \"VoiceLevel\") == 0)\n\t\t\tm_voiceLevel = (unsigned int)::atoi(value);\n"),
        ("bool CConf::getDMRDebug() const\n", "unsigned int CConf::getVoiceLevel() const\n{\n\treturn m_voiceLevel;\n}\n\nunsigned int CConf::getVoiceHelp() const\n{\n\treturn m_voiceHelp;\n}\n\nbool CConf::getDMRDebug() const\n"))),
])
LINK_EDITS = (
    ("DMR2YSF.cpp", (
        call_names("DMR2YSF", "m_lookup"),
        NEW_CALL,
        ("int main(int argc, char** argv)\n", "#include \"VoiceTest.h\"\n\nint main(int argc, char** argv)\n"),
        test_switch("voiceTest(&CModeConv::getYSF, &CModeConv::putYSF);"),
        ("\tm_tgUnlink = m_conf.getDMRNetworkTGUnlink();\n",
         "\tm_tgUnlink = m_conf.getDMRNetworkTGUnlink();\n\tm_conv.setLevel(m_conf.getVoiceLevel(), m_conf.getVoiceHelp());\n\tCCallReport::lift() = int(m_conf.getVoiceLevel());\n\tCCallReport::help() = m_conf.getVoiceHelp();\n"),
        ("ysfSrc.c_str(), ysfDst.c_str());\n", "ysfSrc.c_str(), ysfDst.c_str());\n\t\t\t\t\t\t\t\tm_dmrNetwork->caller(ysfSrc);\n"),
        ("\t\t\t\t\t\t\tm_conv.putYSF(buffer + 35U);\n", "\t\t\t\t\t\t\tm_conv.putYSF(buffer + 35U);\n\t\t\t\t\t\t\tm_dmrNetwork->heard(fn, ft + 1U, 100U);\n"),
        ("\t\t\t\t\tm_dmrinfo = false;\n\n\t\t\t\t\tif (m_dstid != m_lastTG)\n\t\t\t\t\t\tbreak;\n",
         "\t\t\t\t\tm_dmrinfo = false;\n\n\t\t\t\t\tif (m_dstid != m_lastTG) {\n\t\t\t\t\t\tm_dmrLastDT = DataType;\n\t\t\t\t\t\tbreak;\n\t\t\t\t\t}\n"),
        ("\tif (id == m_lastTG)\n\t\treturn;\n\n\tif (id == m_tgUnlink)\n\t\tsendYSFDisc();\n",
         "\tif (id == m_tgUnlink) {\n\t\tsendYSFDisc();\n\t\tm_lastTG = 0U;\n\t\treturn;\n\t}\n\n\tif (id == m_lastTG)\n\t\treturn;\n"),
        ("\tLogMessage(\"DMR TG not found in TGList\");\n", "\tsendYSFConn(id);\n"),
        ("\t\tid = m_defsrcid;\n", "\t\tid = m_dstid;\n"))),
    ("MMDVMNetwork.cpp", (
        ("::memcmp(m_buffer, \"RPTPING\", 7U) == 0) {\n",
         "::memcmp(m_buffer, \"RPTPING\", 7U) == 0 && m_configLen == 0U) {\n\t\t\tunsigned char nak[10U];\n\t\t\t::memcpy(nak + 0U, \"MSTNAK\", 6U);\n"
         "\t\t\t::memcpy(nak + 6U, m_buffer + 7U, 4U);\n\t\t\tm_socket.write(nak, 10U, m_rptAddress, m_rptPort);\n"
         "\t\t} else if (::memcmp(m_buffer, \"RPTPING\", 7U) == 0) {\n"),
        ("\tunsigned char seqNo = m_buffer[4U];\n", "\tm_out.burst(m_buffer, true);\n\n\tunsigned char seqNo = m_buffer[4U];\n"),
        ("\tbuffer[54U] = data.getRSSI();\n", "\tbuffer[54U] = data.getRSSI();\n\n\tm_in.burst(buffer, false);\n"),
        ("void CMMDVMNetwork::clock(unsigned int ms)\n{\n", "void CMMDVMNetwork::clock(unsigned int ms)\n{\n\tm_out.clock();\n\tm_in.clock();\n\n"))),
    ("MMDVMNetwork.h", (
        ("#include \"DMRData.h\"\n", "#include \"DMRData.h\"\n#include \"CallReport.h\"\n"),
        ("\tvoid clock(unsigned int ms);\n",
         "\tvoid clock(unsigned int ms);\n\n\tvoid names(CDMRLookup* lookup) { m_out.names(lookup); m_in.names(lookup); }\n\n"
         "\tvoid caller(const std::string& name) { m_in.caller(name); }\n\n\tvoid heard(unsigned int number, unsigned int size, unsigned int length) { m_in.heard(number, size, length); }\n"),
        ("\tunsigned int               m_talkerAliasLen;\n",
         "\tunsigned int               m_talkerAliasLen;\n\tCCallReport                m_out{\"Call out from\"};\n\tCCallReport                m_in{\"Call in from\"};\n"))),
    ("ModeConv.cpp", (
        ("#include \"ModeConv.h\"\n", "#include \"ModeConv.h\"\n#include \"CallReport.h\"\n"),
        ("\t\t\tvch[i] ^= WHITENING_DATA[i];\n",
         "\t\t\tvch[i] ^= WHITENING_DATA[i];\n\n\t\tfor (unsigned int i = 0U; i < 81U; i += 3U) {\n"
         "\t\t\tunsigned int same = (READ_BIT(vch, i) ? 1U : 0U) + (READ_BIT(vch, i + 1U) ? 1U : 0U) + (READ_BIT(vch, i + 2U) ? 1U : 0U);\n"
         "\t\t\tCCallReport::wrong() += same == 1U || same == 2U ? 1U : 0U;\n\t\t}\n\t\tCCallReport::bits() += 81U;\n"),
        ("void CModeConv::putDMRHeader()\n{\n",
         "void CModeConv::putDMRHeader()\n{\n\tm_level.start();\n\tfor (; m_part % 5U != 0U; m_part++) {\n\t\tm_YSF.addData(&TAG_DATA, 1U);\n\t\tm_YSF.addData(YSF_SILENCE, 13U);\n\t\tm_ysfN += 1U;\n\t}\n\tm_part = 0U;\n\n"),
        ("\tunsigned int fill = 5U - (m_ysfN % 5U);\n", "\tunsigned int fill = 5U - (m_part % 5U);\n\tm_part = 0U;\n"),
        ("\t//CUtils::dump(1U, \"VCH V/D type 2:\", ysfFrame, 13U);\n", "\tm_part += 1U;\n"),
        ("\tunsigned int dat_b = b >> 11;\n",
         "\tunsigned int dat_b = b >> 11;\n\n\tunsigned char bits[7U];\n\t::memset(bits, 0, 7U);\n"
         "\tfor (unsigned int i = 0U; i < 49U; i++)\n\t\tWRITE_BIT(bits, i, ((i < 12U ? dat_a >> (11U - i) : i < 24U ? dat_b >> (23U - i) : dat_c >> (48U - i)) & 1U) != 0U);\n"
         "\tm_level.raise(bits, 0U);\n\tdat_a = dat_b = dat_c = 0U;\n"
         "\tfor (unsigned int i = 0U; i < 49U; i++) {\n\t\tunsigned int& to = i < 12U ? dat_a : i < 24U ? dat_b : dat_c;\n\t\tto = (to << 1) | (READ_BIT(bits, i) ? 1U : 0U);\n\t}\n"))),
    *LEVEL_EDITS.items(),
    ("ModeConv.h", (
        LEVEL_INCLUDE,
        ("\tvoid putDMR(unsigned char* bytes);\n", LEVEL_HOLDER + "\tvoid putDMR(unsigned char* bytes);\n"),
        ("\tunsigned int m_ysfN;\n", "\tCVoiceLevel m_level;\n\tunsigned int m_part = 0U;\n\tunsigned int m_ysfN;\n"))),
)
NETWORK_EDITS = LINK_EDITS[1:3]
NXDN_EDITS = (
    ("NXDNGateway.cpp", (
        ("\tCTimer pollTimer(1000U, 5U);\n", "\tCTimer lostTimer(1000U, 60U);\n\n\tCTimer pollTimer(1000U, 5U);\n"),
        ("\t\t\t\tif (m_linkedTo != m_currentTG.m_id) {\n\t\t\t\t\twriteJSONLinking(\"established\", m_currentTG.m_id);\n",
         "\t\t\t\tlostTimer.start();\n\t\t\t\tif (m_linkedTo != m_currentTG.m_id) {\n\t\t\t\t\tLogMessage(\"Linked to reflector %u\", m_currentTG.m_id);\n"
         "\t\t\t\t\twriteJSONLinking(\"established\", m_currentTG.m_id);\n"),
        ("\t\tpollTimer.clock(ms);\n",
         "\t\tlostTimer.clock(ms);\n\t\tif (lostTimer.isRunning() && lostTimer.hasExpired()) {\n\t\t\tif (m_currentTG.isUsed())\n"
         "\t\t\t\tLogWarning(\"No answer from reflector %u\", m_currentTG.m_id);\n\t\t\tm_linkedTo = 0U;\n\t\t\tlostTimer.stop();\n\t\t}\n\n\t\tpollTimer.clock(ms);\n"),
        ("\tLogInfo(\"NXDNGateway is stopping\");\n",
         "\tif (m_currentTG.isUsed() && !m_currentIsStatic) {\n\t\tfor (unsigned int n = 0U; n < 3U; n++)\n\t\t\tm_remoteNetwork->writeUnlink(m_currentTG);\n\t}\n\n"
         "\tLogInfo(\"NXDNGateway is stopping\");\n"))),
)
NXLINK_EDITS = (
    ("DMR2NXDN.cpp", (
        call_names("DMR2NXDN"),
        NEW_CALL,
        ("int main(int argc, char** argv)\n", "#include \"VoiceTest.h\"\n\nint main(int argc, char** argv)\n"),
        test_switch("voiceTest(&CModeConv::getNXDN, &CModeConv::putNXDN);"),
        *((line, line + "\t\t\t\t\t%sm_dmrNetwork->caller(netSrc);\n" % deeper) for line, deeper in (
            ("LogMessage(\"Received NXDN header from %s to %s%s\", netSrc.c_str(), grp ? \"TG \" : \"\", netDst.c_str());\n", ""),
            ("LogMessage(\"Received NXDN late entry from %s to %s%s\", netSrc.c_str(), grp ? \"TG \" : \"\", netDst.c_str());\n", "\t"))),
        ("\t\t\t\t\tm_conv.putNXDN(buffer);\n", "\t\t\t\t\tm_conv.putNXDN(buffer);\n\t\t\t\t\tm_dmrNetwork->heard(3U - (buffer[1U] >> 6), 4U, 80U);\n"),
        ("\t\tdmrID = m_defsrcid;\n", "\t\tdmrID = m_nxdnDst;\n"),
        ("\tm_defaultID = m_conf.getDefaultID();\n", "\tm_defaultID = m_conf.getDefaultID();\n\tm_conv.setLevel(m_conf.getVoiceLevel(), m_conf.getVoiceHelp());\n\tCCallReport::lift() = int(m_conf.getVoiceLevel());\n\tCCallReport::help() = m_conf.getVoiceHelp();\n"))),
    *NETWORK_EDITS,
    *LEVEL_EDITS.items(),
    ("ModeConv.h", (
        LEVEL_INCLUDE,
        ("\tvoid putDMR(unsigned char* data);\n", LEVEL_HOLDER + "\tvoid putDMR(unsigned char* data);\n"),
        ("\tvoid decode(const unsigned char* in, unsigned char* out, unsigned int offset) const;\n",
         "\tvoid decode(const unsigned char* in, unsigned char* out, unsigned int offset);\n\tCVoiceLevel m_level;\n\tunsigned int m_part = 0U;\n"))),
    ("ModeConv.cpp", (
        ("\t\t\tm_NXDN.getData(vch, 9U);\n\t\t\tm_nxdnN -= 1U;\n\t\t\treturn tag[0U];\n",
         "\t\t\tm_NXDN.getData(vch, 9U);\n\t\t\tm_nxdnN -= 1U;\n\t\t\tm_level.start();\n\t\t\treturn tag[0U];\n"),
        ("void CModeConv::decode(const unsigned char* in, unsigned char* out, unsigned int offset) const\n{",
         "void CModeConv::decode(const unsigned char* in, unsigned char* out, unsigned int offset)\n{"),
        ("void CModeConv::putDMRHeader()\n{\n",
         "void CModeConv::putDMRHeader()\n{\n\tfor (; m_part % 4U != 0U; m_part++) {\n\t\tm_NXDN.addData(&TAG_DATA, 1U);\n\t\tm_NXDN.addData(AMBE_SILENCE, 9U);\n\t\tm_nxdnN += 1U;\n\t}\n\tm_part = 0U;\n\n"),
        ("\tunsigned int fill = 4U - (m_nxdnN % 4U);\n", "\tunsigned int fill = 4U - (m_part % 4U);\n\tm_part = 0U;\n"),
        ("\tm_NXDN.addData(&TAG_DATA, 1U);\n\tm_NXDN.addData(data, 9U);\n\t//CUtils::dump(1U, \"NXDN Voice:\", data, 9U);\n\tm_nxdnN += 1U;\n\t\n",
         "\tm_part += 3U;\n\tm_NXDN.addData(&TAG_DATA, 1U);\n\tm_NXDN.addData(data, 9U);\n\tm_nxdnN += 1U;\n\n"),
        ("\t\tunsigned int cPos = i + offset + 24U;\n\t\tWRITE_BIT(out, cPos, c & MASK);\n\t}\n}",
         "\t\tunsigned int cPos = i + offset + 24U;\n\t\tWRITE_BIT(out, cPos, c & MASK);\n\t}\n\n\tm_level.raise(out, offset);\n}"))),
)
P25_EDITS = (
    ("P25Gateway.cpp", (
        ("\tCTimer pollTimer(1000U, 5U);\n", "\tCTimer lostTimer(1000U, 60U);\n\n\tCTimer pollTimer(1000U, 5U);\n"),
        ("\t\t\t\tif (m_linkedTo != m_currentTG.m_id) {\n\t\t\t\t\twriteJSONLinking(\"established\", m_currentTG.m_id);\n",
         "\t\t\t\tlostTimer.start();\n\t\t\t\tif (m_linkedTo != m_currentTG.m_id) {\n\t\t\t\t\tLogMessage(\"Linked to reflector %u\", m_currentTG.m_id);\n"
         "\t\t\t\t\twriteJSONLinking(\"established\", m_currentTG.m_id);\n"),
        ("\t\tpollTimer.clock(ms);\n", NXDN_EDITS[0][1][2][1]),
        ("\tlocalNetwork.close();\n\n\tm_remoteNetwork->close();\n",
         "\tif (m_currentTG.isUsed() && !m_currentIsStatic) {\n\t\tfor (unsigned int n = 0U; n < 3U; n++)\n\t\t\tm_remoteNetwork->unlink(m_currentTG);\n\t}\n\n"
         "\tlocalNetwork.close();\n\n\tm_remoteNetwork->close();\n"))),
)
LINK_CONF = ("Conf.cpp", LEVEL_EDITS["Conf.cpp"] + (("\t::fprintf(stderr, \"CConf key:val:section == %s:%s:%d\\n\", key, value, section);\n", ""),))
EOT_EDIT = ("\t\t\tif(tag[0U] == TAG_EOT){\n\t\t\t\tm_DMR.clear();\n\t\t\t\tm_dmrN = 0;\n\t\t\t}\n", "")
OP25_PATH = "../../op25/op25/gr-op25_repeater/lib"
OP25_LIBS = ("LIBS    = -lm -lpthread\nVOICE   = " + OP25_PATH + "\n"
             "VOICES  = ambe.o mbelib.o p25p2_vf.o rs.o $(patsubst $(VOICE)/imbe_vocoder/%.cc,imbe_%.o,$(wildcard $(VOICE)/imbe_vocoder/*.cc))\n")
OP25_RULES = ("MBEVocoder.o: MBEVocoder.cpp MBEVocoder.h\n\t\t$(CXX) $(CFLAGS) -w -fno-access-control -I$(VOICE) -c -o $@ $<\n\n"
              "imbe_%.o: $(VOICE)/imbe_vocoder/%.cc\n\t\t$(CXX) $(CFLAGS) -w -I$(VOICE) -c -o $@ $<\n\n"
              "%.o: $(VOICE)/%.cc\n\t\t$(CXX) $(CFLAGS) -w -I$(VOICE) -c -o $@ $<\n\n%.o: $(VOICE)/%.c\n\t\t$(CC) -O2 -w -c -o $@ $<\n")
P25LINK_EDITS = (
    ("DMR2P25.cpp", (
        call_names("DMR2P25"),
        NEW_CALL,
        test_switch("MBEVocoder::test();"),
        ("\tbool p25_debug               = m_conf.getP25NetworkDebug();\n",
         "\tbool p25_debug               = m_conf.getP25NetworkDebug();\n\tMBEVocoder::setLevel(m_conf.getVoiceLevel(), m_conf.getVoiceHelp());\n"),
        ("\t::fprintf(stderr, \"%s : %s\\n\", p25_dstAddress.c_str(), p25_localAddress.c_str());\n", ""),
        ("\tunsigned char p25_cnt = 0;\n",
         "\tCTimer callWatchdog(1000U, 0U, 500U);\n\tbool netCall = false;\n\tunsigned int rfSrc = 0U;\n\tunsigned int netSrc = 0U;\n\tunsigned int netDst = 0U;\n\tunsigned int p25_cnt = 0U;\n"),
        ("\t\t\tm_p25Src = m_dmrSrc;\n", "\t\t\tm_p25Src = rfSrc;\n"),
        ("\t\t\t\tif (p25_cnt > 2U) {\n", "\t\t\t\t{\n"),
        ("\t\t\tif (m_p25Frame[0U] != 0xF0U && m_p25Frame[0U] != 0xF1U) {\n",
         "\t\t\tif (m_p25Frame[0U] != 0xF0U && m_p25Frame[0U] != 0xF1U && (m_p25Frame[0U] != 0x80U || netCall)) {\n"),
        ("\t\t\t\tm_conv.putP25(m_p25Frame);\n", "\t\t\t\tif (netCall)\n\t\t\t\t\tm_conv.putP25(m_p25Frame);\n"
         "\t\t\t\tif (m_p25Frame[0U] >= 0x62U && m_p25Frame[0U] <= 0x73U)\n\t\t\t\t\tm_dmrNetwork->heard(m_p25Frame[0U] - 0x62U, 18U, 20U);\n"),
        ("\t\t\t\tif (m_p25Frame[0U] == 0x62U && !m_p25info) {\n",
         "\t\t\t\tcallWatchdog.start();\n\t\t\t\tif (!netCall && m_p25Frame[0U] != 0x80U) {\n\t\t\t\t\tnetCall = true;\n\t\t\t\t\tnetSrc = 0U;\n\t\t\t\t\tm_p25info = false;\n\t\t\t\t\tm_dmrNetwork->caller(\"\");\n"),
        ("\t\t\t\t} else if (m_p25Frame[0U] == 0x65U && !m_p25info) {\n\t\t\t\t\tm_p25Dst  = (m_p25Frame[1U] << 16) & 0xFF0000U;\n"
         "\t\t\t\t\tm_p25Dst |= (m_p25Frame[2U] << 8)  & 0x00FF00U;\n\t\t\t\t\tm_p25Dst |= (m_p25Frame[3U] << 0)  & 0x0000FFU;\n",
         "\t\t\t\t}\n\t\t\t\tif (m_p25Frame[0U] == 0x65U && !m_p25info) {\n\t\t\t\t\tnetDst  = (m_p25Frame[1U] << 16) & 0xFF0000U;\n"
         "\t\t\t\t\tnetDst |= (m_p25Frame[2U] << 8)  & 0x00FF00U;\n\t\t\t\t\tnetDst |= (m_p25Frame[3U] << 0)  & 0x0000FFU;\n"),
        ("\t\t\t\t\tm_p25Src  = (m_p25Frame[1U] << 16) & 0xFF0000U;\n\t\t\t\t\tm_p25Src |= (m_p25Frame[2U] << 8)  & 0x00FF00U;\n"
         "\t\t\t\t\tm_p25Src |= (m_p25Frame[3U] << 0)  & 0x0000FFU;\n\t\t\t\t\tLogMessage(\"Received P25 audio: Src: %d Dst: %d\", m_p25Src, m_p25Dst);\n",
         "\t\t\t\t\tnetSrc  = (m_p25Frame[1U] << 16) & 0xFF0000U;\n\t\t\t\t\tnetSrc |= (m_p25Frame[2U] << 8)  & 0x00FF00U;\n"
         "\t\t\t\t\tnetSrc |= (m_p25Frame[3U] << 0)  & 0x0000FFU;\n\t\t\t\t\tLogMessage(\"Received P25 audio: Src: %u Dst: %u\", netSrc, netDst);\n"),
        ("\t\t\t\t\tLogMessage(\"P25 received end of voice transmission, %.1f seconds\", float(m_p25Frames) / 50.0F);\n",
         "\t\t\t\t\tLogMessage(\"P25 received end of voice transmission, %.1f seconds\", float(m_p25Frames) / 50.0F);\n\t\t\t\t\tcallWatchdog.stop();\n\t\t\t\t\tnetCall = false;\n"),
        ("\t\tif (dmrWatch.elapsed() > DMR_FRAME_PER && m_p25Frames > 4U) {\n",
         "\t\tcallWatchdog.clock(ms);\n\t\tif (callWatchdog.isRunning() && callWatchdog.hasExpired()) {\n"
         "\t\t\tLogMessage(\"P25 call broke off, %.1f seconds\", float(m_p25Frames) / 50.0F);\n\t\t\tcallWatchdog.stop();\n\t\t\tnetCall = false;\n"
         "\t\t\tm_p25info = false;\n\t\t\tm_conv.putP25EOT();\n\t\t}\n\n\t\tif (dmrWatch.elapsed() > DMR_FRAME_PER && (m_p25info || !netCall || m_p25Frames > 20U)) {\n"),
        ("\t\t\tm_dmrSrc = m_p25Src;\n\t\t\tm_dstid = m_p25Dst;\n", "\t\t\tm_dmrSrc = netSrc;\n\t\t\tm_dstid = netDst;\n"),
        ("\t\t\tm_dmrSrc = tx_dmrdata.getSrcId();\n", "\t\t\tm_dmrSrc = tx_dmrdata.getSrcId();\n\t\t\trfSrc = m_dmrSrc;\n"),
        ("\t\tm_dmrNetwork->clock(ms);\n", "\t\tm_dmrNetwork->clock(ms);\n\n\t\tif (ms < 5U)\n\t\t\tCThread::sleep(5U);\n"))),
    *NETWORK_EDITS,
    ("Conf.h", LEVEL_EDITS["Conf.h"]),
    LINK_CONF,
    ("ModeConv.cpp", (EOT_EDIT,)),
    (OP25_PATH + "/imbe_vocoder/qnt_sub.cc", (
        ("\tq_index = shr_r(mult(val, tmp), sub(9, shift));", "\tq_index = shr_r(mult(sub(val, step_size >> 6), tmp), sub(9, shift));"),)),
    ("Makefile", (
        ("LIBS    = -lm -lpthread -limbe_vocoder -lmd380_vocoder\n",
         OP25_LIBS),
        ("DMR2P25:\t$(OBJECTS)\n\t\t$(CXX) $(OBJECTS) $(CFLAGS) $(LIBS) -o DMR2P25  -Xlinker --section-start=.firmware=0x0800C000 -Xlinker  --section-start=.sram=0x20000000\n",
         "DMR2P25:\t$(OBJECTS) $(VOICES)\n\t\t$(CXX) $(OBJECTS) $(VOICES) $(CFLAGS) $(LIBS) -o DMR2P25\n\n" + OP25_RULES))),
)
VOICE_H = """#if !defined(MBEVOCODER_H)
#define MBEVOCODER_H

#include <cstring>
#include <stdint.h>

class MBEVocoder {
public:
	MBEVocoder();
	~MBEVocoder();

	static void setLevel(unsigned int level, unsigned int help);
	static void setTone(bool sent, int bass, int treble);
	static void test();

	void send(uint8_t* out, const uint8_t* ambe);
	void hear(uint8_t* ambe, const uint8_t* in, int part = 0);
MORE
private:
	struct Parts;
	Parts* m_parts;
};

#endif
"""
VOICE_SHARED = """#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <vector>
#include <ambe_encoder.cc>
#include "imbe_vocoder/imbe_vocoder.h"
#include "ambe3600x2400_const.h"
#include "p25p2_vf.h"
MORE#include "MBEVocoder.h"
#include "CallReport.h"
#include "VoiceLevel.h"

static const float BASE_LEVEL = LEVEL;
static const float WANTED = -AIM;
static const float TURN = 6.2831853F;
static const float LOW = 500.0F * TURN / 8000.0F, HIGH = 2000.0F * TURN / 8000.0F;
static const int BITS[9][9] = {
	{ 0, 1, 2, 3, 37, 38, 39, -1 }, { 4, 5, 6, 7, 35, -1 }, { 8, 9, 10, 11, 36, -1 }, { 12, 13, 14, 15, 16, 17, 18, 19, 40 },
	{ 20, 21, 22, 23, 41, 42, 43, -1 }, { 24, 25, 26, 27, 44, -1 }, { 28, 29, 30, 45, -1 }, { 31, 32, 33, 46, -1 }, { 34, 47, 48, -1 } };
static float voiceLevel = BASE_LEVEL;
static unsigned int raised = 0U, helped = 0U;
static float tones[2][2];

static int within(int value, int low, int high)
{
	return value < low ? low : value > high ? high : value;
}

static float sizeAt(const mbe_parms& from, float w)
{
	float where = ::fminf(::fmaxf(w / from.w0, 1.0F), from.L);
	int low = int(where), high = low < from.L ? low + 1 : low;
	return ::expf((1.0F - where + low) * ::logf(from.Ml[low] + 0.01F) + (where - low) * ::logf(from.Ml[high] + 0.01F));
}

struct State {
	State() { mbe_initMbeParms(&cur, &prev, &enhanced); mbe_initErrParms(&errors); }

	mbe_parms cur, prev, enhanced;
	mbe_errs errors;
};

struct Reader : State {
	const mbe_parms& turn(const int* b, bool star, bool lost)
	{
		int bad = star ? mbe_dequantizeAmbe2400Parms(&cur, &prev, &errors, b) : mbe_dequantizeAmbe2250Parms(&cur, &prev, &errors, b);
		if (lost || bad >= 2) {
			CCallReport::again(!star);
			mbe_useLastMbeParms(&cur, &prev);
		}
		mbe_moveMbeParms(&cur, &prev);
		return cur;
	}
};

struct Fit {
	static const int MOST = 24, WIDTH = 16;
	struct Path { float cost, x[MOST]; int b[9]; };

	static float entry(bool star, int k, int n, int i)
	{
		switch (k) {
		case 2: return star ? AmbePlusDg[n] : AmbeDg[n];
		case 3: return star ? AmbePlusPRBA24[n][i] : AmbePRBA24[n][i];
		case 4: return star ? AmbePlusPRBA58[n][i] : AmbePRBA58[n][i];
		case 5: return star ? AmbePlusHOCb5[n][i] : AmbeHOCb5[n][i];
		case 6: return star ? AmbePlusHOCb6[n][i] : AmbeHOCb6[n][i];
		case 7: return star ? AmbePlusHOCb7[n][i] : AmbeHOCb7[n][i];
		default: return star ? AmbePlusHOCb8[n][i] : AmbeHOCb8[n][i];
		}
	}

	Fit(bool toStar, int harmonics) : star(toStar), count(harmonics), all(0)
	{
		const int* sizes = star ? AmbePlusLmprbl[count] : AmbeLmprbl[count];
		for (int s = 0; s < 7; s++) {
			int k = ORDER[s];
			first[k] = all;
			dims[k] = k == 2 ? 1 : k == 3 ? 3 : k == 4 ? 4 : within(sizes[k - 5] - 2, 0, 4);
			for (int i = 0; i < dims[k]; i++, all++) {
				float mean = 0.0F;
				for (int block = 0, l = 1; block < 4; block++) {
					float turn = float(M_PI) * (k == 3 ? i + 1 : i + 4) / 8.0F, one = ::cosf(turn * (2 * block + 0.5F)), two = ::cosf(turn * (2 * block + 1.5F));
					for (int j = 0; j < sizes[block]; j++, l++) {
						float at = float(M_PI) * (j + 0.5F) / sizes[block];
						if (k == 2)
							base[all][l] = 1.0F;
						else if (k < 5)
							base[all][l] = one + two + float(M_SQRT2) * (one - two) * ::cosf(at);
						else
							base[all][l] = k - 5 == block ? 2.0F * ::cosf(at * (i + 2)) : 0.0F;
						mean += base[all][l] / count;
					}
				}
				for (int l = 1; l <= count && k != 2; l++)
					base[all][l] -= mean;
			}
		}
	}

	void find(const float* want, const float* weight, const mbe_parms& prev, int* b) const
	{
		float rest[57], mean = 0.0F, total = 0.0F, loud = 0.0F;
		for (int l = 1; l <= count; l++) {
			float where = float(prev.L) * l / count;
			int at = int(where);
			float low = prev.log2Ml[within(at, 1, prev.L)], high = prev.log2Ml[within(at + 1, 1, prev.L)];
			rest[l] = (star ? 0.8F : 0.65F) * (low + (where - at) * (high - low));
			mean += rest[l] / count;
			total += weight[l];
			loud += ::exp2f(2.0F * want[l]);
		}
		for (int l = 1; l <= count; l++)
			rest[l] = want[l] - rest[l] + mean + 0.5F * (::log2f(float(count)) - prev.gamma);

		float U[MOST][MOST], y[MOST];
		for (int i = 0; i < all; i++) {
			for (int j = i; j <= all; j++) {
				float sum = i == j ? 1e-6F : 0.0F;
				for (int l = 1; l <= count; l++)
					sum += weight[l] * base[i][l] * (j < all ? base[j][l] : rest[l]);
				for (int k = 0; k < i; k++)
					sum -= U[k][i] * (j < all ? U[k][j] : y[k]);
				if (j == i)
					U[i][i] = ::sqrtf(::fmaxf(sum, 1e-9F));
				else
					(j < all ? U[i][j] : y[i]) = sum / U[i][i];
			}
		}

		std::vector<Path> now(1), next;
		::memset(&now[0], 0, sizeof(Path));
		for (int s = 6; s >= 0; s--) {
			int k = ORDER[s], from = first[k], d = dims[k];
			next.clear();
			for (size_t p = 0; p < now.size(); p++) {
				float off[4];
				for (int i = 0; i < d; i++) {
					off[i] = y[from + i];
					for (int j = from + d; j < all; j++)
						off[i] -= U[from + i][j] * now[p].x[j];
				}
				for (int n = 0; n < (d > 0 ? SIZES[star][k] : 1); n += star && k == 8 ? 2 : 1) {
					Path path = now[p];
					path.b[k] = n;
					for (int i = d - 1; i >= 0; i--) {
						path.x[from + i] = entry(star, k, n, i);
						float miss = off[i];
						for (int j = i; j < d; j++)
							miss -= U[from + i][from + j] * path.x[from + j];
						path.cost += miss * miss;
					}
					size_t at = next.size();
					while (at > 0 && next[at - 1].cost > path.cost)
						at--;
					if (at < WIDTH)
						next.insert(next.begin() + at, path);
					if (next.size() > WIDTH)
						next.pop_back();
				}
			}
			now.swap(next);
		}

		float least = 0.0F;
		for (size_t p = 0; p < now.size(); p++) {
			float sum = 0.0F;
			for (int l = 1; l <= count; l++) {
				float is = want[l] - rest[l];
				for (int i = 0; i < all; i++)
					is += base[i][l] * now[p].x[i];
				sum += ::exp2f(2.0F * is);
			}
			float louder = 0.5F * ::log2f(sum / loud), cost = now[p].cost / total + 0.5F * louder * louder;
			if (p == 0 || cost < least) {
				least = cost;
				::memcpy(b + 2, now[p].b + 2, 7U * sizeof(int));
			}
		}
	}

	static const int ORDER[7], SIZES[2][9];
	bool star;
	int count, all, first[9], dims[9];
	float base[MOST][57];
};

const int Fit::ORDER[7] = { 8, 7, 6, 5, 2, 4, 3 };
const int Fit::SIZES[2][9] = { { 0, 0, 32, 512, 128, 32, 16, 16, 8 }, { 0, 0, 64, 512, 128, 16, 16, 16, 16 } };

struct Writer : State {
	explicit Writer(bool toStar) : star(toStar) { ::memset(b, 0, sizeof(b)); }

	float pitchOf(int num) const { return (star ? make_f0(num) : AmbeW0table[num]) * TURN; }

	void turn(const mbe_parms& from)
	{
		float best = 1e9F, least = 0.0F, size[57], want[57], weight[57];
		for (int n = 0; n < 120; n++) {
			float away = ::fabsf(::logf(pitchOf(n) / from.w0));
			if (away < best) {
				best = away;
				b[0] = n;
			}
		}

		int count = int(star ? AmbePlusLtable[b[0] > 3 ? b[0] - 4 : 0] : AmbeLtable[b[0]]);
		float w0 = pitchOf(b[0]), hiss = ::log2f(0.2046F / ::sqrtf(w0));
		for (int l = 1; l <= count; l++) {
			size[l] = sizeAt(from, l * w0);
		}
		for (int n = 0; n < (star ? 16 : 17); n++) {
			float wrong = 0.0F;
			for (int l = 1; l <= count; l++) {
				if (voiced(n, l * w0) != (from.Vl[within(int(l * w0 / from.w0 + 0.5F), 1, from.L)] != 0))
					wrong += size[l] * size[l];
			}
			if (n == 0 || wrong < least) {
				least = wrong;
				b[1] = n;
			}
		}
		for (int l = 1; l <= count; l++) {
			weight[l] = ::powf(size[l], 0.6F);
			want[l] = ::log2f(size[l] * (star ? voiceLevel / BASE_LEVEL : 1.0F) * toned(l * w0) * ::sqrtf(w0 / from.w0)) - (voiced(b[1], l * w0) ? 0.0F : hiss);
		}
		Fit(star, count).find(want, weight, prev, b);

		if (star)
			mbe_dequantizeAmbe2400Parms(&cur, &prev, &errors, b);
		else
			mbe_dequantizeAmbe2250Parms(&cur, &prev, &errors, b);
		mbe_moveMbeParms(&cur, &prev);

		float asked = 0.0F, got = 0.0F;
		for (int l = 1; l <= count; l++) {
			asked += ::exp2f(2.0F * want[l]);
			got += ::exp2f(2.0F * cur.log2Ml[l]);
		}
		CCallReport::carried(star, asked, got / asked, b[2] == Fit::SIZES[star][2] - 1);
	}

	float toned(float w) const
	{
		float low = ::powf(w / LOW, 4.0F), high = ::powf(w / HIGH, 4.0F);
		return ::powf(10.0F, (tones[star][0] / (1.0F + low) + tones[star][1] * high / (1.0F + high)) / 20.0F);
	}

	bool voiced(int n, float w) const
	{
		int at = within(int(16.0F * w / TURN), 0, 7);
		return (star ? AmbePlusVuv[n][at] : AmbeVuv[n][at]) != 0;
	}

	bool star;
	int b[9];
};

"""
VOICE_ENDS = """struct MBEVocoder::Parts {
	Parts() : toDmr(false) {}

	Reader fromDmr;
	Up up;
	Down down, there;
	Writer toDmr;
	CVoiceCare care;
};

MBEVocoder::MBEVocoder() :
m_parts(new Parts)
{
}

MBEVocoder::~MBEVocoder()
{
	delete m_parts;
}

void MBEVocoder::setLevel(unsigned int level, unsigned int help)
{
	raised = level;
	helped = help;
	CVoiceCare::aim() = WANTED;
	CCallReport::lift() = int(level);
	CCallReport::help() = help;
}

void MBEVocoder::setTone(bool sent, int bass, int treble)
{
	tones[sent][0] = float(bass);
	tones[sent][1] = float(treble);
}

static void compare(bool out, const mbe_parms& from, const mbe_parms& to)
{
	float sums[2][4] = {};
	for (int n = 0; n < 2; n++) {
		const mbe_parms& voice = n ? to : from;
		for (int l = 1; l <= voice.L; l++) {
			float power = voice.Ml[l] * voice.Ml[l];
			sums[n][l * voice.w0 < LOW ? 0 : l * voice.w0 < HIGH ? 1 : 2] += power;
			sums[n][3] += voice.Vl[l] ? 1.0F / voice.L : 0.0F;
		}
	}
	CCallReport::shape(out, sums[0], sums[1]);
}

void MBEVocoder::send(uint8_t* out, const uint8_t* ambe)
{
	int b[9];
	for (int k = 0; k < 9; k++) {
		b[k] = 0;
		for (int i = 0; i < 9 && BITS[k][i] >= 0; i++)
			b[k] = (b[k] << 1) | ((ambe[BITS[k][i] >> 3] >> (7 - (BITS[k][i] & 7))) & 1);
	}

	const mbe_parms& from = m_parts->fromDmr.turn(b, false, false);
	m_parts->care.set(raised, helped);
	voiceLevel = BASE_LEVEL * ::powf(10.0F, CVoiceCare::still(m_parts->care.next(from.gamma, b[0] < 120), from.gamma, b[0] == 124 || b[0] == 125) / 20.0F);
	m_parts->up.turn(from, out);
	CCallReport::aside(true);
	const mbe_parms& to = m_parts->there.turn(out, 0);
	CCallReport::aside(false);
	if (b[0] < 120)
		compare(true, from, to);
}

void MBEVocoder::hear(uint8_t* ambe, const uint8_t* in, int part)
{
	const mbe_parms& from = m_parts->down.turn(in, part);
	m_parts->toDmr.turn(from);
	compare(false, from, m_parts->toDmr.cur);

	uint8_t bits[49];
	encode_49bit(bits, m_parts->toDmr.b);
	::memset(ambe, 0, 7U);
	for (int i = 0; i < 49; i++)
		ambe[i >> 3] |= (bits[i] & 1) << (7 - (i & 7));
}

struct Change {
	Change() : loudness(0.0F), pitch(0.0F), tone(0.0F), count(0) {}

	static float loud(const mbe_parms& voice)
	{
		float sum = 1e-6F;
		for (int l = 1; l <= voice.L; l++)
			sum += voice.Ml[l] * voice.Ml[l];
		return 10.0F * ::log10f(sum);
	}

	void add(const mbe_parms& from, const mbe_parms& to)
	{
		float away[16], mean = 0.0F, sum = 0.0F;
		for (int i = 0; i < 16; i++) {
			float w = (300.0F + 200.0F * i) * TURN / 8000.0F;
			away[i] = 20.0F * ::log10f(sizeAt(to, w) / sizeAt(from, w));
			mean += away[i] / 16.0F;
		}
		for (int i = 0; i < 16; i++)
			sum += (away[i] - mean) * (away[i] - mean) / 16.0F;
		loudness += loud(to) - loud(from);
		pitch += 100.0F * (to.w0 / from.w0 - 1.0F);
		tone += ::sqrtf(sum);
		count++;
	}

	void show(const char* way, const float* step) const
	{
		::printf("%s %.0f Hz, %.0f dB, %.0f: loudness %+.1f, pitch %+.1f, tone %.1f\\n", way, step[0], step[1], step[2], loudness / count, pitch / count, tone / count);
	}

	float loudness, pitch, tone;
	int count;
};

void MBEVocoder::test()
{
	static const float STEPS[][3] = {
		{ 120, -48, 0 }, { 120, -36, 0 }, { 120, -24, 0 }, { 120, -15, 0 }, { 80, -20, 0 }, { 170, -20, 0 }, { 230, -20, 0 }, { 300, -20, 0 }, { 380, -20, 0 },
		{ 110, -20, 400 }, { 110, -20, 1000 }, { 110, -20, 2000 }, { 110, -20, 3000 } };

	for (const float* step : STEPS) {
		mbe_parms known;
		::memset(&known, 0, sizeof(known));
		known.w0 = step[0] * TURN / 8000.0F;
		known.L = within(int(3800.0F / step[0]), 9, 56);
		for (int l = 1; l <= known.L; l++) {
			float hertz = l * step[0], level = -6.0F * ::log2f(::fmaxf(hertz, 500.0F) / 500.0F);
			for (int i = 0; i < (step[2] > 0.0F ? 1 : 3); i++) {
				float away = (hertz - (step[2] > 0.0F ? step[2] : 500.0F + 1000.0F * i)) / 200.0F;
				level += 15.0F * ::expf(-0.5F * away * away);
			}
			known.Ml[l] = ::powf(10.0F, level / 20.0F);
			known.Vl[l] = hertz < 2500.0F;
		}
		float more = ::powf(10.0F, (step[1] + 74.7F - Change::loud(known)) / 20.0F);
		for (int l = 1; l <= known.L; l++)
			known.Ml[l] *= more;

		MBEVocoder path;
		Writer voice(false);
		Reader back;
		Change sent, heard;
		for (int n = 0; n < 24; n++) {
			uint8_t room[16];
			voice.turn(known);
			const mbe_parms& from = path.m_parts->fromDmr.turn(voice.b, false, false);
			path.m_parts->up.turn(from, room);
			const mbe_parms& there = path.m_parts->down.turn(room, 0);
			path.m_parts->toDmr.turn(there);
			const mbe_parms& here = back.turn(path.m_parts->toDmr.b, false, false);
			if (n >= 8) {
				sent.add(from, there);
				heard.add(there, here);
			}
		}
		sent.show("sent", step);
		heard.show("heard", step);
	}
}
"""


def voice_files(level, includes, ways, extra="", aim="22.0F"):
    top = VOICE_SHARED.replace("MORE", includes, 1).replace("LEVEL;", level + ";", 1).replace("AIM;", aim + ";", 1)
    return OrderedDict([("MBEVocoder.h", VOICE_H.replace("MORE\n", extra + "\n" if extra else "\n", 1)), ("MBEVocoder.cpp", top + ways + VOICE_ENDS), *VOICE_LEVEL.items()])


P25_VOICE = voice_files("8.0F", """#include "imbe_vocoder/aux_sub.h"
#include "imbe_vocoder/ch_decode.h"
#include "imbe_vocoder/ch_encode.h"
""", """static const int PITCH_LAST = 207;
static const int WORDS[8] = { 12, 12, 12, 12, 11, 11, 11, 7 };

struct Down : State {
	const mbe_parms& turn(const uint8_t* in, int)
	{
		int16_t frame[8];
		for (int w = 0, at = 0; w < 8; w++) {
			frame[w] = 0;
			for (int i = 0; i < WORDS[w]; i++, at++)
				frame[w] = (frame[w] << 1) | ((in[at >> 3] >> (7 - (at & 7))) & 1);
		}

		IMBE_PARAM* p = &voice.my_imbe_param;
		decode_frame_vector(p, frame);
		if (p->b_vec[0] > PITCH_LAST) {
			CCallReport::again(false);
			return cur;
		}
		v_uv_decode(p);
		voice.sa_decode(p);

		cur.w0 = 2.0F * TURN / (p->b_vec[0] + 39.5F);
		cur.L = p->num_harms;
		for (int l = 1; l <= cur.L; l++) {
			cur.Ml[l] = ::exp2f(voice.sa_prev1[l] / 4194304.0F) * 4.0F / BASE_LEVEL;
			cur.Vl[l] = p->v_uv_dsn[l - 1] != 0;
		}
		return cur;
	}

	imbe_vocoder voice;
};

struct Up {
	void turn(const mbe_parms& from, uint8_t* out)
	{
		IMBE_PARAM* p = &voice.my_imbe_param;
		int pitch = within(int(::floorf(2.0F * TURN / from.w0 - 39.0F)), 0, PITCH_LAST);
		float w0 = 2.0F * TURN / (pitch + 39.5F);
		int count = within(int((60647U * unsigned((2 * pitch + 81) >> 3)) >> 16), 9, 56);
		p->b_vec[0] = pitch;
		p->num_harms = count;
		p->num_bands = count <= 36 ? (count + 2) / 3 : 12;

		float size[57], most = 1.0F, asked = 0.0F, got = 0.0F;
		for (int n = 1; n <= count; n++) {
			size[n] = sizeAt(from, n * w0) * voiceLevel;
			most = ::fmaxf(most, size[n]);
			asked += size[n] * size[n];
		}
		int shift = within(int(::floorf(::log2f(32000.0F / most))), -8, 8);
		for (int n = 1; n <= count; n++)
			p->sa[n - 1] = Word16(::fminf(::fmaxf(::ldexpf(size[n], shift), 1.0F), 32000.0F));

		int voiced = 0;
		for (int k = 0; k < p->num_bands; k++) {
			int first = 3 * k + 1, last = k == p->num_bands - 1 ? count : 3 * k + 3;
			float yes = 0.0F, no = 0.0F;
			for (int n = first; n <= last; n++)
				(from.Vl[within(int(n * w0 / from.w0 + 0.5F), 1, from.L)] ? yes : no) += size[n] * size[n];
			voiced = (voiced << 1) | (yes > no);
			for (int n = first; n <= last; n++)
				p->v_uv_dsn[n - 1] = yes > no;
		}
		p->b_vec[1] = voiced;

		voice.set_gain_adjust(float(shift));
		voice.sa_encode(p);
		for (int n = 1; n <= count; n++)
			got += ::exp2f(voice.sa_prev2[n] / 2097152.0F) * 16.0F;
		CCallReport::carried(true, asked / (BASE_LEVEL * BASE_LEVEL), got / asked, p->b_vec[2] == 63);

		int16_t frame[8];
		encode_frame_vector(p, frame);
		::memset(out, 0, 11U);
		for (int w = 0, at = 0; w < 8; w++) {
			for (int i = WORDS[w] - 1; i >= 0; i--, at++)
				out[at >> 3] |= ((frame[w] >> i) & 1) << (7 - (at & 7));
		}
	}

	imbe_vocoder voice;
};

""", """
	void decode_4400(int16_t* pcm, uint8_t* imbe) { ::memcpy(pcm, imbe, 11U); }
	void decode_2450(int16_t* pcm, uint8_t* ambe) { ::memcpy(pcm, ambe, 7U); }
	void encode_4400(int16_t* pcm, uint8_t* imbe) { send(imbe, (const uint8_t*)pcm); }
	void encode_2450(int16_t* pcm, uint8_t* ambe) { hear(ambe, (const uint8_t*)pcm); }
""")
M17_EDITS = (
    ("Reflectors.h", (
        ("\tm_name(),\n", "\tm_name(),\n\tm_host(),\n\tm_port(0U),\n"),
        ("\tstd::string      m_name;\n", "\tstd::string      m_name;\n\tstd::string      m_host;\n\tunsigned int     m_port;\n"))),
    ("Reflectors.cpp", (
        ("\n\t\t\t\tsockaddr_storage addr;\n\t\t\t\tunsigned int addrLen;\n\t\t\t\tif (CUDPSocket::lookup(host, port, addr, addrLen) == 0) {\n",
         "\n\t\t\t\t{\n"),
        ("\n\t\t\t\t\trefl->m_addr    = addr;\n\t\t\t\t\trefl->m_addrLen = addrLen;\n\t\t\t\t\tm_reflectors.push_back(refl);\n\t\t\t\t} else {\n"
         "\t\t\t\t\tLogWarning(\"Unable to resolve the address of %s\", host.c_str());\n",
         "\n\t\t\t\t\trefl->m_host    = host;\n\t\t\t\t\trefl->m_port    = port;\n\t\t\t\t\tm_reflectors.push_back(refl);\n"),
        ("\t\tif (nm == (*it)->m_name)\n\t\t\treturn *it;\n\t}\n\n",
         "\t\tif (nm == (*it)->m_name) {\n\t\t\tstruct addrinfo hints;\n\t\t\t::memset(&hints, 0, sizeof(hints));\n\t\t\thints.ai_family = AF_INET;\n"
         "\t\t\tif (CUDPSocket::lookup((*it)->m_host, (*it)->m_port, (*it)->m_addr, (*it)->m_addrLen, hints) == 0)\n\t\t\t\treturn *it;\n\n"
         "\t\t\tLogWarning(\"Unable to resolve the address of %s\", (*it)->m_host.c_str());\n\t\t\treturn nullptr;\n\t\t}\n\t}\n\n"
         "\tLogWarning(\"Unable to find reflector %s\", name.c_str());\n"))),
    ("M17Network.h", (
        ("\tchar             m_module;\n", "\tchar             m_module;\n\tbool             m_refused;\n"),)),
    ("M17Network.cpp", (
        ("m_module(' '),\n", "m_module(' '),\nm_refused(false),\n"),
        ("\tcall.resize(M17_CALLSIGN_LENGTH - 1U, ' ');\n\tcall += suffix.substr(0U, 1U);\n",
         "\tif (call.find('-') == std::string::npos) {\n\t\tcall.resize(M17_CALLSIGN_LENGTH - 1U, ' ');\n\t\tcall += suffix.substr(0U, 1U);\n\t}\n"),
        ("\tm_module  = module;\n", "\tm_module  = module;\n\tm_refused = false;\n"),
        ("\tif (::memcmp(buffer + 0U, \"NACK\", 4U) == 0) {\n",
         "\tif (::memcmp(buffer + 0U, \"NACK\", 4U) == 0) {\n\t\tif (m_state == M17NET_STATUS::LINKING && !m_refused) {\n\t\t\tm_refused = true;\n"
         "\t\t\tsendDisconnect();\n\t\t\tm_timer.start();\n\t\t\treturn;\n\t\t}\n\n"),
        ("\tif (::memcmp(buffer + 0U, \"DISC\", 4U) == 0) {\n",
         "\tif (::memcmp(buffer + 0U, \"DISC\", 4U) == 0) {\n\t\tif (m_state == M17NET_STATUS::LINKING)\n\t\t\treturn;\n\n\t\tif (m_state == M17NET_STATUS::LINKED) {\n"
         "\t\t\tLogMessage(\"Link lost to reflector %s\", m_name.c_str());\n\t\t\tm_state = M17NET_STATUS::LINKING;\n\t\t\tm_timer.start();\n\t\t\tm_timeout.start();\n\t\t\treturn;\n\t\t}\n\n"))),
    ("M17Gateway.cpp", (
        ("\t\t\t\tLogMessage(\"Linking failed with %s, trying again\", m_reflector.c_str());\n",
         "\t\t\t\tLogMessage(\"Linking failed with %s, trying again\", m_reflector.c_str());\n\t\t\t\t{\n\t\t\t\t\tCM17Reflector* refl = reflectors.find(m_reflector);\n"
         "\t\t\t\t\tif (refl != nullptr) {\n\t\t\t\t\t\tm_addr    = refl->m_addr;\n\t\t\t\t\t\tm_addrLen = refl->m_addrLen;\n\t\t\t\t\t}\n\t\t\t\t}\n"),
        ("\t\t\tcase M17NET_STATUS::FAILED:\n", "\t\t\tcase M17NET_STATUS::LINKING:\n\t\t\t\tm_status = M17_STATUS::LINKING;\n\t\t\t\tbreak;\n\t\t\tcase M17NET_STATUS::FAILED:\n"),
        ("\t\t\t\tlsf.setDest(\"ALL\");\n", "\t\t\t\tlsf.setDest(m_reflector);\n"),
        ("\t\t\tstd::string dst = lsf.getDest();\n",
         "\t\t\tstd::string dst = lsf.getDest();\n\t\t\tbool linked = m_status == M17_STATUS::LINKED || m_status == M17_STATUS::LINKING;\n"
         "\t\t\tbool first  = (buffer[34U] & 0x7FU) == 0x00U && buffer[35U] == 0x00U;\n"),
        ("\t\t\t\t\tm_oldStatus = m_status;\n\t\t\t\t\techo.clear();\n",
         "\t\t\t\t\tif (linked) {\n\t\t\t\t\t\tLogMessage(\"Unlinking from reflector %s triggered by %s\", m_reflector.c_str(), src.c_str());\n\t\t\t\t\t\tm_network->unlink();\n\t\t\t\t\t}\n"
         "\t\t\t\t\tif (m_reflector != dst)\n\t\t\t\t\t\tLogMessage(\"Linked to %s\", dst.c_str());\n\t\t\t\t\tm_reflector = dst;\n\t\t\t\t\tm_oldStatus = M17_STATUS::NOTLINKED;\n\t\t\t\t\techo.clear();\n"),
        ("\t\t\t} else if (dst == \"UNLINK\") {\n",
         "\t\t\t} else if (dst == \"UNLINK\") {\n\t\t\t\tif (m_reflector == \"ECHO\") {\n\t\t\t\t\tLogMessage(\"Unlinking from %s\", m_reflector.c_str());\n\t\t\t\t\tm_reflector.clear();\n"
         "\t\t\t\t\tm_status = m_oldStatus = M17_STATUS::NOTLINKED;\n\t\t\t\t}\n\n"),
        ("\t\t\t\tif (reflector != m_reflector && module >= 'A' && module <= 'Z') {\n",
         "\t\t\t\tif ((reflector != m_reflector || (!linked && first)) && module >= 'A' && module <= 'Z') {\n"),
        ("\t\t\t\t\tCM17Reflector* refl = reflectors.find(reflector);\n\t\t\t\t\tif (refl != nullptr) {\n\t\t\t\t\t\tm_reflector = reflector;\n",
         "\t\t\t\t\tCM17Reflector* refl = reflectors.find(reflector);\n\t\t\t\t\tm_reflector = reflector;\n\t\t\t\t\tif (refl != nullptr) {\n"))),
)
CALL_EDITS = (
        ("#include <cstring>\n", "#include <cstring>\n#include <ctime>\n"),
        ("\n\t\t\t\t\tstd::string netSrc = m_dmrlookup->findCS(m_dmrSrc);\n\t\t\t\t\tstd::string netDst = (netflco == FLCO_GROUP ? \"TG \" : \"\") + m_dmrlookup->findCS(m_dmrDst);\n",
         "\n\t\t\t\t\tstd::string netSrc = m_dmrlookup->findCS(rfSrc);\n\t\t\t\t\tstd::string netDst = (netflco == FLCO_GROUP ? \"TG \" : \"\") + m_dmrlookup->findCS(rfDst);\n"),
        ("\n\t\t\t\t\t\tstd::string netSrc = m_dmrlookup->findCS(m_dmrSrc);\n\t\t\t\t\t\tstd::string netDst = (netflco == FLCO_GROUP ? \"TG \" : \"\") + m_dmrlookup->findCS(m_dmrDst);\n",
         "\n\t\t\t\t\t\tstd::string netSrc = m_dmrlookup->findCS(rfSrc);\n\t\t\t\t\t\tstd::string netDst = (netflco == FLCO_GROUP ? \"TG \" : \"\") + m_dmrlookup->findCS(rfDst);\n"),
        ("\t\t\t\t\ttx_dmrdata.getData(dmr_frame);\n\t\t\t\t\tm_conv.putDMR(dmr_frame);\n",
         "\t\t\t\t\ttx_dmrdata.getData(dmr_frame);\n\t\t\t\t\tif (!m_dmrinfo) {\n\t\t\t\t\t\tLogMessage(\"DMR late entry from %s to TG %u\", m_dmrlookup->findCS(rfSrc).c_str(), rfDst);\n"
         "\t\t\t\t\t\tm_conv.putDMRHeader();\n\t\t\t\t\t\tm_dmrinfo = true;\n\t\t\t\t\t}\n\t\t\t\t\tm_conv.putDMR(dmr_frame);\n"),
        ("\t\t\t\tnetworkWatchdog.clock(ms);\n\t\t\t\tif (networkWatchdog.hasExpired()) {\n", "\t\t\t\tif (false) {\n"),
)
CALL_GONE = """		networkWatchdog.clock(ms);
		if (networkWatchdog.isRunning() && networkWatchdog.hasExpired()) {
			LogMessage("DMR call broke off, %.1f seconds", float(m_dmrFrames) / 16.667F);
			networkWatchdog.stop();
			if (m_dmrinfo)
				m_conv.putDMREOT();
			m_dmrFrames = 0U;
			m_dmrinfo = false;
		}

"""
CALL_ROOM = """			rfSrc = tx_dmrdata.getSrcId();
			if (tx_dmrdata.getDstId() != rfDst || !m_dmrinfo) {
				rfDst = tx_dmrdata.getDstId();
				std::string room = roomOf(rfDst);
				quietCall = room.empty();
				if (!quietCall)
"""
M17_NAMES = """static const std::string ROOM_CHARS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789";

static std::string roomOf(unsigned int id)
{
	if (id == 4000U)
		return "UNLINK";
	if (id == 1U)
		return "ECHO";
	if (id < 10000U || id > 1223055U)
		return "";

	id -= 10000U;
	return std::string("M17-") + ROOM_CHARS[id / 33696U] + ROOM_CHARS[id / 936U % 36U] + ROOM_CHARS[id / 26U % 36U] + ' ' + ROOM_CHARS[id % 26U];
}

static unsigned int numberOf(const std::string& name)
{
	if (name == "ECHO")
		return 1U;
	if (name.size() != 9U || name.compare(0U, 4U, "M17-") != 0 || name[8U] < 'A' || name[8U] > 'Z')
		return 0U;

	unsigned int id = 0U;
	for (unsigned int i = 4U; i < 7U; i++) {
		size_t at = ROOM_CHARS.find(name[i]);
		if (at == std::string::npos)
			return 0U;
		id = id * 36U + at;
	}
	return 10000U + id * 26U + (name[8U] - 'A');
}

static std::string nameOf(const unsigned char* data)
{
	uint8_t cs[10U];
	::memset(cs, 0, 10U);
	::memcpy(cs, data, 6U);
	decode_callsign(cs);
	return std::string((char*)cs);
}

static unsigned int crc17(const unsigned char* in, unsigned int length)
{
	unsigned int crc = 0xFFFFU;
	for (unsigned int i = 0U; i < length; i++) {
		crc ^= in[i] << 8;
		for (unsigned int n = 0U; n < 8U; n++)
			crc = ((crc << 1) ^ ((crc & 0x8000U) ? 0x5935U : 0U)) & 0xFFFFU;
	}
	return crc;
}

"""
M17_CARRY = """		if (m17Watch.elapsed() > M17_FRAME_PER) {
			unsigned int m17FrameType = m_conv.getM17(m_m17Frame);

			if (m17FrameType != TAG_NODATA) {
				if (m17FrameType == TAG_HEADER) {
					m17_cnt = 0U;
					streamid = static_cast<uint16_t>((::rand() & 0xFFFF));
					::memset(m17_dst, 0, 10U);
					::memcpy(m17_dst, m_m17Ref.c_str(), m_m17Ref.size());
					encode_callsign(m17_dst);
				}
				unsigned int number = (m17_cnt & 0x7FFFU) | (m17FrameType == TAG_EOT ? 0x8000U : 0U);
				::memcpy(buffer, "M17 ", 4U);
				::memcpy(buffer + 4U, &streamid, 2U);
				::memcpy(buffer + 6U, m17_dst, 6U);
				::memcpy(buffer + 12U, m17_src, 6U);
				buffer[19U] = 0x05U;
				buffer[34U] = number >> 8;
				buffer[35U] = number & 0xFFU;
				::memcpy(buffer + 36U, m_m17Frame, 16U);
				unsigned int crc = crc17(buffer, 52U);
				buffer[52U] = crc >> 8;
				buffer[53U] = crc & 0xFFU;
				m_m17Network->writeData(buffer, 54U);
				m17_cnt++;
				m17Watch.start();
			}
		}

		while (m_m17Network->readData(m_m17Frame, 54U) > 0U) {
			if (::memcmp(m_m17Frame, "M17 ", 4U) != 0)
				continue;

			unsigned int stream = (m_m17Frame[4U] << 8) | m_m17Frame[5U];
			bool last = (m_m17Frame[34U] & 0x80U) != 0U;
			if (netCall && stream != netStream) {
				LogMessage("M17 call replaced, %.1f seconds", float(m_m17Frames) / 25.0F);
				m_conv.putM17EOT();
				netCall = false;
			}
			if (!netCall && last)
				continue;
			if (!netCall) {
				std::string caller = nameOf(m_m17Frame + 12U);
				unsigned int room = numberOf(nameOf(m_m17Frame + 6U));
				unsigned int id = m_dmrlookup->findID(caller.substr(0U, caller.find_first_of(" -/.")));
				if (room != 0U)
					m_dmrDst = room;
				m_dmrSrc = id != 0U ? id : m_dmrDst;
				LogMessage("Received M17 audio: Src: %s (%u) Dst: %u", caller.c_str(), m_dmrSrc, m_dmrDst);
				m_dmrNetwork->caller(caller);
				netCall = true;
				netStream = stream;
				m_m17Frames = 0U;
				m_conv.putM17Header();
			}
			callWatchdog.start();
			m_m17Frames++;
			m_conv.putM17(m_m17Frame);
			m_dmrNetwork->heard(((m_m17Frame[34U] & 0x7FU) << 8) | m_m17Frame[35U], 0x8000U, 40U);
			if (last) {
				LogMessage("M17 received end of voice transmission, %.1f seconds", float(m_m17Frames) / 25.0F);
				m_conv.putM17EOT();
				netCall = false;
				callWatchdog.stop();
			}
		}

		callWatchdog.clock(ms);
		if (callWatchdog.isRunning() && callWatchdog.hasExpired()) {
			LogMessage("M17 call broke off, %.1f seconds", float(m_m17Frames) / 25.0F);
			callWatchdog.stop();
			netCall = false;
			m_conv.putM17EOT();
		}

""" + CALL_GONE + """#if 0
"""
M17_ROOM = CALL_ROOM + """					m_m17Ref = room;
			}
			if (quietCall)
				continue;

			::memset(m17_src, 0, 10U);
			std::string css = m_dmrlookup->exists(rfSrc) ? m_dmrlookup->findCS(rfSrc) : m_callsign;
			size_t dash = m_callsign.find('-');
			css = dash != std::string::npos && css.substr(0U, dash) == m_callsign.substr(0U, dash) ? m_callsign.substr(0U, 9U) : css.substr(0U, 7U) + " D";
			::memcpy(m17_src, css.c_str(), css.size());
"""
M17_SOUND = """void CModeConv::put(const uint8_t* voice, int part)
{
	uint8_t bits[7U], vch[9U];
	m_mbe->hear(bits, voice, part);
	::memset(vch, 0, 9U);
	encode(bits, vch, 0U);
	m_DMR.addData(&TAG_DATA, 1U);
	m_DMR.addData(vch, 9U);
	m_dmrN += 1U;
}

void CModeConv::putM17(unsigned char* data)
{
	assert(data != NULL);

	bool full = (data[19U] & 0x06U) == 0x04U;
	put(data + 36U, full ? 0 : 1);
	put(data + (full ? 44U : 36U), full ? 0 : 2);
}

#if 0
"""
M17_MAKE = (
    ("LIBS    = -lm -lpthread -lmd380_vocoder -lmbe -limbe_vocoder\n", OP25_LIBS),
    ("mbeenc.o ambe.o MBEVocoder.o", "MBEVocoder.o"),
    ("DMR2M17:\t$(OBJECTS)\n\t\t$(CXX) $(OBJECTS) $(CFLAGS) $(LIBS) -o DMR2M17 -Xlinker --section-start=.firmware=0x0800C000 -Xlinker  --section-start=.sram=0x20000000\n",
     "DMR2M17:\t$(OBJECTS) $(VOICES)\n\t\t$(CXX) $(OBJECTS) $(VOICES) $(CFLAGS) $(LIBS) -o DMR2M17\n\n" + OP25_RULES),
)
M17LINK_EDITS = (
    ("DMR2M17.cpp", (
        call_names("DMR2M17"),
        NEW_CALL,
        test_switch("MBEVocoder::test();"),
        ("int main(int argc, char** argv)\n", M17_NAMES + "int main(int argc, char** argv)\n"),
        ("\tm_m17Ref = m_conf.getM17DstName();\n\tchar module = m_m17Ref.c_str()[m_m17Ref.find(' ')+1];\n", "\t::srand(::time(NULL));\n"),
        ("\tm_conv.setM17GainAdjDb(m_conf.getM17GainAdjDb());\n", "\tMBEVocoder::setLevel(m_conf.getVoiceLevel(), m_conf.getVoiceHelp());\n"),
        ("\tCTimer networkWatchdog(100U, 0U, 1500U);\n",
         "\tCTimer networkWatchdog(1000U, 0U, 1500U);\n\tCTimer callWatchdog(1000U, 0U, 500U);\n\tbool netCall = false;\n\tbool quietCall = false;\n"
         "\tunsigned int netStream = 0U;\n\tunsigned int rfSrc = 0U;\n\tunsigned int rfDst = 0U;\n\tm_dmrDst = 9U;\n"),
        ("\tunsigned short m17_cnt = 0;\n", "\tunsigned int m17_cnt = 0U;\n"),
        ("\tm_m17Network->writeLink(module);\n\t\n", ""),
        ("\t\tif(m17PingWatch.elapsed() > M17_PING_TIMEOUT){\n", M17_CARRY + "\t\tif(m17PingWatch.elapsed() > M17_PING_TIMEOUT){\n"),
        ("\t\tif (dmrWatch.elapsed() > DMR_FRAME_PER) {\n", "#endif\n\t\tif (dmrWatch.elapsed() > DMR_FRAME_PER) {\n"),
        ("\t\t\tm_dmrSrc = tx_dmrdata.getSrcId();\n\t\t\tm_dmrDst = tx_dmrdata.getDstId();\n\t\t\t\n\t\t\tmemset(m17_src, 0, 10);\n"
         "\t\t\tstd::string css = m_dmrlookup->findCS(m_dmrSrc);\n\t\t\tmemcpy(m17_src, css.c_str(), css.size());\n\t\t\tm17_src[css.size()] = ' ';\n"
         "\t\t\tm17_src[css.size()+1] = 'D';\n", M17_ROOM),
        *CALL_EDITS,
        ("\t\tif (pollTimer.isRunning() && pollTimer.hasExpired()) {\n\t\t\tm_m17Network->writePoll();\n\t\t\tpollTimer.start();\n\t\t}\n", ""))),
    *NETWORK_EDITS,
    ("M17Network.cpp", (
        ("//m_socket(localAddress, localPort),\nm_socket(localPort),\n", "m_socket(localAddress, localPort),\n"),)),
    ("Conf.h", LEVEL_EDITS["Conf.h"]),
    LINK_CONF,
    ("ModeConv.h", (
        ("\tvoid putM17(unsigned char* data);\n", "\tvoid putM17(unsigned char* data);\n\tvoid put(const uint8_t* voice, int part);\n"),)),
    ("ModeConv.cpp", (
        ("\tm_M17.addData(&TAG_EOT, 1U);\n",
         "\tif ((m_m17N & 1U) == 0U) {\n\t\tm_M17.addData(&TAG_DATA, 1U);\n\t\tm_M17.addData(quiet, 8U);\n\t\tm_m17N += 1U;\n\t}\n\tm_M17.addData(&TAG_EOT, 1U);\n"),
        ("\t::memset(codec2, 0, sizeof(codec2));\n\t\n\tdecode(data, ambe, 0U);\n\tm_mbe->decode_2450(audio, ambe);\n\tm_c2->codec2_encode(codec2, audio);\n",
         "\t::memset(codec2, 0, sizeof(codec2));\n\n\tdecode(data, ambe, 0U);\n\tm_mbe->send(codec2, ambe);\n"),
        ("\tdecode(v_ambe, ambe, 0U);\n\tm_mbe->decode_2450(audio, ambe);\n\tm_c2->codec2_encode(codec2, audio);\n", "\tdecode(v_ambe, ambe, 0U);\n\tm_mbe->send(codec2, ambe);\n"),
        ("\tdata += 15U;;\n\tdecode(data, ambe, 0U);\n\tm_mbe->decode_2450(audio, ambe);\n\tm_c2->codec2_encode(codec2, audio);\n",
         "\tdata += 15U;\n\tdecode(data, ambe, 0U);\n\tm_mbe->send(codec2, ambe);\n"),
        EOT_EDIT,
        ("void CModeConv::putM17(unsigned char* data)\n", M17_SOUND + "void CModeConv::putM17(unsigned char* data)\n"),
        ("unsigned int CModeConv::getDMR(unsigned char* data)\n", "#endif\n\nunsigned int CModeConv::getDMR(unsigned char* data)\n"),
        ("\t\tfprintf(stderr, \"getM17() m_m17N:tag1:tag2 == %d:%d:%d\\n\", m_m17N, tag[0U], tag[1U]);\n", ""))),
    ("Makefile", M17_MAKE),
)
M17_VOICE = voice_files("7.0F", """#include "codec2/codec2.h"
#include "codec2/lpc.h"
""", """static const float BELOW_1K = 0.85F;
static const float LIFTS[3U] = { 1.8F, 1.3F, BELOW_1K };

struct Up {
	Up() : codec(true), voiced(0) {}

	float shape(const mbe_parms& from, float lift, float* lsp, float& yes, float& no)
	{
		float power[58], R[LPC_ORD + 1] = { 0.0F };
		yes = no = 0.0F;
		for (int n = 1; n <= from.L; n++) {
			power[n] = ::powf(from.Ml[n] * voiceLevel, 2.0F) / (2.0F * FFT_ENC) * (n * from.w0 < TURN / 8.0F ? BELOW_1K : lift) + 1e-9F;
			if (n * from.w0 < TURN / 8.0F)
				(from.Vl[n] ? yes : no) += power[n];
		}
		for (int s = 0; s < FFT_ENC / 2; s++) {
			float angle = (s + 0.5F) * TURN / FFT_ENC, at = angle / from.w0;
			if (at < 0.5F || at > from.L + 0.5F)
				continue;
			at = ::fminf(::fmaxf(at, 1.0F), float(from.L));
			int low = int(at), high = low < from.L ? low + 1 : low;
			float part = ::powf(power[low], 1.0F - at + low) * ::powf(power[high], at - low) * TURN / FFT_ENC / from.w0;
			for (int i = 0; i <= LPC_ORD; i++)
				R[i] += part * ::cosf(i * angle);
		}
		R[0] = R[0] * 1.0001F + 1e-6F;

		float ak[LPC_ORD + 1], energy = 0.0F;
		Clpc().levinson_durbin(R, ak, LPC_ORD);
		for (int i = 0; i <= LPC_ORD; i++) {
			energy += ak[i] * R[i];
			ak[i] *= ::powf(0.994F, float(i));
		}
		if (codec.qt.lpc_to_lsp(ak, LPC_ORD, lsp, 5, 0.01F) != LPC_ORD) {
			for (int i = 0; i < LPC_ORD; i++)
				lsp[i] = i * TURN / 2.0F / LPC_ORD;
		}
		return ::fmaxf(energy, 1e-6F);
	}

	void turn(const mbe_parms& from, uint8_t* out)
	{
		float lsp[LPC_ORD], yes = 0.0F, no = 0.0F, energy = 0.0F;
		int top = (1 << E_BITS) - 1, loud = top;
		for (unsigned int n = 0U; n < 3U && loud == top; n++) {
			energy = shape(from, LIFTS[n], lsp, yes, no);
			loud = codec.qt.encode_energy(energy, E_BITS);
		}

		int now = yes > no, index[LPC_ORD];
		CCallReport::carried(true, (yes + no) * 2.0F * FFT_ENC / (BASE_LEVEL * BASE_LEVEL), codec.qt.decode_energy(loud, E_BITS) / energy, loud == top);

		unsigned int at = 0U;
		::memset(out, 0, 8U);
		codec.qt.pack(out, &at, voiced | now, 1);
		codec.qt.pack(out, &at, now, 1);
		codec.qt.pack(out, &at, codec.qt.encode_Wo(&codec.c2.c2const, from.w0, WO_BITS), WO_BITS);
		codec.qt.pack(out, &at, loud, E_BITS);
		codec.qt.encode_lspds_scalar(index, lsp, LPC_ORD);
		for (int i = 0; i < LPC_ORD; i++)
			codec.qt.pack(out, &at, index[i], codec.qt.lspd_bits(i));
		voiced = now;
	}

	CCodec2 codec;
	int voiced;
};

struct Down : State {
	Down() : codec(true)
	{
		for (int i = 0; i < LPC_ORD; i++)
			last[i] = (i + 1) * TURN / 2.0F / (LPC_ORD + 1);
	}

	const mbe_parms& turn(const uint8_t* in, int part)
	{
		CQuantize& qt = codec.qt;
		CODEC2& state = codec.c2;
		MODEL model;
		::memset(&model, 0, sizeof(model));

		unsigned int at = part == 2 ? 15U : 1U;
		model.voiced = qt.unpack(in, &at, 1);
		model.Wo = qt.decode_Wo(&state.c2const, qt.unpack(in, &at, WO_BITS), WO_BITS);
		model.L = int(TURN / 2.0F / model.Wo);
		float energy = qt.decode_energy(qt.unpack(in, &at, E_BITS), E_BITS);

		int index[LPC_ORD];
		float lsp[LPC_ORD], ak[LPC_ORD + 1], noise;
		std::complex<float> A[FFT_ENC];
		at = part == 0 ? 14U : 28U;
		for (int i = 0; i < LPC_ORD; i++)
			index[i] = qt.unpack(in, &at, part == 0 ? qt.lspd_bits(i) : qt.lsp_bits(i));
		if (part == 0) {
			qt.decode_lspds_scalar(lsp, index, LPC_ORD);
		} else {
			qt.decode_lsps_scalar(lsp, index, LPC_ORD);
			qt.check_lsp_order(lsp, LPC_ORD);
			qt.bw_expand_lsps(lsp, LPC_ORD, 50.0F, 100.0F);
		}
		for (int i = 0; i < LPC_ORD; i++) {
			if (part == 1)
				lsp[i] = 0.5F * (lsp[i] + last[i]);
			else
				last[i] = lsp[i];
		}
		codec.lsp_to_lpc(lsp, ak, LPC_ORD);
		qt.aks_to_M2(&state.fftr_fwd_cfg, ak, LPC_ORD, &model, energy, &noise, 0, state.lpc_pf, state.bass_boost, state.beta, state.gamma, A);
		qt.apply_lpc_correction(&model);

		cur.w0 = ::fmaxf(model.Wo, TURN / 2.0F / 56.5F);
		cur.L = within(int(TURN / 2.0F / cur.w0), 9, 56);
		for (int l = 1; l <= cur.L; l++) {
			cur.Ml[l] = model.A[within(int(l * cur.w0 / model.Wo + 0.5F), 1, model.L)] * ::sqrtf(cur.w0 / model.Wo) * 2.0F / BASE_LEVEL;
			cur.Vl[l] = model.voiced;
		}
		return cur;
	}

	CCodec2 codec;
	float last[LPC_ORD];
};

""", aim="24.0F")
DSTAR_NAMES = """#include <sstream>
#include <vector>

static const char* const KINDS[] = {"XRF", "DCS", "REF"};
static std::vector<std::string> repeaters;

static std::string padded(const std::string& text, unsigned int length)
{
	std::string out = text.substr(0U, length);
	out.resize(length, ' ');
	return out;
}

static void setRepeaters(const std::string& list)
{
	std::stringstream calls(list);
	for (std::string call; std::getline(calls, call, ',');)
		repeaters.push_back(padded(call, 7U));
}

static std::string roomOf(unsigned int id)
{
	if (id == 4000U)
		return "UNLINK";
	if (id == 1U)
		return "ECHO";
	if (id >= 88000U && (id - 88000U) / 26U < repeaters.size()) {
		const std::string& call = repeaters[(id - 88000U) / 26U];
		return call[0U] == ' ' ? "" : call + char('A' + (id - 88000U) % 26U);
	}
	if (id < 10000U || id > 87999U)
		return "";

	id -= 10000U;
	char name[9U];
	::snprintf(name, 9U, "%s%03u %c", KINDS[id / 26000U], id / 26U % 1000U, 'A' + id % 26U);
	return name;
}

static unsigned int numberOf(const std::string& name)
{
	if (name.size() != 8U || name[7U] < 'A' || name[7U] > 'Z')
		return 0U;

	for (unsigned int i = 0U; i < repeaters.size(); i++) {
		if (repeaters[i][0U] != ' ' && name.compare(0U, 7U, repeaters[i]) == 0)
			return 88000U + i * 26U + (name[7U] - 'A');
	}
	if (name[6U] != ' ' || name.find_first_not_of("0123456789", 3U) != 6U)
		return 0U;

	for (unsigned int i = 0U; i < 3U; i++) {
		if (name.compare(0U, 3U, KINDS[i]) == 0)
			return 10000U + i * 26000U + ::atoi(name.c_str() + 3U) * 26U + (name[7U] - 'A');
	}
	return 0U;
}

"""
DSTAR_CARRY = """		while (starIdle || dstarWatch.elapsed() >= starSent * DStar_FRAME_PER) {
			unsigned int type = m_conv.getDStar(m_dstarFrame);
			if (type == TAG_NODATA) {
				starIdle = true;
				break;
			}
			if (type == TAG_HEADER) {
				std::string your = "       U";
				if (m_dstarRef == "ECHO") {
					m_dstarNetwork->writeHeader(repeater, gateway, your, caller, "DMR ");
					m_dstarNetwork->writeData(NULL, true);
					your = "       E";
				} else if (m_dstarRef != "UNLINK") {
					your = m_dstarRef.substr(0U, 6U) + m_dstarRef[7U] + "L";
				}
				linked = numberOf(m_dstarRef);
				m_dstarNetwork->writeHeader(repeater, gateway, your, caller, "DMR ");
				continue;
			}
			if (starIdle) {
				dstarWatch.start();
				starSent = 0U;
				starIdle = false;
			}
			m_dstarNetwork->writeData(m_dstarFrame, type == TAG_EOT);
			starSent++;
		}

		unsigned int length;
		while ((length = m_dstarNetwork->readData(m_dstarFrame, 100U)) > 0U) {
			if (length < 21U || ::memcmp(m_dstarFrame, "DSRP", 4U) != 0)
				continue;

			unsigned int id = (m_dstarFrame[5U] << 8) | m_dstarFrame[6U];
			if (m_dstarFrame[4U] == 0x00U && length >= 34U) {
				unsigned int status = m_dstarFrame[25U];
				std::string name((char*)m_dstarFrame + 26U, 8U);
				linked = status >= 7U && status <= 10U ? numberOf(name) : 0U;
				name = linked != 0U ? "Linked to " + name : status >= 2U && status <= 5U ? "Linking to " + name : "Not linked";
				if (name != state)
					LogMessage("%s", name.c_str());
				state = name;
			} else if (m_dstarFrame[4U] == 0x20U && length >= 49U) {
				if (netCall && id == netId)
					continue;
				if (netCall) {
					LogMessage("D-Star call replaced, %.1f seconds", float(m_dstarFrames) / 50.0F);
					m_conv.putDStarEOT();
				}
				std::string from((char*)m_dstarFrame + 35U, 8U);
				unsigned int number = m_dmrlookup->findID(from.substr(0U, from.find_first_of(" -/.")));
				if (::memcmp(m_dstarFrame + 43U, "ECHO", 4U) == 0)
					m_dmrDst = 1U;
				else if (linked != 0U)
					m_dmrDst = linked;
				m_dmrSrc = number != 0U ? number : m_dmrDst;
				LogMessage("Received D-Star audio: Src: %s (%u) Dst: %u", from.c_str(), m_dmrSrc, m_dmrDst);
				m_dmrNetwork->caller(from);
				netCall = true;
				netId = id;
				m_dstarFrames = 0U;
				m_conv.putDStarHeader();
				callWatchdog.start();
			} else if (m_dstarFrame[4U] == 0x21U && netCall && id == netId) {
				callWatchdog.start();
				if ((m_dstarFrame[7U] & 0x40U) == 0U) {
					m_dstarFrames++;
					m_conv.putDStar(m_dstarFrame + 9U);
					m_dmrNetwork->heard(m_dstarFrame[7U] & 0x1FU, 21U, 20U);
				} else {
					LogMessage("D-Star received end of voice transmission, %.1f seconds", float(m_dstarFrames) / 50.0F);
					m_conv.putDStarEOT();
					netCall = false;
					callWatchdog.stop();
				}
			}
		}

		callWatchdog.clock(ms);
		if (callWatchdog.isRunning() && callWatchdog.hasExpired()) {
			LogMessage("D-Star call broke off, %.1f seconds", float(m_dstarFrames) / 50.0F);
			callWatchdog.stop();
			netCall = false;
			m_conv.putDStarEOT();
		}

"""
DSTAR_SOUND = """void CModeConv::addDStar(unsigned char tag, const unsigned char* data)
{
	m_DStar.addData(&tag, 1U);
	m_DStar.addData(data, 9U);
	m_dstarN += 1U;
}

void CModeConv::addDMR(unsigned char tag, const unsigned char* data)
{
	m_DMR.addData(&tag, 1U);
	m_DMR.addData(data, 9U);
	m_dmrN += 1U;
}

void CModeConv::putDMRHeader()
{
	addDStar(TAG_HEADER, AMBE_SILENCE);
}

void CModeConv::putDMREOT()
{
	addDStar(TAG_EOT, AMBE_SILENCE);
}

void CModeConv::putDMR(unsigned char* data)
{
	assert(data != NULL);

	unsigned char middle[9U];
	::memcpy(middle, data + 9U, 4U);
	middle[4U] = (data[13U] & 0xF0U) | (data[19U] & 0x0FU);
	::memcpy(middle + 5U, data + 20U, 4U);

	const unsigned char* parts[] = {data, middle, data + 24U};
	for (unsigned int i = 0U; i < 3U; i++) {
		unsigned char ambe[9U], star[9U];
		::memset(ambe, 0, 9U);
		decode(parts[i], ambe, 0U);
		m_mbe->send(star, ambe);
		addDStar(TAG_DATA, star);
	}
}

void CModeConv::putDStarHeader()
{
	addDMR(TAG_HEADER, AMBE_SILENCE);
	m_voices = 0U;
}

void CModeConv::putDStarEOT()
{
	for (; m_voices % 3U != 0U; m_voices++)
		addDMR(TAG_DATA, AMBE_SILENCE);
	addDMR(TAG_EOT, AMBE_SILENCE);
}

void CModeConv::putDStar(unsigned char* data)
{
	assert(data != NULL);

	unsigned char ambe[9U], vch[9U];
	::memset(vch, 0, 9U);
	m_mbe->hear(ambe, data);
	encode(ambe, vch, 0U);
	addDMR(TAG_DATA, vch);
	m_voices++;
}

unsigned int CModeConv::getDStar(unsigned char* data)
{
	unsigned char tag = TAG_NODATA;

	if (m_dstarN >= 1U) {
		m_DStar.getData(&tag, 1U);
		m_DStar.getData(data, 9U);
		m_dstarN -= 1U;
	}
	return tag;
}

"""
DSTAR_SWAP = (("DMR2M17", "DMR2DSTAR"), ("M172DMR", "DSTAR2DMR"), ("m17", "dstar"), ("M17", "DStar"))


def swap_names(text, swap):
    for old, new in swap:
        text = text.replace(old, new)
    return text


STAR_TONES = (
    ("  unsigned int getVoiceLevel() const;\n", "  unsigned int getVoiceLevel() const;\n  int          getVoiceTone(unsigned int n) const;\n"),
    ("  unsigned int m_voiceLevel;\n", "  unsigned int m_voiceLevel;\n  int          m_voiceTone[4U];\n"),
    ("m_voiceLevel(0U),\n", "m_voiceLevel(0U),\nm_voiceTone(),\n"),
    ("\t\t\tm_voiceLevel = (unsigned int)::atoi(value);\n", "\t\t\tm_voiceLevel = (unsigned int)::atoi(value);\n" + "".join(
        "\t\telse if (::strcmp(key, \"%s\") == 0)\n\t\t\tm_voiceTone[%dU] = ::atoi(value);\n" % (key, n) for n, key in enumerate(TONES.values()))),
    ("unsigned int CConf::getVoiceLevel() const\n", "int CConf::getVoiceTone(unsigned int n) const\n{\n\treturn m_voiceTone[n];\n}\n\nunsigned int CConf::getVoiceLevel() const\n"),
)
STAR_PITCH = ("-4.311767578125 - (2.1336e-2 * ((float)b0+0.5))", "-4.23398 - 2.20417e-2 * (float)b0")
DSTARLINK_EDITS = (
    ("DMR2M17.cpp", (
        call_names("DMR2DSTAR"),
        NEW_CALL,
        test_switch("MBEVocoder::test();"),
        *CALL_EDITS,
        ("#define DStar_FRAME_PER       35U\n", "#define DStar_FRAME_PER       20U\n"),
        ("int main(int argc, char** argv)\n", DSTAR_NAMES + "int main(int argc, char** argv)\n"),
        ("\tm_dstarRef = m_conf.getDStarDstName();\n\tchar module = m_dstarRef.c_str()[m_dstarRef.find(' ')+1];\n", "\t::srand(::time(NULL));\n\tsetRepeaters(m_conf.getDStarGainAdjDb());\n"),
        ("\tm_conv.setDStarGainAdjDb(m_conf.getDStarGainAdjDb());\n", "\tMBEVocoder::setLevel(m_conf.getVoiceLevel(), m_conf.getVoiceHelp());\n\tMBEVocoder::setTone(false, m_conf.getVoiceTone(0U), m_conf.getVoiceTone(1U));\n\tMBEVocoder::setTone(true, m_conf.getVoiceTone(2U), m_conf.getVoiceTone(3U));\n"),
        ("\tuint16_t streamid = 0;\n\tunsigned char dstar_src[10];\n\tunsigned char dstar_dst[10];\n\t\n\tmemcpy(dstar_src, m_callsign.c_str(), 9);\n\tdstar_src[9] = 0x00;\n"
         "\tencode_callsign(dstar_src);\n\t\n",
         ""),
        ("dstar_dstPort, dstar_src, dstar_debug", "dstar_dstPort, dstar_debug"),
        ("\tCTimer networkWatchdog(100U, 0U, 1500U);\n\tCTimer pollTimer(1000U, 8U);\n",
         "\tCTimer networkWatchdog(1000U, 0U, 1500U);\n\tCTimer callWatchdog(1000U, 0U, 500U);\n\tbool netCall = false;\n\tbool quietCall = false;\n"
         "\tunsigned int netId = 0U;\n\tunsigned int rfSrc = 0U;\n\tunsigned int rfDst = 0U;\n\tunsigned int linked = 0U;\n\tunsigned int starSent = 0U;\n"
         "\tbool starIdle = true;\n\tstd::string caller = padded(m_callsign, 8U);\n\tconst std::string repeater = padded(m_callsign, 7U) + m_conf.getDStarDstName();\n"
         "\tconst std::string gateway = padded(m_callsign, 7U) + \"G\";\n\tm_dmrDst = 9U;\n\tstd::string state;\n\tCTimer pollTimer(1000U, 60U);\n"),
        ("\tunsigned short dstar_cnt = 0;\n", ""),
        ("\tm_dstarNetwork->writeLink(module);\n\t\n", "\tm_dstarNetwork->writePoll(\"linux_mmdvm\");\n\n"),
        ("\t\tif(dstarPingWatch.elapsed() > DStar_PING_TIMEOUT){\n", DSTAR_CARRY + CALL_GONE + "#if 0\n\t\tif(dstarPingWatch.elapsed() > DStar_PING_TIMEOUT){\n"),
        ("\t\tif (dmrWatch.elapsed() > DMR_FRAME_PER) {\n", "#endif\n\t\tif (dmrWatch.elapsed() > DMR_FRAME_PER) {\n"),
        ("\t\t\tm_dmrSrc = tx_dmrdata.getSrcId();\n\t\t\tm_dmrDst = tx_dmrdata.getDstId();\n\t\t\t\n\t\t\tmemset(dstar_src, 0, 10);\n"
         "\t\t\tstd::string css = m_dmrlookup->findCS(m_dmrSrc);\n\t\t\tmemcpy(dstar_src, css.c_str(), css.size());\n\t\t\tdstar_src[css.size()] = ' ';\n"
         "\t\t\tdstar_src[css.size()+1] = 'D';\n\t\t\tencode_callsign(dstar_src);\n",
         CALL_ROOM + "\t\t\t\t\tm_dstarRef = room;\n\t\t\t}\n\t\t\tif (quietCall)\n\t\t\t\tcontinue;\n\n"
         "\t\t\tcaller = padded(m_dmrlookup->exists(rfSrc) ? m_dmrlookup->findCS(rfSrc) : m_callsign, 8U);\n"),
        ("m_dstarNetwork->writePoll();\n", "m_dstarNetwork->writePoll(\"linux_mmdvm\");\n"))),
    ("DMR2M17.h", ()),
    *NETWORK_EDITS,
    ("Conf.h", tuple((old, swap_names(new, STAR_TONES)) for old, new in LEVEL_EDITS["Conf.h"])),
    ("Conf.cpp", tuple((old, swap_names(new, STAR_TONES)) for old, new in LINK_CONF[1]) + (
        ("\"[DStar Network]\", 13U)", "\"[D-Star Network]\", 16U)"),
        ("\"GainAdjustdB\"", "\"Repeaters\""),
        ("\"DstName\"", "\"Module\""),
        ("\"DstAddress\"", "\"GatewayAddress\""),
        ("\"DstPort\"", "\"GatewayPort\""))),
    ("ModeConv.h", (
        ("#include \"codec2/codec2.h\"\n", "#include <cmath>\n#include <string>\n"),
        ("\tCCodec2 *m_c2;\n",
         "\tunsigned int m_voices;\n\tvoid addDStar(unsigned char tag, const unsigned char* data);\n\tvoid addDMR(unsigned char tag, const unsigned char* data);\n"))),
    ("ModeConv.cpp", (
        ("m_dstarGainMultiplier(1),\nm_dstarAttenuate(false)\n", "m_voices(0U),\nm_dstarGainMultiplier(1),\nm_dstarAttenuate(false)\n"),
        ("\tm_c2 = new CCodec2(true);\n", ""),
        ("unsigned int CModeConv::getDStar(unsigned char* data)\n", "#if 0\nunsigned int CModeConv::getDStar(unsigned char* data)\n"),
        ("void CModeConv::putDMRHeader()\n", DSTAR_SOUND + "#if 0\nvoid CModeConv::putDMRHeader()\n"),
        ("unsigned int CModeConv::getDMR(unsigned char* data)\n", "#endif\n\nunsigned int CModeConv::getDMR(unsigned char* data)\n"),
        EOT_EDIT,
        ("void CModeConv::decode(const unsigned char* in, unsigned char* out, unsigned int offset) const\n",
         "#endif\n\nvoid CModeConv::decode(const unsigned char* in, unsigned char* out, unsigned int offset) const\n"))),
    ("Makefile", (*(tuple(swap_names(text, DSTAR_SWAP) for text in pair) for pair in M17_MAKE), (" codec2/codebooks.o codec2/kiss_fft.o \\\n\t\t\tcodec2/lpc.o codec2/nlp.o codec2/pack.o codec2/qbase.o codec2/quantise.o codec2/codec2.o", ""))),
    (OP25_PATH + "/ambe.c", (
        STAR_PITCH,
        ("AmbePlusLtable[b0]", "AmbePlusLtable[b0 > 3 ? b0 - 4 : 0]"),
        *(("%s ((float) 0.65 " % part, "%s ((dstar ? 0.8F : 0.65F) " % part) for part in ("c1 =", "c2 =")),
        ("Sum43 = (((float) 0.65 ", "Sum43 = (((dstar ? 0.8F : 0.65F) "))),
    (OP25_PATH + "/ambe_encoder.cc", (STAR_PITCH,)),
)
DSTAR_VOICE = OrderedDict([
    ("DStarNetwork.h", """#ifndef	DStarNetwork_H
#define	DStarNetwork_H

#include "UDPSocket.h"

#include <cstdint>
#include <string>

class CDStarNetwork {
public:
	CDStarNetwork(const std::string& localAddress, unsigned int localPort, const std::string& gatewayAddress, unsigned int gatewayPort, bool debug);
	~CDStarNetwork();

	bool open();
	bool writePoll(const std::string& text);
	bool writeHeader(const std::string& repeater, const std::string& gateway, const std::string& your, const std::string& my1, const std::string& my2);
	bool writeData(const unsigned char* voice, bool end);
	unsigned int readData(unsigned char* data, unsigned int length);
	void close();
private:
	in_addr      m_address;
	unsigned int m_port;
	CUDPSocket   m_socket;
	bool         m_debug;
	uint16_t     m_id;
	unsigned char m_seq;
	unsigned char m_text[24U];
	bool write(const unsigned char* data, unsigned int length);
};

#endif
"""),
    ("DStarNetwork.cpp", """#include "DStarNetwork.h"
#include "Defines.h"
#include "Utils.h"
#include "Log.h"

#include <cassert>
#include <cstdlib>
#include <cstring>

static const unsigned char NULL_VOICE[] = {0x9EU, 0x8DU, 0x32U, 0x88U, 0x26U, 0x1AU, 0x3FU, 0x61U, 0xE8U};
static const unsigned char SYNC[] = {0x55U, 0x2DU, 0x16U};
static const unsigned char MIX[] = {0x70U, 0x4FU, 0x93U};

CDStarNetwork::CDStarNetwork(const std::string& localAddress, unsigned int localPort, const std::string& gatewayAddress, unsigned int gatewayPort, bool debug) :
m_address(),
m_port(gatewayPort),
m_socket(localAddress, localPort),
m_debug(debug),
m_id(0U),
m_seq(0U)
{
	m_address = CUDPSocket::lookup(gatewayAddress);
	::memcpy(m_text, "\\x40""via D\\x41""MR   \\x42""     \\x43""     ", 24U);
}

CDStarNetwork::~CDStarNetwork()
{
}

bool CDStarNetwork::open()
{
	LogInfo("Opening D-Star network connection");

	return m_socket.open();
}

bool CDStarNetwork::write(const unsigned char* data, unsigned int length)
{
	if (m_debug)
		CUtils::dump(1U, "D-Star Network Data Sent", data, length);

	return m_socket.write(data, length, m_address, m_port);
}

bool CDStarNetwork::writePoll(const std::string& text)
{
	return write((const unsigned char*)("DSRP\\x0A" + text).c_str(), text.size() + 6U);
}

bool CDStarNetwork::writeHeader(const std::string& repeater, const std::string& gateway, const std::string& your, const std::string& my1, const std::string& my2)
{
	unsigned char data[49U];
	::memset(data, 0, 49U);
	::memcpy(data, "DSRP\\x20", 5U);

	m_id = uint16_t(::rand() % 65535 + 1);
	m_seq = 0U;
	data[5U] = m_id >> 8;
	data[6U] = m_id & 0xFFU;

	std::string calls = gateway + repeater + your + my1 + my2;
	assert(calls.size() == 36U);
	::memcpy(data + 11U, calls.c_str(), 36U);

	unsigned int crc = 0xFFFFU;
	for (unsigned int i = 8U; i < 47U; i++) {
		crc ^= data[i];
		for (unsigned int n = 0U; n < 8U; n++)
			crc = (crc >> 1) ^ ((crc & 1U) ? 0x8408U : 0U);
	}
	crc = ~crc;
	data[47U] = crc & 0xFFU;
	data[48U] = (crc >> 8) & 0xFFU;

	write(data, 49U);
	return write(data, 49U);
}

bool CDStarNetwork::writeData(const unsigned char* voice, bool end)
{
	unsigned char data[21U];
	::memset(data, 0, 21U);
	::memcpy(data, "DSRP\\x21", 5U);
	data[5U] = m_id >> 8;
	data[6U] = m_id & 0xFFU;
	data[7U] = m_seq | (end ? 0x40U : 0x00U);
	::memcpy(data + 9U, end ? NULL_VOICE : voice, 9U);

	for (unsigned int i = 0U; i < 3U; i++) {
		if (end)
			data[18U + i] = 0x55U;
		else if (m_seq == 0U)
			data[18U + i] = SYNC[i];
		else
			data[18U + i] = (m_seq <= 8U ? m_text[(m_seq - 1U) * 3U + i] : 0x66U) ^ MIX[i];
	}

	m_seq = (m_seq + 1U) % 21U;

	return write(data, 21U);
}

unsigned int CDStarNetwork::readData(unsigned char* data, unsigned int length)
{
	assert(data != NULL);
	assert(length > 0U);

	in_addr address;
	unsigned int port;
	int len = m_socket.read(data, length, address, port);
	if (len <= 0)
		return 0U;

	if (m_address.s_addr != address.s_addr || port != m_port) {
		LogMessage("D-Star packet received from an invalid source, %08X != %08X and/or %u != %u", m_address.s_addr, address.s_addr, m_port, port);
		return 0U;
	}

	if (m_debug)
		CUtils::dump(1U, "D-Star Network Data Received", data, len);

	return len;
}

void CDStarNetwork::close()
{
	m_socket.close();

	LogInfo("Closing D-Star network connection");
}
"""),
    *voice_files("8.0F", "", """struct Up {
	Up() : voice(true) {}

	void turn(const mbe_parms& from, uint8_t* out)
	{
		voice.turn(from);

		int b[9];
		uint8_t bits[72];
		::memcpy(b, voice.b, sizeof(b));
		b[8] >>= 1;
		frame.encode_dstar(bits, b, false);
		::memset(out, 0, 9U);
		for (int i = 0; i < 72; i++)
			out[i >> 3] |= (bits[i] & 1) << (i & 7);
	}

	Writer voice;
	p25p2_vf frame;
};

struct Down {
	const mbe_parms& turn(const uint8_t* in, int)
	{
		int b[9];
		uint8_t bits[72];
		for (int i = 0; i < 72; i++)
			bits[i] = (in[i >> 3] >> (i & 7)) & 1;

		unsigned int wrong = frame.decode_dstar(bits, b, false);
		CCallReport::wrong() += wrong;
		CCallReport::bits() += 48U;
		b[8] <<= 1;
		return voice.turn(b, true, wrong > 6U);
	}

	Reader voice;
	p25p2_vf frame;
};

""").items(),
])
BOOST_SMALL = """#pragma once

#include <algorithm>
#include <cassert>
#include <cctype>
#include <cstring>
#include <deque>
#include <functional>
#include <iterator>
#include <string>
#include <vector>

namespace boost {

inline bool isBlank(char c)
{
	return ::isspace((unsigned char)c) != 0;
}

template <typename T> std::string trim_left_copy_if(const std::string& text, T cut)
{
	return std::string(std::find_if_not(text.begin(), text.end(), cut), text.end());
}

template <typename T> void trim_if(std::string& text, T cut)
{
	text.erase(std::find_if_not(text.rbegin(), text.rend(), cut).base(), text.end());
	text = trim_left_copy_if(text, cut);
}

inline void trim(std::string& text)
{
	trim_if(text, isBlank);
}

inline std::string trim_copy(std::string text)
{
	trim(text);
	return text;
}

inline void to_upper(std::string& text)
{
	std::transform(text.begin(), text.end(), text.begin(), [](unsigned char c) { return (char)::toupper(c); });
}

inline std::string to_upper_copy(std::string text)
{
	to_upper(text);
	return text;
}

inline bool starts_with(const std::string& text, const std::string& start)
{
	return text.compare(0U, start.size(), start) == 0;
}

inline void replace_all(std::string& text, const std::string& was, const std::string& now)
{
	for (std::size_t at = 0U; !was.empty() && (at = text.find(was, at)) != std::string::npos; at += now.size())
		text.replace(at, was.size(), now);
}

inline std::string replace_all_copy(std::string text, const std::string& was, const std::string& now)
{
	replace_all(text, was, now);
	return text;
}

template <typename T> void split(std::vector<std::string>& parts, const std::string& text, T cut)
{
	parts.assign(1U, "");
	for (char c : text) {
		if (cut(c))
			parts.push_back("");
		else
			parts.back() += c;
	}
}

template <typename L, typename T> std::string join_if(const L& parts, const std::string& mark, T keep)
{
	std::string text;
	bool first = true;
	for (const auto& part : parts) {
		if (!keep(part))
			continue;
		text += (first ? "" : mark) + part;
		first = false;
	}
	return text;
}

template <typename T> T lexical_cast(const std::string& text)
{
	return (T)std::stoul(text);
}

template <typename T> void hash_combine(std::size_t& seed, const T& value)
{
	seed ^= std::hash<T>()(value) + 0x9E3779B9U + (seed << 6) + (seed >> 2);
}

template <typename T> class circular_buffer : public std::deque<T> {
public:
	explicit circular_buffer(std::size_t most) : m_most(most) {}

	void push_back(const T& value)
	{
		if (this->size() == m_most)
			this->pop_front();
		std::deque<T>::push_back(value);
	}

private:
	std::size_t m_most;
};

}
"""
DSTAR_COMMIT = "ba7af1cc65f2b10999bd303c9f321ea79d60f9a4"
DSTAR_EDITS = (
    ("Common/RepeaterHandler.cpp", (
        ("void CRepeaterHandler::processRepeater(CPollData& data)\n{\n",
         "void CRepeaterHandler::processRepeater(CPollData& data)\n{\n\tCTextData status(m_linkStatus, m_linkRepeater, \"\", m_address, m_port);\n\tm_repeaterHandler->writeText(status);\n\n"),
        ("\t\t} else {\n\t\t\tm_linkStatus = LS_NONE;\n\t\t\twriteNotLinked();\n\t\t\ttriggerInfo();\n\t\t}\n\t}\n}\n\nvoid CRepeaterHandler::sendToOutgoing(const CHeaderData& header)\n",
         "\t\t} else {\n\t\t\tLogInfo(\"%s is unknown, ignoring link request\", callsign.c_str());\n\t\t\tm_linkStatus = LS_NONE;\n\t\t\twriteNotLinked();\n"
         "\t\t\ttriggerInfo();\n\t\t}\n\t}\n}\n\nvoid CRepeaterHandler::sendToOutgoing(const CHeaderData& header)\n"))),
    ("Common/CacheManager.h", (
        ("#include <mutex>\n", "#include <map>\n#include <mutex>\n"),
        ("\tCRepeaterData* findRepeater(const std::string& repeater);\n",
         "\tCRepeaterData* findRepeater(const std::string& repeater);\n\tvoid           setHost(const std::string& call, const std::string& host, DSTAR_PROTOCOL protocol);\n"),
        ("\tCUserCache     m_userCache;\n", "\tstd::map<std::string, std::pair<std::string, DSTAR_PROTOCOL>> m_hosts;\n\tCUserCache     m_userCache;\n"))),
    ("Common/CacheManager.cpp", (
        ("#include \"DStarDefines.h\"\n", "#include \"DStarDefines.h\"\n#include \"UDPReaderWriter.h\"\n"),
        ("CRepeaterData* CCacheManager::findRepeater(const std::string& repeater)\n{\n",
         "static std::string gatewayOf(std::string call)\n{\n\tcall.resize(LONG_CALLSIGN_LENGTH - 1U, ' ');\n\treturn call + 'G';\n}\n\n"
         "void CCacheManager::setHost(const std::string& call, const std::string& host, DSTAR_PROTOCOL protocol)\n{\n"
         "\tmux.lock();\n\tm_hosts[gatewayOf(call)] = std::make_pair(host, protocol);\n\tmux.unlock();\n}\n\n"
         "CRepeaterData* CCacheManager::findRepeater(const std::string& repeater)\n{\n\tstd::pair<std::string, DSTAR_PROTOCOL> own;\n"
         "\tmux.lock();\n\tif (m_hosts.count(gatewayOf(repeater)) > 0U)\n\t\town = m_hosts[gatewayOf(repeater)];\n\tmux.unlock();\n"
         "\tif (!own.first.empty()) {\n\t\tin_addr address = CUDPReaderWriter::lookup(own.first);\n\t\tif (address.s_addr != INADDR_NONE)\n"
         "\t\t\treturn new CRepeaterData(repeater, gatewayOf(repeater), address, own.second);\n\t}\n\n"),)),
    ("Common/HostsFilesManager.cpp", (
        ("\t\t\tbool isNull = it[\"ipv4\"].is_null();\n",
         "\t\t\tif (it.contains(\"host\")) {\n\t\t\t\tm_cache->setHost(reflector, it[\"host\"], type == \"REF\" ? DP_DPLUS : DP_DEXTRA);\n\t\t\t\tcontinue;\n\t\t\t}\n\n"
         "\t\t\tbool isNull = it[\"ipv4\"].is_null();\n"),)),
)
DSTAR_FILES = OrderedDict([
    ("boost/algorithm/string.hpp", BOOST_SMALL),
    *(("boost/%s.hpp" % name, "#pragma once\n#include <boost/algorithm/string.hpp>\n") for name in ("circular_buffer", "container_hash/hash", "lexical_cast")),
    ("VersionInfo/GitVersion.h", "#pragma once\n#include <string>\nconst std::string gitversion(\"%s\");\nconst std::string gitBranch(\"master\");\n" % DSTAR_COMMIT[:7]),
    ("VersionInfo/Makefile", "GitVersion.h:\n"),
])
OP25 = {"name": "op25", "url": "https://github.com/boatbod/op25.git", "commit": "3fbe8120ed38f4261cfd7c9b62d25d6e5a03d787", "folder": "op25/gr-op25_repeater/lib",
        "only": r"/lib/(?:(?:ambe(?:_encoder|3600x2[24][05]0_const)?|mbelib(?:_const)?|op25_(?:golay|hamming|imbe_frame|yank)|p25p2_vf|rs)|imbe_vocoder/[a-z0-9_]+)\.(?:c|cc|h)$"}
PROGRAMS = OrderedDict([
    ("host", {"name": "MMDVM-Host", "url": "https://github.com/g4klx/MMDVM-Host.git",
              "commit": "c0fde1d4252dfd75b849b92e86dd7d6a7e265b13",
              "make": ("CFLAGS=-O2 -Wall -std=c++17 -Wno-psabi -pthread -MMD -MD", "LDFLAGS=")}),
    ("net", {"name": "DMRGateway", "url": "https://github.com/g4klx/DMRGateway.git",
             "commit": "45135141068e2f3581806c5c1600237841daa93e",
             "make": ("CFLAGS=-O2 -Wall -std=c++0x -MMD -MD -pthread", "LDFLAGS="),
             "edits": GATEWAY_EDITS, "files": VOICE_LEVEL,
             "fix": "it signs in at once after a talkgroup change, a disconnect gets through at any time, your voice is brought to an even level on a network, and a server name that is not found no longer stops the other networks",
             "lack": "Changing the talkgroup takes 10 seconds longer, a room can be missed when you key up early, your voice can not be made louder or brought to an even level on a network, and a server name that is not found stops all the networks."}),
    ("ysf", {"name": "YSFGateway", "url": "https://github.com/g4klx/YSFClients.git",
             "commit": "2aaaa24188781aa687d10332ba63bcdd918c06e2", "folder": "YSFGateway",
             "make": ("CFLAGS=-O2 -Wall -std=c++17 -Wno-psabi -MMD -MD -pthread", "LDFLAGS="),
             "edits": YSF_EDITS,
             "fix": "a room that stops answering is called again by itself, and a room is told when this Pi leaves it",
             "lack": "A room that stops answering has to be picked again."}),
    ("link", {"name": "DMR2YSF", "url": "https://github.com/juribeparada/MMDVM_CM.git",
              "commit": "7328c9e9532d29cf4d9d7d24541d57f825207be4", "folder": "DMR2YSF",
              "make": ("CFLAGS=-O2 -Wall -std=c++0x -pthread", "LDFLAGS="),
              "edits": LINK_EDITS, "files": {**CALL_REPORT, **REPACK_TEST, **VOICE_LEVEL},
              "fix": "every room is reached by its number, a disconnect always goes through, the first call after a change of room starts as it should, your voice is brought to an even level, a call right after a disconnect reaches the room, and the log tells how each call went"}),
    ("nxdn", {"name": "NXDNGateway", "url": "https://github.com/g4klx/NXDNClients.git",
              "commit": "89230860a19ebe2228179703314af538695f79b1", "folder": "NXDNGateway",
              "make": ("CFLAGS=-O2 -Wall -std=c++17 -Wno-psabi -MMD -MD -pthread", "LDFLAGS="),
              "edits": NXDN_EDITS,
              "fix": "it says when a room is linked and when it stops answering, and a room is told when this Pi leaves it",
              "lack": "The page can't tell when an NXDN room is linked."}),
    ("nxlink", {"name": "DMR2NXDN", "url": "https://github.com/juribeparada/MMDVM_CM.git",
                "commit": "7328c9e9532d29cf4d9d7d24541d57f825207be4", "folder": "DMR2NXDN",
                "make": ("CFLAGS=-O2 -Wall -std=c++0x -pthread", "LDFLAGS="),
                "edits": NXLINK_EDITS, "files": {**CALL_REPORT, **REPACK_TEST, **VOICE_LEVEL},
                "fix": "a caller without a DMR ID shows the room's number, not your own DMR ID, your voice is brought to an even level, a call right after a disconnect reaches the room, and the log tells how each call went"}),
    ("p25", {"name": "P25Gateway", "url": "https://github.com/g4klx/P25Clients.git",
             "commit": "0e549af0ff32ce2ca5c3f8ab499e75ee1f853241", "folder": "P25Gateway",
             "make": ("CFLAGS=-O2 -Wall -std=c++17 -Wno-psabi -MMD -MD -pthread", "LDFLAGS="),
             "edits": P25_EDITS,
             "fix": "it says when a room is linked and when it stops answering, and a room is told when this Pi leaves it",
             "lack": "The page can't tell when a P25 room is linked."}),
    ("p25link", {"name": "DMR2P25", "url": "https://github.com/juribeparada/MMDVM_CM.git",
                 "commit": "7328c9e9532d29cf4d9d7d24541d57f825207be4", "folder": "DMR2P25",
                 "make": ("CFLAGS=-O2 -Wall -std=c++0x -pthread", "LDFLAGS="),
                 "edits": P25LINK_EDITS, "files": {**CALL_REPORT, **P25_VOICE}, "parts": (OP25,),
                 "fix": "the voice is carried across without turning it into sound or losing pieces of it, the caller's own DMR ID is shown, a call that breaks off is ended, it no longer keeps a processor busy, and the log tells how each call went"}),
    ("dstar", {"name": "DStarGateway", "url": "https://github.com/g4klx/DStarGateway.git",
               "commit": DSTAR_COMMIT, "made": "DStarGateway/dstargateway",
               "only": r"^(?:APRS|BaseCommon|Common|DStarBase|DStarGateway|IRCDDB|VersionInfo)/(?:Makefile|[^/]+\.(?:cpp|h))$|^Makefile$",
               "make": ("DStarGateway/dstargateway", "CPPFLAGS=-W -Os -Wall -std=c++17 -Wno-psabi -fno-rtti -DNDEBUG -I..", "LDFLAGS=-pthread -lmosquitto"),
               "edits": DSTAR_EDITS, "files": DSTAR_FILES,
               "fix": "it says which room it is in when it is asked, a repeater can be called by its address, and it builds with less memory and without the Boost package"}),
    ("dstarlink", {"name": "DMR2DSTAR", "url": "https://github.com/juribeparada/MMDVM_CM.git",
                   "commit": "7328c9e9532d29cf4d9d7d24541d57f825207be4", "folder": "DMR2M17",
                   "make": ("CFLAGS=-O2 -Wall -std=c++0x -pthread", "LDFLAGS="),
                   "edits": DSTARLINK_EDITS, "files": {**CALL_REPORT, **DSTAR_VOICE}, "parts": (OP25,), "swap": DSTAR_SWAP,
                   "fix": "it is made from DMR2M17 and speaks D-Star in place of M17, the voice is carried across without turning it into sound, with the pitch and tone rules that D-Star voice chips use, and the log tells how each call went"}),
    ("m17", {"name": "M17Gateway", "url": "https://github.com/g4klx/M17Gateway.git",
             "commit": "c72b989248b14005215469aa24eccc120b46efaa",
             "make": ("CFLAGS=-O2 -Wall -std=c++17 -Wno-psabi -DHAVE_LOG_H -pthread", "LDFLAGS="),
             "edits": M17_EDITS,
             "fix": "a room can be picked again after a disconnect, a room that closed or moved is called again, a room's address is looked up when it is called, and your call sign can have an ending",
             "lack": "A room can't be picked again right after a disconnect."}),
    ("m17link", {"name": "DMR2M17", "url": "https://github.com/juribeparada/MMDVM_CM.git",
                 "commit": "7328c9e9532d29cf4d9d7d24541d57f825207be4", "folder": "DMR2M17",
                 "make": ("CFLAGS=-O2 -Wall -std=c++0x -pthread", "LDFLAGS="),
                 "edits": M17LINK_EDITS, "files": {**CALL_REPORT, **M17_VOICE}, "parts": (OP25,),
                 "fix": "it works on every kind of Pi, every room is reached by its number, the voice is carried across without turning it into sound and without losing its treble, a call always ends as it should, and the log tells how each call went"}),
])
HOTSPOT_KEYS = ("host", "net")
PACKAGES = ("g++", "make", "git", "ca-certificates", "libmosquitto-dev", "nlohmann-json3-dev", "mosquitto")
STEPS = OrderedDict([
    ("radio", ("Find the radio", "USB ID 1FC9:0094")),
    ("tools", ("Get the build tools", "Debian packages, and the local message broker")),
    ("host", ("Build MMDVM-Host", "Runs the radio")),
    ("net", ("Build DMRGateway", "Joins the DMR networks")),
    ("ysf", ("Build YSFGateway", "Joins the YSF rooms")),
    ("link", ("Build DMR2YSF", "Turns DMR into YSF and back")),
    ("nxdn", ("Build NXDNGateway", "Joins the NXDN rooms")),
    ("nxlink", ("Build DMR2NXDN", "Turns DMR into NXDN and back")),
    ("p25", ("Build P25Gateway", "Joins the P25 rooms")),
    ("p25link", ("Build DMR2P25", "Turns DMR into P25 and back, with the voice coder of OP25")),
    ("dstar", ("Build DStarGateway", "Joins the D-Star reflectors")),
    ("dstarlink", ("Build DMR2DSTAR", "Turns DMR into D-Star and back, with the voice coder of OP25")),
    ("m17", ("Build M17Gateway", "Joins the M17 rooms")),
    ("m17link", ("Build DMR2M17", "Turns DMR into M17 and back, with Codec 2 and the voice coder of OP25")),
    ("boot", ("Start at boot", "Both services on")),
])
BUILD_FREE_MB = 500
RAM_DIR = "/dev/shm"
RAM_BUILD_MB = 1500
RAM_FREE_MB = 300
BUILD_STALL_SEC = 900
RETRY_SEC = 10
SLOW_CHOICES = ("auto", "on", "off")
SLOW_SEC = 12 * 3600
SLOW_WAITS = (2, 5, 10, 20, 30, 60)
SLOW_TRIES = 15
SLOW_GROUP = 20
SLOW_APT = ("-o", "Acquire::Retries=10", "-o", "Acquire::http::Timeout=180", "-o", "Acquire::https::Timeout=180",
            "-o", "Acquire::Queue-Mode=access", "-o", "Acquire::Languages=none", "-o", "APT::Get::List-Cleanup=0")
SLOW_GIT = ("-c", "http.lowSpeedLimit=1", "-c", "http.lowSpeedTime=180", "-c", "fetch.negotiationAlgorithm=noop")
LISTS_DIR = "/var/lib/apt/lists"
LISTS_KEEP_SEC = 7 * 24 * 3600
LINE_TEST_BYTES = 65536
SOURCE_RE = re.compile(r"(?:^|/)(?:Makefile[^/]*|[^/]+\.(?:c|cc|cpp|h|hpp|inc|mk))$")
REFUSED_RE = re.compile(r"not our ref|epository .*not found|not a git repository|does not appear to be a git|unknown (?:switch|option)|\.lock': File exists|loose object .*corrupt|object file .* is empty|bad object|No space left"
                        r"|(?:error|fatal): [^\n]*objects/pack/"
                        r"|enough free space|Unable to locate package|no installation candidate|unmet dependencies|404 +Not Found|Could not get lock")
KEPT = "%s could not be downloaded. What has arrived is kept. Press %s to carry on."

_LAUNCHER_PATH = "/usr/local/bin/asl_dvs_launch.py"

_LAUNCHER_CODE = '''#!/usr/bin/env python3
import os
import runpy
import sys

_OFF = "/etc/asl_dvs/launch_no_"
_AGAIN = "ASL_DVS_LAUNCH"

if _AGAIN in os.environ:
    if os.environ.pop(_AGAIN) == "arena":
        os.environ.pop("MALLOC_ARENA_MAX", None)
else:
    flags = []
    env = dict(os.environ)
    env[_AGAIN] = ""
    if sys.flags.optimize < 2 and not os.path.exists(_OFF + "optimize"):
        flags.append("-OO")
    if "MALLOC_ARENA_MAX" not in env and not os.path.exists(_OFF + "arena_cap"):
        env["MALLOC_ARENA_MAX"] = "2"
        env[_AGAIN] = "arena"
    if (flags or env[_AGAIN]) and sys.executable:
        try:
            os.execve(sys.executable, [sys.executable] + flags + sys.argv, env)
        except OSError:
            pass

def _trim_loop():
    import time
    time.sleep(60)
    try:
        import ctypes
        trim = ctypes.CDLL("libc.so.6").malloc_trim
    except (ImportError, OSError, AttributeError):
        return
    trim.argtypes = [ctypes.c_size_t]
    while True:
        trim(0)
        time.sleep(300)

if not os.path.exists(_OFF + "trim"):
    import threading
    threading.Thread(target=_trim_loop, name="mem-trim", daemon=True).start()

target = os.path.realpath(sys.argv[1])
name = os.path.splitext(os.path.basename(target))[0]
sys.argv = [target] + sys.argv[2:]
sys.path.insert(0, os.path.dirname(target))
if name.isidentifier():
    runpy.run_module(name, run_name="__main__", alter_sys=True)
else:
    import importlib.util
    spec = importlib.util.spec_from_file_location("__main__", target)
    main = importlib.util.module_from_spec(spec)
    sys.modules["__main__"] = main
    spec.loader.exec_module(main)
'''


_log = deque(maxlen=400)
_log_lock = threading.Lock()


def log_event(message, level="info"):
    msg = "".join(ch if ch >= " " or ch == "\t" else " " for ch in str(message))
    with _log_lock:
        _log.append((time.strftime("%Y-%m-%d %H:%M:%S"), level, msg))
    try:
        print("[%s] %s" % (level, msg), flush=True)
    except Exception:
        pass


def log(msg, *args):
    log_event("Last Heard: " + (msg % tuple(friendly(arg) if isinstance(arg, Exception) else arg for arg in args) if args else msg))


def atomic_write(path, data, mode=None, new_mode=0o600, skip_same=False):
    import os
    import secrets
    import stat
    path = os.fspath(path)
    if isinstance(data, str):
        data = data.encode("utf-8")
    folder = os.path.dirname(path) or "."
    try:
        st = os.lstat(path)
    except FileNotFoundError:
        st = None
    if st is not None and not stat.S_ISREG(st.st_mode):
        st = None
    if skip_same and st is not None:
        try:
            with open(path, "rb") as fh:
                if fh.read() == data:
                    return False
        except OSError:
            pass
    tmp = os.path.join(folder, ".%s.%s.tmp" % (os.path.basename(path), secrets.token_hex(6)))
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)
    try:
        view = memoryview(data)
        while view:
            view = view[os.write(fd, view):]
        if st is not None and os.geteuid() == 0:
            os.fchown(fd, st.st_uid, st.st_gid)
        if mode is not None:
            os.fchmod(fd, mode)
        elif st is not None:
            os.fchmod(fd, stat.S_IMODE(st.st_mode))
        else:
            os.fchmod(fd, new_mode)
        os.fsync(fd)
    except BaseException:
        os.close(fd)
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    os.close(fd)
    try:
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    try:
        dfd = os.open(folder, os.O_RDONLY)
        try:
            os.fsync(dfd)
        finally:
            os.close(dfd)
    except OSError:
        pass
    return True


def ini_update(text, section, values):
    import configparser
    import re
    try:
        configparser.ConfigParser(interpolation=None).read_string(text or "")
    except configparser.Error:
        text = ""
    head = re.compile(r"^\s*\[([^\]]+)\]\s*$")
    pair = re.compile(r"^([^=:#;\s][^=:]*?)\s*[=:]")
    want = {}
    for key, value in values.items():
        clean = " ".join(str(value).splitlines()).strip()
        want[str(key).strip().lower()] = (str(key).strip(), clean)
    lines = (text or "").splitlines()
    out = []
    cur = None
    seen = set()
    last = None
    skipping = False
    for line in lines:
        m = head.match(line)
        if m:
            skipping = False
            cur = m.group(1).strip()
            out.append(line)
            if cur == section:
                last = len(out)
            continue
        if cur == section:
            if skipping and line[:1] in (" ", "\t") and line.strip():
                continue
            skipping = False
            p = pair.match(line)
            if p and p.group(1).strip().lower() in want:
                k = p.group(1).strip().lower()
                skipping = True
                if k in seen:
                    continue
                seen.add(k)
                out.append("%s = %s" % want[k])
                last = len(out)
                continue
            out.append(line)
            if line.strip():
                last = len(out)
            continue
        out.append(line)
    missing = ["%s = %s" % want[k] for k in want if k not in seen]
    if last is None:
        while out and not out[-1].strip():
            out.pop()
        if out:
            out.append("")
        out.append("[%s]" % section)
        out.extend(missing)
    else:
        out[last:last] = missing
    return "\n".join(out) + "\n"


def tool_announce(name, port, scheme, version, run_dir="/run/asl_dvs/tools"):
    import json
    import os
    try:
        os.makedirs(run_dir, mode=0o755, exist_ok=True)
        data = json.dumps({"tool": str(name), "port": int(port), "scheme": "https" if scheme == "https" else "http",
                           "version": str(version)[:40], "pid": os.getpid()}, sort_keys=True) + "\n"
        atomic_write(os.path.join(run_dir, str(name) + ".json"), data, mode=0o644, new_mode=0o644)
        return True
    except (OSError, ValueError, TypeError):
        return False


def firewall_backend():
    import shutil
    import subprocess
    try:
        if shutil.which("firewall-cmd") and subprocess.run(
                ["firewall-cmd", "--state"], capture_output=True, text=True, timeout=10).stdout.strip() == "running":
            return "firewalld"
        if shutil.which("ufw") and "Status: active" in subprocess.run(
                ["ufw", "status", "verbose"], capture_output=True, text=True, timeout=10).stdout:
            return "ufw"
    except (OSError, subprocess.TimeoutExpired):
        pass
    return "none"


def open_firewall_port(port, proto="tcp"):
    import re
    import subprocess
    spec = "%d/%s" % (port, proto)
    backend = firewall_backend()
    if backend == "firewalld":
        zone = subprocess.run(["firewall-cmd", "--get-default-zone"],
                              capture_output=True, text=True, timeout=10).stdout.strip()
        check = ["firewall-cmd", "--zone=" + zone, "--query-port=" + spec]
        target = subprocess.run(["firewall-cmd", "--zone=" + zone, "--get-target"],
                                capture_output=True, text=True, timeout=10).stdout.strip()
        if target == "ACCEPT" or subprocess.run(check, capture_output=True, text=True,
                                                timeout=10).stdout.strip() == "yes":
            return "=", "%s is already open in firewalld zone %s" % (spec, zone)
        subprocess.run(["firewall-cmd", "--zone=" + zone, "--add-port=" + spec],
                       capture_output=True, text=True, timeout=10)
        subprocess.run(["firewall-cmd", "--permanent", "--zone=" + zone, "--add-port=" + spec],
                       capture_output=True, text=True, timeout=10)
        if subprocess.run(check, capture_output=True, text=True, timeout=10).stdout.strip() == "yes":
            return "+", "opened %s in firewalld zone %s (now and after a reboot)" % (spec, zone)
        return "!", "could not open %s in firewalld zone %s" % (spec, zone)
    if backend == "ufw":
        allow = r"^%d/%s\s+ALLOW" % (port, proto)
        status = subprocess.run(["ufw", "status", "verbose"], capture_output=True, text=True, timeout=10).stdout
        if "Default: allow (incoming)" in status or re.search(allow, status, re.M):
            return "=", "%s is already open in ufw" % spec
        subprocess.run(["ufw", "allow", spec], capture_output=True, text=True, timeout=10)
        status = subprocess.run(["ufw", "status", "verbose"], capture_output=True, text=True, timeout=10).stdout
        if re.search(allow, status, re.M):
            return "+", "opened %s in ufw" % spec
        return "!", "could not open %s in ufw" % spec
    return "=", "no active firewall (ufw or firewalld), so %s is not blocked" % spec


def close_firewall_port(port, proto="tcp"):
    import re
    import subprocess
    spec = "%d/%s" % (port, proto)
    backend = firewall_backend()
    if backend == "firewalld":
        zone = subprocess.run(["firewall-cmd", "--get-default-zone"],
                              capture_output=True, text=True, timeout=10).stdout.strip()
        check = ["firewall-cmd", "--zone=" + zone, "--query-port=" + spec]
        was_open = subprocess.run(check, capture_output=True, text=True, timeout=10).stdout.strip() == "yes"
        subprocess.run(["firewall-cmd", "--zone=" + zone, "--remove-port=" + spec],
                       capture_output=True, text=True, timeout=10)
        subprocess.run(["firewall-cmd", "--permanent", "--zone=" + zone, "--remove-port=" + spec],
                       capture_output=True, text=True, timeout=10)
        if subprocess.run(check, capture_output=True, text=True, timeout=10).stdout.strip() == "yes":
            return "!", "could not close %s in firewalld zone %s" % (spec, zone)
        if was_open:
            return "-", "closed %s in firewalld zone %s" % (spec, zone)
        return "=", "%s was not open in firewalld zone %s" % (spec, zone)
    if backend == "ufw":
        allow = r"^%d/%s\s+ALLOW" % (port, proto)
        status = subprocess.run(["ufw", "status", "verbose"], capture_output=True, text=True, timeout=10).stdout
        if not re.search(allow, status, re.M):
            return "=", "%s was not open in ufw" % spec
        subprocess.run(["ufw", "--force", "delete", "allow", spec], capture_output=True, text=True, timeout=10)
        status = subprocess.run(["ufw", "status", "verbose"], capture_output=True, text=True, timeout=10).stdout
        if re.search(allow, status, re.M):
            return "!", "could not close %s in ufw" % spec
        if "Default: allow (incoming)" in status:
            return "!", "closed %s in ufw, but ufw's default allows incoming traffic, so it stays reachable" % spec
        return "-", "closed %s in ufw" % spec
    return "=", "no active firewall (ufw or firewalld), so there is no %s rule to close" % spec


def sd_notify(message):
    import os
    import socket
    addr = os.environ.get("NOTIFY_SOCKET")
    if not addr:
        return False
    if addr[0] == "@":
        addr = "\0" + addr[1:]
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as sock:
            sock.settimeout(2)
            sock.connect(addr)
            sock.sendall(message.encode("utf-8"))
        return True
    except (OSError, ValueError):
        return False


def launcher_write(path, code):
    atomic_write(path, code, 0o755)
    print(f"  [+] Wrote launcher {path}")


def launcher_remove(path, unit_dir):
    import os
    if not os.path.exists(path):
        return False
    try:
        names = os.listdir(unit_dir)
    except OSError:
        return False
    for n in names:
        p = os.path.join(unit_dir, n)
        try:
            if os.path.isfile(p):
                with open(p, errors="replace") as fh:
                    if path in fh.read():
                        return False
        except OSError:
            continue
    try:
        os.remove(path)
    except FileNotFoundError:
        return False
    print(f"  [-] Removed {path} (no other service uses it)")
    return True


def read_shadow_hash(account, warn=None):
    try:
        with open("/etc/shadow", "r", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                parts = line.rstrip("\n").split(":")
                if len(parts) >= 2 and parts[0] == account:
                    return parts[1]
    except Exception as exc:
        if warn is not None:
            warn(f"_read_shadow_hash: {exc}")
    return None


class CryptCheck:
    def __init__(self, warn=None):
        import threading
        self.warn = warn
        self.lock = threading.Lock()
        self.fn = None
        self.name = ""
        self.warned = set()

    def say(self, text):
        if self.warn is not None:
            try:
                self.warn(text)
            except Exception:
                pass

    def load(self):
        import ctypes
        import ctypes.util
        for name in ("libcrypt.so.1", "libcrypt.so.2", "libcrypt.so",
                     ctypes.util.find_library("crypt"), "libc.so.6"):
            if not name:
                continue
            try:
                fn = ctypes.CDLL(name).crypt
                fn.restype = ctypes.c_char_p
                fn.argtypes = [ctypes.c_char_p, ctypes.c_char_p]
            except (OSError, AttributeError):
                continue
            self.name = name
            return fn
        self.say("_crypt_verify: no usable libcrypt found on this system")
        return False

    def verify(self, password, stored_hash):
        import hmac
        if not isinstance(password, str) or not isinstance(stored_hash, str):
            return False
        if not stored_hash or stored_hash[0] in "!*":
            return False
        try:
            secret = password.encode("utf-8", "surrogateescape")
            salt = stored_hash.encode("utf-8", "surrogateescape")
        except UnicodeError:
            return False
        if b"\0" in secret or b"\0" in salt:
            return False
        with self.lock:
            if self.fn is None:
                self.fn = self.load()
            if self.fn is False:
                return False
            try:
                out = self.fn(secret, salt)
            except Exception as exc:
                self.say(f"_crypt_verify: crypt(3) call failed: {exc}")
                return False
        if not out or out.startswith(b"*"):
            self.unsupported(stored_hash)
            return False
        return hmac.compare_digest(out, salt)

    def unsupported(self, stored_hash):
        parts = stored_hash.split("$")
        kind = parts[1] if stored_hash.startswith("$") and len(parts) > 2 else "unknown"
        with self.lock:
            if kind in self.warned:
                return
            self.warned.add(kind)
        self.say(f"Password hash type ${kind}$ was not accepted by {self.name or 'libcrypt'}; "
                 "login is refused. Yescrypt ($y$) needs libxcrypt 4.4 or later.")


def verify_password(password, account, check, warn=None, fallback=True):
    def say(text):
        if warn is not None:
            try:
                warn(text)
            except Exception:
                pass
    if not isinstance(password, str) or not password:
        return False
    try:
        import pam
    except ImportError:
        pam = None
    except Exception as exc:
        say(f"_verify_root_password: the pam module failed to load: {exc}")
        pam = None
    if pam is not None:
        try:
            return bool(pam.pam().authenticate(account, password, service="login"))
        except Exception as exc:
            if not fallback:
                say(f"_verify_root_password: PAM check errored, login refused: {exc}")
                return False
            say(f"_verify_root_password: PAM check errored, trying shadow fallback: {exc}")
    stored = read_shadow_hash(account, say)
    if not stored:
        return False
    return check.verify(password, stored)


def sess_policy(tier):
    if tier == "standard":
        return {"idle": 12 * 3600, "absolute": 0, "renew": 3600, "max": 50}
    if tier == "strict":
        return {"idle": 2 * 3600, "absolute": 12 * 3600, "renew": 3600, "max": 50}
    raise ValueError("unknown session tier: %s" % (tier,))


def sess_digest(token):
    import hashlib
    return hashlib.sha256(str(token).encode("utf-8")).hexdigest()


def sess_stamp(password_hash):
    import hashlib
    return hashlib.sha256((password_hash or "").encode("utf-8")).hexdigest()[:32]


def sess_dead(rec, now):
    return rec["idle"] <= now or bool(rec["abs"] and rec["abs"] <= now)


def sess_new(store, policy, now, stamp="", ip=""):
    import secrets
    for key in [k for k, r in store.items() if sess_dead(r, now)]:
        del store[key]
    while len(store) >= policy["max"]:
        del store[min(store, key=lambda k: store[k]["born"])]
    token = secrets.token_hex(32)
    idle = now + policy["idle"]
    hard = now + policy["absolute"] if policy["absolute"] else 0
    store[sess_digest(token)] = {"idle": min(idle, hard) if hard else idle, "abs": hard, "born": now,
                                 "renew": now, "stamp": stamp, "ip": ip}
    return token, int(min(idle, hard) - now if hard else idle - now)


def sess_check(store, token, policy, now, stamp=None, touch=True, ip=None):
    if not token:
        return False, False, 0
    key = sess_digest(token)
    rec = store.get(key)
    if rec is None:
        return False, False, 0
    if (sess_dead(rec, now) or (stamp is not None and rec["stamp"] != stamp)
            or (ip is not None and rec["ip"] and rec["ip"] != ip)):
        del store[key]
        return False, False, 0
    if touch:
        rec["idle"] = now + policy["idle"]
        if rec["abs"]:
            rec["idle"] = min(rec["idle"], rec["abs"])
    renew = bool(touch and now - rec["renew"] >= policy["renew"])
    if renew:
        rec["renew"] = now
    return True, renew, int(rec["idle"] - now)


def sess_cookie_name(name, secure):
    return ("__Host-" if secure else "") + name


def sess_cookie(name, token, max_age, secure):
    parts = [sess_cookie_name(name, secure) + "=" + token, "Path=/", "HttpOnly", "SameSite=Strict",
             "Max-Age=%d" % max(0, int(max_age))]
    if secure:
        parts.append("Secure")
    return "; ".join(parts)


def lock_wait(state, ip, now, wan=False):
    recent = state.setdefault("wan", [])
    while recent and now - recent[0] > 600:
        recent.pop(0)
    rec = state.setdefault("ip", {}).get(ip)
    wait = max(0.0, rec["until"] - now) if rec else 0.0
    if wan and len(recent) >= 20:
        wait = max(wait, recent[0] + 600 - now)
    return wait


def lock_fail(state, ip, now, wan=False):
    table = state.setdefault("ip", {})
    recent = state.setdefault("wan", [])
    for key in [k for k, r in table.items() if now - r["last"] > 3600 and r["until"] <= now]:
        del table[key]
    while len(table) >= 1000 and ip not in table:
        del table[min(table, key=lambda k: table[k]["last"])]
    if wan:
        recent.append(now)
        del recent[:-20]
    rec = table.setdefault(ip, {"n": 0, "until": 0.0, "last": now})
    rec["n"] += 1
    rec["last"] = now
    if rec["n"] >= 5:
        rec["until"] = now + min(5 * 2 ** min(rec["n"] - 5, 10), 300)
    return max(0.0, rec["until"] - now)


def lock_ok(state, ip):
    state.setdefault("ip", {}).pop(ip, None)


def sess_tokens_from(cookie_header, name):
    found = {"__Host-" + name: [], name: []}
    for part in (cookie_header or "").split(";"):
        key, _, value = part.strip().partition("=")
        if key in found and value and value not in found[key]:
            found[key].append(value)
    out = []
    for value in found["__Host-" + name] + found[name]:
        if value not in out:
            out.append(value)
    return out[:4]


def sess_cookies_set(name, token, max_age, secure, twin=False):
    out = [sess_cookie(name, token, max_age, secure)]
    if secure and twin:
        out.append(sess_cookie(name, token, max_age, False))
    return out


def auth_shared_mutate(mutator, warn=None):
    import fcntl
    import json
    import os
    folder = str(globals().get("_SHARED_AUTH_DIR", "/run/asl_dvs"))
    kept = auth_shared_mutate.__dict__

    def clean(data):
        if not isinstance(data, dict):
            data = {}
        for key in ("sessions", "failures", "locked"):
            if not isinstance(data.get(key), dict):
                data[key] = {}
        if "meta" in data and not isinstance(data["meta"], dict):
            del data["meta"]
        lock = data.get("lock")
        if lock is not None and not (isinstance(lock, dict) and isinstance(lock.get("ip", {}), dict)
                                     and isinstance(lock.get("wan", []), list)
                                     and all(isinstance(r, dict) for r in lock.get("ip", {}).values())):
            del data["lock"]
        return data

    problem = None
    for _attempt in (0, 1):
        try:
            os.makedirs(folder, mode=0o700, exist_ok=True)
            try:
                os.chmod(folder, 0o700)
            except OSError:
                pass
            fd = os.open(os.path.join(folder, "auth_session.json"), os.O_RDWR | os.O_CREAT, 0o600)
        except OSError as exc:
            problem = exc
            continue
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            chunks = []
            while True:
                chunk = os.read(fd, 65536)
                if not chunk:
                    break
                chunks.append(chunk)
            raw = b"".join(chunks)
            try:
                data = json.loads(raw) if raw.strip() else {}
            except ValueError:
                data = {}
                if warn:
                    warn("auth_shared_mutate: auth_session.json was damaged; it starts again empty")
            data = clean(data)
            mutator(data)
            out = memoryview(json.dumps(data).encode())
            os.lseek(fd, 0, os.SEEK_SET)
            os.ftruncate(fd, 0)
            while out:
                out = out[os.write(fd, out):]
            os.fsync(fd)
            if kept.pop("memory", None) is not None and warn:
                warn("auth_shared_mutate: the shared session file works again")
            return data
        except OSError as exc:
            problem = exc
        finally:
            os.close(fd)
    if "memory" not in kept:
        kept["memory"] = {"sessions": {}, "failures": {}, "locked": {}}
        if warn:
            warn("auth_shared_mutate: %s; sessions are kept in memory for this tool only" % problem)
    data = clean(kept["memory"])
    mutator(data)
    return data


def auth_sess_load(d):
    def num(value):
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    meta = d.get("meta") if isinstance(d.get("meta"), dict) else {}
    d["meta"] = meta
    store = {}
    for key, rec in meta.items():
        idle = d["sessions"].get(key)
        if (isinstance(rec, dict) and num(idle) and all(num(rec.get(f)) for f in ("abs", "born", "renew"))
                and isinstance(rec.get("stamp"), str)):
            store[key] = {"idle": float(idle), "abs": rec["abs"], "born": rec["born"], "renew": rec["renew"],
                          "stamp": rec["stamp"], "ip": ""}
    return store


def auth_sess_save(d, store, now):
    def num(value):
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    old_meta = d.get("meta") or {}
    legacy = {k: v for k, v in d["sessions"].items() if k not in old_meta and num(v) and v > now}
    d["sessions"] = legacy
    d["meta"] = {}
    for key, rec in store.items():
        d["sessions"][key] = rec["idle"]
        d["meta"][key] = {"abs": rec["abs"], "born": rec["born"], "renew": rec["renew"], "stamp": rec["stamp"]}


def auth_issue(policy, stamp, warn=None):
    import time
    box = {}
    def mut(d):
        now = time.time()
        store = auth_sess_load(d)
        for key in [k for k, r in store.items() if sess_dead(r, now)]:
            del store[key]
        while len(store) >= policy["max"]:
            del store[min(store, key=lambda k: store[k]["idle"])]
        box["result"] = sess_new(store, policy, now, stamp)
        auth_sess_save(d, store, now)
    auth_shared_mutate(mut, warn)
    return box["result"]


def auth_check(token, policy, stamp, touch=True, warn=None):
    import time
    if not token:
        return False, 0
    box = {"ok": False, "renew": False, "age": 0}
    def mut(d):
        now = time.time()
        store = auth_sess_load(d)
        ok, renew, age = sess_check(store, token, policy, now, stamp, touch)
        legacy = d["sessions"].get(token)
        if (not ok and token not in d["meta"] and isinstance(legacy, (int, float))
                and not isinstance(legacy, bool) and legacy > now):
            d["sessions"].pop(token, None)
            store[sess_digest(token)] = {"idle": now + policy["idle"], "abs": 0, "born": now, "renew": now,
                                         "stamp": stamp, "ip": ""}
            ok, renew, age = True, True, int(policy["idle"])
        box.update(ok=ok, renew=renew, age=age)
        auth_sess_save(d, store, now)
    auth_shared_mutate(mut, warn)
    return box["ok"], (box["age"] if box["ok"] and box["renew"] else 0)


def auth_revoke_all(warn=None):
    box = {"n": 0}
    def mut(d):
        box["n"] = len(d["sessions"])
        d["sessions"] = {}
        d["meta"] = {}
    auth_shared_mutate(mut, warn)
    return box["n"]


def auth_lock_wait(ip, wan=False, warn=None):
    import time
    box = {"wait": 0.0}
    def mut(d):
        now = time.time()
        d.setdefault("lock", {})
        wait = lock_wait(d["lock"], ip, now, wan)
        legacy = d["locked"].get(ip)
        if isinstance(legacy, (int, float)) and not isinstance(legacy, bool) and legacy > now:
            wait = max(wait, legacy - now)
        box["wait"] = wait
    auth_shared_mutate(mut, warn)
    return box["wait"]


def auth_lock_fail(ip, wan=False, warn=None):
    import time
    box = {"wait": 0.0, "wan": 0}
    def mut(d):
        now = time.time()
        d.setdefault("lock", {})
        wait = lock_fail(d["lock"], ip, now, wan)
        if wait > 0:
            d["locked"][ip] = now + wait
        box["wait"] = wait
        box["wan"] = len(d["lock"].get("wan", ()))
    auth_shared_mutate(mut, warn)
    return box["wait"], box["wan"]


def auth_lock_ok(ip, warn=None):
    def mut(d):
        d.setdefault("lock", {})
        lock_ok(d["lock"], ip)
        d["failures"].pop(ip, None)
        d["locked"].pop(ip, None)
    auth_shared_mutate(mut, warn)


def login_ui_html(input_id, nonce=""):
    import json
    attr = ' nonce="%s"' % nonce if nonce else ""
    css = (
        ".pw-wrap{position:relative;display:block}"
        ".pw-wrap>input{box-sizing:border-box;width:100%;padding-right:2.7rem}"
        ".pw-wrap>.pw-eye{position:absolute!important;top:50%!important;right:.3rem!important;transform:translateY(-50%)!important;"
        "width:2.1rem!important;height:2.1rem!important;min-width:0!important;min-height:0!important;margin:0!important;padding:0!important;"
        "border:0!important;border-radius:4px!important;background:transparent!important;color:inherit!important;opacity:.7;"
        "cursor:pointer;box-shadow:none!important;filter:none!important;text-shadow:none!important;text-transform:none!important;"
        "letter-spacing:0!important;font-size:1rem!important;line-height:1!important;display:flex!important;align-items:center!important;"
        "justify-content:center!important}"
        ".pw-wrap>.pw-eye:hover,.pw-wrap>.pw-eye:focus-visible{opacity:1;background:rgba(127,127,127,.2)!important;box-shadow:none!important;filter:none!important}"
        ".pw-wrap>.pw-eye:active{transform:translateY(-50%)!important}"
        ".pw-eye svg{width:1.25rem;height:1.25rem;fill:none;stroke:currentColor;stroke-width:2;stroke-linecap:round;"
        "stroke-linejoin:round;pointer-events:none}"
        ".pw-eye .pw-off{display:none}"
        '.pw-eye[aria-pressed="true"] .pw-on{display:none}'
        '.pw-eye[aria-pressed="true"] .pw-off{display:block}'
    )
    skin = (
        ".lg-screen{position:fixed;inset:0;z-index:9999;display:flex;flex-direction:column;align-items:center;justify-content:center;"
        "gap:14px;box-sizing:border-box;padding:24px 16px 56px;background:#070b13;color:#e6edf6;"
        "font-family:'Readex Pro',Arial,Helvetica,sans-serif}"
        ".lg-screen.hidden,.lg-screen[hidden]{display:none}"
        ".lg-card{box-sizing:border-box;width:100%;max-width:320px;margin:0;padding:25.6px 22.4px 19.2px;background:#121a29;"
        "border:1px solid #2c3d5a;border-radius:10px;box-shadow:0 12px 40px rgba(0,0,0,.5);display:flex;flex-direction:column;"
        "gap:12px;text-align:center}"
        ".lg-form{margin:0;padding:0;display:flex;flex-direction:column;gap:12px}"
        ".lg-title{margin:0 0 4px;padding:0;font-family:inherit;font-size:18.4px;font-weight:700;line-height:1.2;"
        "letter-spacing:.02em;color:#ffd040;text-shadow:none}"
        "input.lg-in{box-sizing:border-box;width:100%;min-height:0;height:auto;margin:0;padding:9.6px 11.2px;font-family:inherit;"
        "font-size:15.2px;line-height:1.2;background:#0a1020;color:#fff;border:1px solid #2c3d5a;border-radius:6px;outline:none}"
        "input.lg-in:focus,input.lg-in:focus-visible{border-color:#ffd040;outline:none}"
        "button.lg-btn{box-sizing:border-box;width:100%;min-height:0;margin:0;padding:10.4px;font-family:inherit;font-size:14.4px;"
        "font-weight:700;line-height:1.2;letter-spacing:0;text-transform:none;background:#ffd040;color:#1a1300;border:0;"
        "border-radius:6px;cursor:pointer;box-shadow:none;text-shadow:none;filter:none;transition:none}"
        "button.lg-btn:hover:not(:disabled){background:#ffd040;color:#1a1300;filter:brightness(1.08);box-shadow:none}"
        "button.lg-btn:disabled{opacity:.5;cursor:default}"
        ".lg-msg{min-height:17.6px;margin:0;font-size:12.8px;line-height:1.3;color:#ff5d73;text-align:center}"
        ".lg-note{margin:0;max-width:300px;font-size:12.5px;color:#ff5d73}.lg-note:empty{display:none}"
        "button.lg-link{width:auto;min-height:0;margin:0 auto;padding:3.2px 8px;background:none;border:0;box-shadow:none;"
        "color:#8aa0bf;font-family:inherit;font-size:12.8px;text-decoration:underline;text-transform:none;letter-spacing:0;cursor:pointer}"
        ".lg-license{position:absolute;left:0;right:0;bottom:14px;text-align:center;font-size:11.5px;letter-spacing:.04em;color:#7d8aa0}"
        ".lg-license a{color:#6cb6ff}"
    )
    js = (
        "(function(){var ID=" + json.dumps(input_id).replace("</", "<\\/") + ";"
        "function go(){var input=document.getElementById(ID);if(!input||input.getAttribute('data-pw-eye'))return;"
        "input.setAttribute('data-pw-eye','1');"
        "var wrap=document.createElement('span');wrap.className='pw-wrap';"
        "input.parentNode.insertBefore(wrap,input);wrap.appendChild(input);"
        "var b=document.createElement('button');b.type='button';b.className='pw-eye';"
        "b.innerHTML='<svg class=\"pw-on\" viewBox=\"0 0 24 24\" aria-hidden=\"true\"><path d=\"M1 12s4-7 11-7 11 7 11 7-4 7-11 7S1 12 1 12z\"/>"
        "<circle cx=\"12\" cy=\"12\" r=\"3\"/></svg><svg class=\"pw-off\" viewBox=\"0 0 24 24\" aria-hidden=\"true\">"
        "<path d=\"M17.9 17.9A10.9 10.9 0 0 1 12 19C5 19 1 12 1 12a18.5 18.5 0 0 1 5.1-5.9M9.9 5.1A10.9 10.9 0 0 1 12 5c7 0 11 7 11 7"
        "a18.5 18.5 0 0 1-2.2 3.2M14.1 14.1a3 3 0 1 1-4.2-4.2\"/><path d=\"M1 1l22 22\"/></svg>';"
        "function show(on){input.type=on?'text':'password';b.setAttribute('aria-pressed',on?'true':'false');"
        "var t=on?'Hide password':'Show password';b.setAttribute('aria-label',t);b.title=t;}"
        "show(false);"
        "b.addEventListener('mousedown',function(e){e.preventDefault();});"
        "b.addEventListener('click',function(){show(input.type==='password');input.focus();});"
        "if(input.form)input.form.addEventListener('submit',function(){show(false);});"
        "document.addEventListener('visibilitychange',function(){if(document.hidden)show(false);});"
        "window.addEventListener('pagehide',function(){show(false);});"
        "wrap.appendChild(b);}"
        "if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',go);else go();})();"
    )
    return "<style%s>%s</style><script%s>%s</script>" % (attr, skin + css, attr, js)


def login_ui_inject(html, input_id, nonce=""):
    head, sep, tail = html.rpartition("</body>")
    if not sep:
        return html
    return head + login_ui_html(input_id, nonce) + sep + tail


def login_focus_inject(html, input_id, nonce=""):
    import json
    attr = ' nonce="%s"' % nonce if nonce else ""
    js = (
        "(function(){var ID=" + json.dumps(input_id).replace("</", "<\\/") + ";"
        "function go(){var input=document.getElementById(ID);if(!input||input.getAttribute('data-lg-focus'))return;"
        "input.setAttribute('data-lg-focus','1');var shown=false;"
        "function check(){var vis=input.getClientRects().length>0&&!input.disabled;"
        "if(vis&&!shown&&document.activeElement!==input){try{input.focus({preventScroll:true});}catch(e){input.focus();}}"
        "shown=vis;}"
        "var o=new MutationObserver(check);"
        "for(var el=input;el&&el.nodeType===1;el=el.parentElement)"
        "o.observe(el,{attributes:true,attributeFilter:['hidden','class','style']});"
        "window.addEventListener('pageshow',function(){shown=false;check();});check();}"
        "if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',go);else go();})();"
    )
    head, sep, tail = html.rpartition("</body>")
    if not sep:
        return html
    return head + "<script%s>%s</script>" % (attr, js) + sep + tail


def _parse_ip(text):
    import ipaddress
    try:
        ip = ipaddress.ip_address(str(text).strip().strip("[]"))
    except ValueError:
        return None
    return ip.ipv4_mapped or ip if ip.version == 6 else ip


def tls_lan_ips():
    import re
    import socket
    import subprocess
    ips = set()
    try:
        r = subprocess.run(["hostname", "-I"], capture_output=True, text=True, timeout=3)
        ips.update(x for x in r.stdout.split() if re.fullmatch(r"\d+\.\d+\.\d+\.\d+", x))
    except (OSError, subprocess.TimeoutExpired):
        pass
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("192.0.2.1", 9))
        ips.add(s.getsockname()[0])
        s.close()
    except OSError:
        pass
    ips.add("127.0.0.1")
    return sorted(ips)


def tls_ensure_cert(tls_dir, fallback_name, log=None):
    import os
    import re
    import shutil
    import socket
    import subprocess
    say = log or (lambda msg, level="info": None)
    cert, key = os.path.join(tls_dir, "cert.pem"), os.path.join(tls_dir, "key.pem")
    if os.path.exists(cert) and os.path.exists(key):
        return True
    openssl = shutil.which("openssl")
    if not openssl:
        say("openssl not found: can't create the HTTPS certificate", "err")
        return False
    host = socket.gethostname().split(".")[0]
    if not re.match(r"^[A-Za-z0-9][A-Za-z0-9-]{0,62}$", host):
        host = fallback_name
    try:
        os.makedirs(tls_dir, mode=0o700, exist_ok=True)
        os.chmod(tls_dir, 0o700)
    except OSError as exc:
        say("Can't create %s: %s" % (tls_dir, exc), "err")
        return False
    san = ",".join(["DNS:%s" % host, "DNS:%s.local" % host] + ["IP:%s" % ip for ip in tls_lan_ips()])
    key_tmp, cert_tmp = key + ".tmp", cert + ".tmp"
    cmd = [openssl, "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1", "-nodes",
           "-keyout", key_tmp, "-out", cert_tmp, "-days", "3650", "-subj", "/CN=%s" % host,
           "-addext", "subjectAltName=%s" % san]
    old_umask = os.umask(0o077)
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    except (subprocess.SubprocessError, OSError) as exc:
        say("openssl failed: %s" % exc, "err")
        return False
    finally:
        os.umask(old_umask)
    if r.returncode != 0 or not (os.path.exists(key_tmp) and os.path.exists(cert_tmp)):
        say("openssl failed: %s" % r.stderr.strip()[:300], "err")
        for p in (key_tmp, cert_tmp):
            try:
                os.remove(p)
            except OSError:
                pass
        return False
    os.chmod(key_tmp, 0o600)
    os.chmod(cert_tmp, 0o644)
    os.replace(key_tmp, key)
    os.replace(cert_tmp, cert)
    say("Created a self-signed HTTPS certificate for %s (%s)" % (host, san), "ok")
    return True


def tls_node_dir(node_dir, sources, fallback_name, log=None):
    import fcntl
    import os
    import ssl
    say = log or (lambda msg, level="info": None)
    cert, key = os.path.join(node_dir, "cert.pem"), os.path.join(node_dir, "key.pem")
    try:
        os.makedirs(os.path.dirname(node_dir), mode=0o700, exist_ok=True)
        lock = os.open(node_dir + ".lock", os.O_RDWR | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0), 0o600)
    except OSError as exc:
        say("Can't prepare the node certificate in %s: %s" % (node_dir, exc), "err")
        return None
    try:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if os.path.exists(cert) and os.path.exists(key):
            return node_dir
        os.makedirs(node_dir, mode=0o700, exist_ok=True)
        os.chmod(node_dir, 0o700)
        for src in sources:
            s_cert, s_key = os.path.join(src, "cert.pem"), os.path.join(src, "key.pem")
            if not (os.path.isfile(s_cert) and os.path.isfile(s_key)):
                continue
            try:
                ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER).load_cert_chain(s_cert, s_key)
                with open(s_key, "rb") as fh:
                    key_data = fh.read()
                with open(s_cert, "rb") as fh:
                    cert_data = fh.read()
            except (ssl.SSLError, OSError):
                continue
            for path, data, mode in ((key, key_data, 0o600), (cert, cert_data, 0o644)):
                tmp = path + ".adopt"
                fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0), mode)
                with os.fdopen(fd, "wb") as fh:
                    fh.write(data)
                    fh.flush()
                    os.fsync(fh.fileno())
                os.chmod(tmp, mode)
                os.replace(tmp, path)
            say("The node's HTTPS certificate is now the one from %s" % src, "ok")
            return node_dir
        if tls_ensure_cert(node_dir, fallback_name, log):
            return node_dir
        return None
    except OSError as exc:
        say("Can't prepare the node certificate in %s: %s" % (node_dir, exc), "err")
        return None
    finally:
        os.close(lock)


def tls_set_aside(tls_dir, log=None):
    import os
    import time
    say = log or (lambda msg, level="info": None)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    for name in ("cert.pem", "key.pem"):
        p = os.path.join(tls_dir, name)
        if os.path.exists(p):
            try:
                os.replace(p, "%s.%s.bad" % (p, stamp))
            except OSError as exc:
                say("Can't move %s aside: %s" % (p, exc), "err")
                return False
    return True


def tls_context(tls_dir):
    import os
    import ssl
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.load_cert_chain(os.path.join(tls_dir, "cert.pem"), os.path.join(tls_dir, "key.pem"))
    return ctx


def tls_redirect(sock, port):
    import re
    data = b""
    try:
        sock.settimeout(5)
        while b"\r\n\r\n" not in data and len(data) < 8192:
            chunk = sock.recv(2048)
            if not chunk:
                break
            data += chunk
    except OSError:
        return
    lines = data.decode("latin-1", "replace").split("\r\n")
    parts = lines[0].split(" ") if lines else []
    path = parts[1] if len(parts) >= 2 and parts[1].startswith("/") else "/"
    if any(c in path for c in "\r\n ") or path.startswith("//"):
        path = "/"
    host = ""
    for ln in lines[1:]:
        k, _, v = ln.partition(":")
        if k.strip().lower() == "host":
            host = v.strip()
            break
    if not re.match(r"^[A-Za-z0-9.\-]{1,253}(?::\d{1,5})?$|^\[[0-9A-Fa-f:.]{2,45}\](?::\d{1,5})?$", host):
        ips = [ip for ip in tls_lan_ips() if not ip.startswith("127.")] or ["127.0.0.1"]
        host = "%s:%d" % (ips[0], port)
    body = b"This page is served over HTTPS.\r\n"
    resp = ("HTTP/1.1 301 Moved Permanently\r\nLocation: https://%s%s\r\n"
            "Content-Type: text/plain\r\nContent-Length: %d\r\nConnection: close\r\n\r\n"
            % (host, path, len(body))).encode("latin-1") + body
    try:
        sock.sendall(resp)
    except OSError:
        pass


def tls_finish_request(server, request, client_address, port, plain_loopback=True):
    import ipaddress
    import socket
    import ssl
    if getattr(server, "ssl_ctx", None) is None:
        server.RequestHandlerClass(request, client_address, server)
        return
    try:
        request.settimeout(10)
        first = request.recv(1, socket.MSG_PEEK)
    except OSError:
        return
    if not first:
        return
    if first[0] != 0x16:
        local = False
        if plain_loopback and client_address:
            try:
                ip = ipaddress.ip_address(str(client_address[0]).split("%")[0])
                local = (ip.ipv4_mapped or ip).is_loopback if ip.version == 6 else ip.is_loopback
            except ValueError:
                local = False
        if not local:
            tls_redirect(request, port)
            return
        request.settimeout(None)
        server.RequestHandlerClass(request, client_address, server)
        return
    try:
        tls = server.ssl_ctx.wrap_socket(request, server_side=True)
    except (ssl.SSLError, OSError):
        return
    try:
        tls.settimeout(None)
        server.RequestHandlerClass(tls, client_address, server)
    finally:
        try:
            tls.close()
        except OSError:
            pass


def tls_start(server, enabled, tls_dir, fallback_name, log=None):
    import ssl
    say = log or (lambda msg, level="info": None)
    server.ssl_ctx = None
    if not enabled:
        return ""
    if tls_ensure_cert(tls_dir, fallback_name, log):
        try:
            server.ssl_ctx = tls_context(tls_dir)
        except (ssl.SSLError, OSError) as exc:
            say("HTTPS certificate could not be loaded (%s); making a new one" % exc, "err")
            if tls_set_aside(tls_dir, log) and tls_ensure_cert(tls_dir, fallback_name, log):
                try:
                    server.ssl_ctx = tls_context(tls_dir)
                except (ssl.SSLError, OSError) as exc2:
                    say("The new HTTPS certificate could not be loaded either (%s); serving plain HTTP" % exc2, "err")
            else:
                say("No new HTTPS certificate; serving plain HTTP", "err")
    else:
        say("No HTTPS certificate; serving plain HTTP", "err")
    if server.ssl_ctx is None:
        return ("HTTPS is on in Setup but could not start, so this page is not encrypted and the password "
                "is sent in plain text. See the log.")
    return ""


def tls_secure(connection, headers=None, proxied=False):
    import ssl
    if isinstance(connection, ssl.SSLSocket):
        return True
    return bool(proxied and headers is not None and headers.get("X-Forwarded-Proto", "").strip().lower() == "https")


_AUTH_ACCOUNT = "root"
_crypt = CryptCheck(lambda text: log_event(text, "warn"))
_SESSION_COOKIE_NAME = "asl_dvs_session"
_SESS_POLICY = sess_policy("standard")
_SHARED_AUTH_DIR = "/run/asl_dvs"
_sess_local = threading.local()
_stamp_cache = [0.0, ""]
_TAILNET = ipaddress.ip_network("100.64.0.0/10")
_PROXY_HEADERS = ("Forwarded", "X-Forwarded-For", "X-Real-IP", "CF-Connecting-IP", "Tailscale-Funnel-Request")


def _verify_root_password(password):
    return verify_password(password, _AUTH_ACCOUNT, _crypt, lambda text: log_event(text, "warn"), fallback=False)


def _pw_stamp():
    now = time.time()
    if now - _stamp_cache[0] > 5:
        try:
            hashed = read_shadow_hash(_AUTH_ACCOUNT)
        except Exception:
            hashed = None
        if hashed is not None:
            _stamp_cache[0] = now
            _stamp_cache[1] = sess_stamp(hashed)
    return _stamp_cache[1] or None


def _auth_warn(message):
    log_event(message, "warn")


def _issue_session():
    return auth_issue(_SESS_POLICY, _pw_stamp() or "", _auth_warn)


def _check_session(token, touch=True):
    _sess_local.renew = 0
    ok, age = auth_check(token, _SESS_POLICY, _pw_stamp(), touch, _auth_warn)
    if ok and age:
        _sess_local.renew = age
    return ok


def _revoke_all_sessions():
    return auth_revoke_all(_auth_warn)


def _lockout_remaining(ip, wan=False):
    return auth_lock_wait(ip, wan, _auth_warn)


def _record_failure(ip, wan=False):
    wait, _n = auth_lock_fail(ip, wan, _auth_warn)
    if wait > 0:
        log_event("Auth: %s locked out for %ds after repeated failed attempts" % (ip, int(wait)), "warn")


def _record_success(ip):
    auth_lock_ok(ip, _auth_warn)


def _is_lan(text):
    ip = _parse_ip(text)
    if ip is None:
        return False
    return ip.is_private or ip.is_loopback or ip.is_link_local or (ip.version == 4 and ip in _TAILNET)


class SettingsError(Exception):
    pass


SETTINGS_LOCK = threading.Lock()
_SETTINGS = {"now": None}
CALL_RE = re.compile(r"^(?=.*[A-Z])(?=.*[0-9])[A-Z0-9]{3,8}(?:/[A-Z0-9]{1,3})?$")


DVS_MODES = ("DMR", "STFU", "YSF", "P25", "NXDN", "DSTAR")
MODE_LABEL = {"DSTAR": "D-STAR", "ZELLO": "Zello"}
DSTAR_BASE_LEN = 6
SVX_TG_MAX = 10 ** 9
ZELLO_CHAN_MAX = 128
_ZELLO_CHAN_BAD = re.compile(r"[\x00-\x1f\x7f|]")
BLANK_NAME, BLANK_ADDR = "blank", "000000"
TX_NODE = ""
_DMR_ADDR_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9.-]{0,252}:\d{1,5}$")
_CALL_TRIM = re.compile(r"[\x00-\x1f\x7f]")
_M17_REF_RE = re.compile(r"[A-Z0-9][A-Z0-9-]{0,15}")
_GAIN_TOKEN_RE = re.compile(r"(rx|tx)=(-?\d+)")


def _label(value, fallback):
    s = _CALL_TRIM.sub(" ", str(value or "")).replace("|", "/").strip().lstrip("#;").strip()[:40]
    return s or fallback


def _server_key(name):
    return name.upper().replace(" ", "_").replace("+", "PLUS")


def _mode_of(value):
    m = str(value or "").strip().upper().replace("-", "")
    if m.startswith("ECHO"):
        return "EchoLink"
    if m in ("ASL", "M17", "SVX", "ZELLO") or m in DVS_MODES:
        return m
    raise ValueError(f"Unknown mode {str(value)[:20]!r}")


def _clean_tg(value, mode):
    tg = str(value or "").strip()
    if not tg:
        raise ValueError(f"{MODE_LABEL.get(mode, mode)}: the talkgroup or address is empty")
    if len(tg) > 64 or _CALL_TRIM.search(tg) or "|" in tg:
        raise ValueError(f"{MODE_LABEL.get(mode, mode)} {tg[:20]}: up to 64 characters, with no | or control characters")
    return tg


def dstar_tune_str(value):
    tg = str(value or "").strip().upper()
    if " " in tg:
        base, _, mod = tg.rpartition(" ")
        if len(mod) == 1 and mod.isalpha():
            tg = base.strip().ljust(DSTAR_BASE_LEN) + mod + "L"
    elif len(tg) >= 2 and tg[-1] != "L":
        tg += "L"
    elif 5 <= len(tg) < 8:
        tg = tg[:-2].strip().ljust(DSTAR_BASE_LEN) + tg[-2] + "L"
    m = re.fullmatch(r"([A-Z0-9]{3,6}) *([A-Z])L", tg)
    if not m:
        raise ValueError(f"D-STAR {str(value).strip()[:20]}: a reflector or gateway and its module, for example REF001 C")
    return m.group(1).ljust(DSTAR_BASE_LEN) + m.group(2) + "L"


def _norm_m17_fav(f):
    ref, _, mod = str(f.get("num", "")).strip().upper().partition(" ")
    mod = mod.strip() or str(f.get("module", "")).strip().upper() or "@ALL"
    if mod == "ALL":
        mod = "@ALL"
    if not _M17_REF_RE.fullmatch(ref):
        raise ValueError("M17 reflector must look like M17-USA (letters, digits and dashes, up to 16)")
    if mod != "@ALL" and not re.fullmatch(r"[A-Z]", mod):
        raise ValueError(f"M17 module for {ref} must be a letter A-Z or @ALL")
    out = {"mode": "M17", "num": ref, "module": mod, "label": _label(f.get("label"), f"M17 {ref} {mod}")}
    ip = str(f.get("ip", "") or "").strip()
    if ip and ip != BLANK_ADDR and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.:-]{0,252}", ip):
        out["ip"] = ip
    return out


def _norm_gain(value):
    try:
        v = int(round(float(str(value).strip())))
    except OverflowError:
        raise ValueError("gains must be -12 to +12 dB")
    if not -12 <= v <= 12:
        raise ValueError("gains must be -12 to +12 dB")
    return v


def _norm_gain_opt(value):
    if value is None or str(value).strip() == "":
        return None
    return _norm_gain(value)


def _norm_fav(f, nets=None):
    out = _norm_fav_core(f, nets)
    if isinstance(f, dict):
        for k in ("rx_gain_db", "tx_gain_db"):
            g = _norm_gain_opt(f.get(k))
            if g is not None:
                out[k] = g
    return out


def _norm_fav_core(f, nets=None):
    if not isinstance(f, dict):
        raise ValueError("bad favorite")
    mode = _mode_of(f.get("mode", "ASL") or "ASL")
    if mode == "M17":
        return _norm_m17_fav(f)
    if mode == "SVX":
        num = str(f.get("num", "")).strip()
        if not num.isdigit() or not 0 < int(num) < SVX_TG_MAX:
            raise ValueError("SVX talkgroup must be digits, 1 to 999999999")
        return {"mode": "SVX", "num": str(int(num)), "label": _label(f.get("label"), f"SVX TG {int(num)}")}
    if mode == "ZELLO":
        chan = str(f.get("num", "") or "").strip()
        if not chan or len(chan) > ZELLO_CHAN_MAX or _ZELLO_CHAN_BAD.search(chan) or _GAIN_TOKEN_RE.fullmatch(chan):
            raise ValueError(f"Zello channel: 1 to {ZELLO_CHAN_MAX} characters, with no | or control characters")
        return {"mode": "ZELLO", "num": chan, "label": _label(f.get("label"), f"Zello {chan}")}
    if mode in DVS_MODES:
        tg = _clean_tg(f.get("num"), mode)
        if mode == "DSTAR":
            tg = dstar_tune_str(tg)
        out = {"mode": mode, "num": tg}
        if mode == "DMR":
            net = str(f.get("net", "") or "").strip()
            if not net:
                raise ValueError(f"DMR {tg}: pick its network")
            if nets is not None:
                hit = next((n for n in nets if n["name"].lower() == net.lower()), None)
                if hit is None:
                    raise ValueError(f"DMR {tg}: network {net} is not in the DMR network list")
                net = hit["name"]
            out["net"] = net
        out["label"] = _label(f.get("label"), fav_name(out))
        return out
    num = str(f.get("num", "")).strip()
    if not num.isdigit() or int(num) <= 0 or len(num) > (6 if mode == "EchoLink" else 7):
        raise ValueError(f"{mode} number must be digits ({'up to 6' if mode == 'EchoLink' else 'up to 7'})")
    if mode == "ASL" and num == TX_NODE:
        raise ValueError(f"Node {TX_NODE} is the transmit node, not a favorite")
    return {"mode": mode, "num": str(int(num)), "label": _label(f.get("label"), f"{mode} {int(num)}")}


def _norm_net(n):
    if not isinstance(n, dict):
        raise ValueError("bad DMR network")
    name = _CALL_TRIM.sub(" ", str(n.get("name", "") or "")).strip()
    if not name or len(name) > 24 or any(c in name for c in "|[]#;="):
        raise ValueError("A DMR network needs a name: up to 24 characters, with no | [ ] # ; =")
    addr = str(n.get("address", "") or "").strip()
    if not _DMR_ADDR_RE.fullmatch(addr) or not 0 < int(addr.rsplit(":", 1)[1]) < 65536:
        raise ValueError(f"{name}: the address must be host:port, for example tgif.network:62031")
    pw = str(n.get("password", "") or "").strip()
    if not pw:
        raise ValueError(f"{name}: the network needs its password")
    if len(pw) > 64 or _CALL_TRIM.search(pw) or "|" in pw:
        raise ValueError(f"{name}: the password must be up to 64 characters, with no |")
    url = str(n.get("url", "") or "").strip()
    if url and (not url.startswith(("http://", "https://")) or len(url) > 200 or "|" in url or _CALL_TRIM.search(url)):
        raise ValueError(f"{name}: the network link must start with http:// or https://")
    return {"name": name, "password": pw, "address": addr, "url": url}


def nets_public(nets):
    return [{"name": n["name"], "address": n["address"], "url": n["url"], "has_password": bool(n["password"])} for n in nets]


def fav_target(f):
    if f["mode"] == "M17":
        return f"{f['num']}|{f['module']}"
    if f["mode"] == "SVX":
        return f"SVX|{f['num']}"
    if f["mode"] == "ZELLO":
        return f"ZELLO|{f['num']}"
    if f["mode"] in DVS_MODES:
        return f"{f['mode']}|{f.get('net', '')}|{f['num']}"
    return f["num"] if f["mode"] == "ASL" else "3" + f["num"].zfill(6)


def fav_name(f):
    if f["mode"] == "ZELLO":
        return f"Zello {f['num']}"
    if f["mode"] == "DMR":
        return f"DMR {f.get('net', '')} {f['num']}"
    if f["mode"] == "DSTAR":
        return "D-STAR " + " ".join(f["num"].split())
    return f"{f['mode']} {f['num']}" + (f" {f['module']}" if f["mode"] == "M17" else "")


def parse_fav_conf(text, fav_limit=FAV_MAX, net_limit=DMR_NET_MAX):
    nets, cfg, bad, rows = [], {}, [], []
    section = ""
    for no, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#") or line.startswith(";"):
            continue
        if line.startswith("[") and "]" in line and "|" not in line:
            section = line[1:line.index("]")].strip().upper()
            continue
        if section == "CONFIG":
            if "=" in line:
                k, _, v = line.partition("=")
                cfg[k.strip().lower()] = v.strip()
            continue
        if "|" not in line:
            continue
        parts = [p.strip() for p in line.split("|")]
        if section == "DMR_SERVERS":
            if len(parts) < 3:
                continue
            try:
                n = _norm_net({"name": parts[0], "password": parts[1], "address": parts[2],
                               "url": parts[3] if len(parts) > 3 else ""})
            except ValueError as exc:
                bad.append(f"line {no}: {exc}")
                continue
            if any(x["name"].lower() == n["name"].lower() for x in nets):
                bad.append(f"line {no}: network {n['name']} is listed twice")
            elif len(nets) < net_limit:
                nets.append(n)
            continue
        gains = {}
        kept = []
        for p in parts:
            m = _GAIN_TOKEN_RE.fullmatch(p)
            if m:
                gains[m.group(1) + "_gain_db"] = m.group(2)
            else:
                kept.append(p)
        parts = kept
        if len(parts) < 2:
            continue
        name, val = parts[0], parts[1]
        if not name or name.lower() == BLANK_NAME or val in ("", BLANK_ADDR):
            continue
        if section.startswith("DMR_"):
            f = {"mode": "DMR", "num": val, "label": name, "key": section[4:]}
        elif section in ("ASL", "ECHO"):
            f = {"mode": "ASL" if section == "ASL" else "EchoLink", "num": val, "label": name}
        elif (section in DVS_MODES and section != "DMR") or section in ("SVX", "ZELLO"):
            f = {"mode": section, "num": val, "label": name}
        elif section == "M17":
            if len(parts) >= 4:
                f = {"mode": "M17", "num": parts[1], "module": parts[2] or "@ALL", "ip": parts[3], "label": name}
            else:
                f = {"mode": "M17", "num": name, "module": "@ALL", "ip": val, "label": name}
        else:
            continue
        f.update(gains)
        rows.append((no, f))
    keys = {_server_key(n["name"]): n["name"] for n in nets}
    favs, seen, more = [], set(), 0
    for no, f in rows:
        if "key" in f:
            key = f.pop("key")
            if key not in keys:
                bad.append(f"line {no}: [DMR_{key}] has no network in [DMR_SERVERS]")
                continue
            f["net"] = keys[key]
        try:
            f = _norm_fav(f, nets)
        except ValueError as exc:
            bad.append(f"line {no}: {exc}")
            continue
        t = fav_target(f)
        if t in seen:
            continue
        seen.add(t)
        if len(favs) < fav_limit:
            favs.append(f)
        else:
            more += 1
    return {"favs": favs, "nets": nets, "cfg": cfg, "bad": bad, "more": more}


def blank_net(name, server, prefix):
    return {"name": name, "password": "", "address": "%s:%d" % (server, NET_PORT), "url": "", "prefix": prefix, "on": True, "node": "", "level": 0, "help": dict.fromkeys(HELPS, True)}


def bm_net():
    return blank_net(BM_NAME, BM_SERVERS[2], 0)


def default_settings():
    return {"server": {"https": True, "allow_wan": False},
            "radio": {"freq": "438.800", "cc": 1, "power": 0, "call": "", "id": "", "suffix": "01", "nxid": "", "nxend": "", "m17end": "", "cwid": 10, "limit": 180},
            "nets": [bm_net(), blank_net("TGIF", "tgif.network", TGIF_PREFIX), bridge_net(YSF), *[bridge_net(bridge, False) for bridge in BRIDGES[1:]]],
            "favs": [{"label": label, "num": num, "net": BM_NAME} for label, num in (
                ("USA", "3100"), ("North America", "93"), ("Worldwide", "91"), ("Parrot (echo test)", "9990#"))],
            "tunes": [], "open": "", "node_skip": [], "edits": [], "repeaters": [], "ids_daily": True, "slow": "auto", "levels": {bridge.name: 0 for bridge in BRIDGES if bridge.level}, "helps": {bridge.name: dict.fromkeys(HELPS, True) for bridge in BRIDGES if bridge.level}, "tone": dict.fromkeys(TONES, 0)}


def _text(value, limit=200):
    if isinstance(value, bool) or not isinstance(value, (str, int, float)):
        return ""
    return str(value).strip()[:limit]


def _choice(value, allowed, what):
    if isinstance(value, bool):
        raise SettingsError("Pick %s from the list." % what)
    try:
        value = int(value)
    except (TypeError, ValueError, OverflowError):
        raise SettingsError("Pick %s from the list." % what)
    if value not in allowed:
        raise SettingsError("Pick %s from the list." % what)
    return value


def check_freq(value):
    text = _text(value, 20)
    if not re.match(r"^\d{3}(?:\.\d{1,5})?$", text):
        raise SettingsError("Type the frequency in MHz, for example 438.800.")
    try:
        mhz = Decimal(text)
    except InvalidOperation:
        raise SettingsError("Type the frequency in MHz, for example 438.800.")
    if not any(low <= mhz <= high for low, high in BANDS):
        raise SettingsError("The DM-1701 covers 136-174 and 400-480 MHz.")
    whole, _, part = text.partition(".")
    return whole + "." + part.ljust(3, "0")


def check_radio(body, cur):
    new = dict(cur)
    if "freq" in body:
        new["freq"] = check_freq(body["freq"])
    if "cc" in body:
        new["cc"] = _choice(body["cc"], range(16), "the color code")
    if "power" in body:
        new["power"] = _choice(body["power"], range(len(POWERS)), "the transmit power")
    if "cwid" in body:
        new["cwid"] = _choice(body["cwid"], CW_MINUTES, "how often the call sign is sent")
    if "limit" in body:
        new["limit"] = _choice(body["limit"], LIMITS, "the longest transmission")
    if "call" in body:
        call = _text(body["call"], 20).upper()
        if not CALL_RE.match(call):
            raise SettingsError("Type your call sign, letters and numbers only.")
        new["call"] = call
    if "id" in body:
        did = _text(body["id"], 20)
        if not re.match(r"^[1-9][0-9]{6}$", did):
            raise SettingsError("Your DMR ID has 7 digits. Put the hotspot number in its own box.")
        new["id"] = did
    if "suffix" in body:
        suffix = _text(body["suffix"], 4)
        if not re.match(r"^[0-9]{1,2}$", suffix) or not int(suffix):
            raise SettingsError("The hotspot number is 01 to 99.")
        new["suffix"] = suffix.zfill(2)
    if "nxid" in body:
        nxid = _text(body["nxid"], 20)
        if nxid and (not re.match(r"^[0-9]{1,5}$", nxid) or not 0 < int(nxid) <= NX_LAST):
            raise SettingsError("An NXDN ID is a number from 1 to %d. Leave the box empty to use the one listed for your call sign." % NX_LAST)
        new["nxid"] = nxid and str(int(nxid))
    for key, rule, wrong, what, room in NAME_ENDS:
        if key in body:
            end = _text(body[key], 20).upper().lstrip("-")
            if not re.fullmatch(rule, end):
                raise SettingsError(wrong)
            new[key] = end
        if new[key] and len(room_name(new, key)) > room:
            raise SettingsError("%s is too long for an %s room. Your call sign and the ending have room for %d characters, the dash included." % (room_name(new, key), what, room))
    return new


def bridge_net(bridge, on=True):
    return {"name": bridge.name, "password": "not-needed", "address": "127.0.0.1:%d" % bridge.udp, "url": "", "prefix": bridge.prefix, "on": on, "node": "", "level": 0, "help": dict.fromkeys(HELPS, True)}


def bridge_of(net):
    return next((bridge for bridge in BRIDGES if net.get("address") == "127.0.0.1:%d" % bridge.udp), None)


def bridge_named(name):
    return next((bridge for bridge in BRIDGES if bridge.name == name), None)


def bridge_row(settings, bridge):
    return next((net for net in settings["nets"] if bridge_of(net) is bridge), None)


def check_tg(value):
    text = _text(value, 12)
    if not re.match(r"^[0-9]{1,8}#?$", text) or not 0 < int(text.rstrip("#")) < 1 << 24:
        raise SettingsError("Type the talkgroup's number. For a private call put # after it, for example 9990#.")
    return str(int(text.rstrip("#"))) + ("#" if text.endswith("#") else "")


HELD = threading.local()


@contextlib.contextmanager
def settings_held(settings):
    was, HELD.settings = getattr(HELD, "settings", None), settings
    try:
        yield
    finally:
        HELD.settings = was


def repeaters():
    return (getattr(HELD, "settings", None) or settings_now())["repeaters"]


def repeater_call(at):
    return next((row["call"] for row in repeaters() if row["at"] == at), "")


def repeater_at(call):
    at = next((row["at"] for row in repeaters() if row["call"] == call), None)
    if at is None:
        raise SettingsError("%s is not one of your repeaters. Add it under Repeaters, on the %s card." % (call, DSTAR.name))
    return at


def repeater_link(name):
    return next((row["link"] for row in repeaters() if row["call"] == name[:-2]), "")


def put_repeater(rows, raw):
    raw = raw if isinstance(raw, dict) else {}
    call, link = _text(raw.get("call"), 10).upper(), raw.get("link")
    host = re.sub(r"^[a-z]+://", "", _text(raw.get("host"), 300).lower()).split("/")[0]
    if not re.fullmatch(STAR_CALL, call):
        raise SettingsError("Type the repeater's call sign, for example W1AW.")
    if link not in STAR_LINKS:
        raise SettingsError("Pick %s." % " or ".join(STAR_LINKS.values()))
    if host and (len(host) > 253 or not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]*[a-z0-9])?)+", host)):
        raise SettingsError("Type the repeater's address as a name or an IP address, without a port.")
    if not host and link != "REF":
        raise SettingsError("Type the address of %s. Only %s can find it by itself." % (call, STAR_LINKS["REF"]))
    old = next((row for row in rows if row["call"] == call), None)
    used = [row["at"] for row in rows if row is not old]
    free = [at for at in range(REPEATERS_MAX) if at not in used]
    if not free:
        raise SettingsError("The list holds %d repeaters." % REPEATERS_MAX)
    at = old["at"] if old else raw.get("at") if type(raw.get("at")) is int and raw["at"] in free else free[0]
    new = {"call": call, "link": link, "host": host, "at": at}
    return [new if row is old else row for row in rows] + ([] if old else [new])


def room_text(bridge, num):
    if bridge.words and num == ROOM_ECHO[0]:
        return ROOM_ECHO[1]
    at = int(num) - ROOM_FIRST if bridge.words and num.isdigit() else -1
    if not 0 <= at <= bridge.last - ROOM_FIRST:
        return num.zfill(bridge.digits)
    name = bridge.words.spell(at // 26)
    return "%s %s" % (name, ROOM_CHARS[at % 26]) if name else num


def room_num(bridge, text):
    said = _text(text, 20).upper() if bridge.words else ""
    found = re.fullmatch(r"(?P<room>%s)[ -]?(?P<module>[A-Z])" % bridge.words.form, said) if said else None
    if said == ROOM_ECHO[1] or not found or (bridge is DSTAR and re.fullmatch(STAR_CALL, said)):
        return ROOM_ECHO[0] if said == ROOM_ECHO[1] else text
    return str(ROOM_FIRST + bridge.words.count(re.fullmatch(bridge.words.form, found.group("room"))) * 26 + ROOM_CHARS.index(found.group("module")))


def pick_num(net, value):
    bridge = bridge_of(net) if net else None
    num = room_num(bridge, value) if bridge else value
    said = _text(num, 12).upper()
    if bridge and bridge.words:
        bare = re.fullmatch(bridge.words.form, said)
        if bare:
            raise SettingsError("Pick the module of %s." % bridge.words.spell(bridge.words.count(bare)))
        if not re.fullmatch("[0-9]{1,8}", said):
            raise SettingsError(bridge.rule)
    return check_tg(num)


def own_tg(net, num):
    bridge, rest = bridge_of(net), num - net["prefix"] * 1000000
    return rest if net["prefix"] and 0 <= rest <= (bridge.span if bridge else 999999) else None


def net_tg(net, tg):
    return tg if tg.endswith("#") else str(own_tg(net, int(tg)) or tg)


def tg_note(net, typed, tg):
    if tg != typed:
        return "%s is its number on the handheld." % typed
    bridge = bridge_of(net)
    if bridge:
        return "" if tg == OFF_TG or room_find(bridge, tg) or not rooms_now(bridge) else "It is not in the room list."
    short = re.match(r"^%d0([0-9]{4})$" % net["prefix"], tg)
    if net["prefix"] and short and int(short.group(1)):
        return "If you meant %s, type %d." % (tg_text(short.group(1).lstrip("0")), int(short.group(1)))
    return ""


def check_room(bridge, tg):
    if tg.endswith("#") or int(tg) > bridge.last or tg == OFF_TG or (bridge.words and room_text(bridge, tg) == tg):
        raise SettingsError(bridge.rule)
    return tg


def find_net(nets, name):
    name = str(name or "").strip().lower()
    return next((net for net in nets if net["name"].lower() == name), None)


def is_bm(net):
    return net["name"].lower().startswith("brandmeister") or net["address"].split(":")[0].endswith("brandmeister.network")


def is_tgif(net):
    return str(net.get("name") or "").lower().startswith("tgif") or ("." + _srv_host(net.get("address"))).endswith(".tgif.network")


def server_of(net):
    address = str(net.get("address") or "").lower()
    return "brandmeister.network" if ("." + address.rpartition(":")[0]).endswith(".brandmeister.network") else address


def by_server(nets):
    groups = OrderedDict()
    for net in nets:
        groups.setdefault(server_of(net), []).append(net)
    return list(groups.values())


def lent_prefixes(nets):
    on = [bridge_of(net) for net in nets if net.get("on") is not False]
    return OrderedDict([(bridge.prefix, bridge.name) for bridge in BRIDGES if bridge.lends and bridge not in on])


def kept_prefixes(nets):
    lent = lent_prefixes(nets)
    return OrderedDict([(TGIF_PREFIX, "TGIF")] + [(bridge.prefix, bridge.name) for bridge in BRIDGES if bridge.prefix not in lent])


def prefix_fits(net, prefix, nets):
    owner = bridge_of(net)
    if owner:
        return prefix == owner.prefix
    return prefix not in kept_prefixes(nets) or (prefix == TGIF_PREFIX and is_tgif(net))


def free_prefix(nets, net=None):
    used, lent = [n.get("prefix") for n in nets if not bridge_of(n)], lent_prefixes(nets)
    return next((n for n in sorted(PREFIXES, key=lambda n: n in lent) if n not in used and prefix_fits(net or {}, n, nets)), None)


def move_prefixes(rows, say):
    rows = [dict(row) if isinstance(row, dict) else row for row in rows]
    nets = [row for row in rows if isinstance(row, dict)]
    for group in sorted(by_server(nets), key=lambda group: group[0].get("prefix") != TGIF_PREFIX):
        was = group[0].get("prefix")
        if was not in kept_prefixes(nets) or any(prefix_fits(net, was, nets) for net in group):
            continue
        new = free_prefix(nets, group[0])
        if new is not None:
            say(_text(group[0].get("name"), 24), "prefix %d is kept for %s" % (was, kept_prefixes(nets)[was]), "moved to prefix %d" % new)
            for net in group:
                net["prefix"] = new
    return rows


def bridges_last(nets):
    return sorted(nets, key=lambda net: BRIDGES.index(bridge_of(net)) if bridge_of(net) else -1)


def net_prefix(net, old, others, mates, asked, saved):
    stays = old is not None and server_of(old) == server_of(net)
    free = free_prefix(others, net)
    if not mates and free is None and not stays and not saved:
        raise SettingsError("Every prefix is in use, so there is no room for one more server. Prefix %s." % _spell(["%d is kept for %s" % row for row in kept_prefixes(others).items()]))
    prefix = mates[0]["prefix"] if mates and not stays else _choice(asked, PREFIXES, "the prefix")
    same = next((n for n in others if n["prefix"] == prefix and n not in mates and not bridge_of(n)), None)
    fits = any(prefix_fits(n, prefix, others) for n in [net] + mates) or saved or (free is None and stays)
    if (same or not fits) and old and prefix == old["prefix"] and free is not None:
        prefix, same, fits = free, None, True
    if not fits:
        raise SettingsError("Prefix %d is kept for %s. Pick another one." % (prefix, kept_prefixes(others)[prefix]))
    if same:
        raise SettingsError("%s already uses %s. Each server needs its own." % (same["name"], "prefix %d" % prefix if prefix else "no prefix"))
    return prefix


def put_net(nets, raw, was="", saved=False):
    if not isinstance(raw, dict):
        raise SettingsError("Type the network's name and address.")
    if bridge_of(raw) and not was:
        return bridges_last([net for net in nets if bridge_of(net) is not bridge_of(raw)] + [bridge_net(bridge_of(raw), raw.get("on") is not False)])
    old = find_net(nets, was) if was else None
    if was and old is None:
        raise SettingsError("%s is not in the list any more." % _text(was, 24))
    if old and bridge_of(old):
        raise SettingsError("%s is turned on and off on its own card." % old["name"])
    word = raw.get("password") or (old["password"] if old else "")
    if word and (not isinstance(word, str) or not 4 <= len(word) <= 64 or any(not " " <= ch <= "~" for ch in word) or word != word.strip()):
        raise SettingsError("The hotspot password is 4 to 64 plain characters, with no space at either end.")
    address = _text(raw.get("address"), 300).lower()
    if address and ":" not in address:
        address += ":%d" % NET_PORT
    try:
        net = _norm_net({"name": raw.get("name"), "address": address, "password": word or "-", "url": raw.get("url")})
    except ValueError as exc:
        raise SettingsError("%s." % exc)
    others = [n for n in nets if n is not old]
    taken = next((bridge for bridge in BRIDGES if bridge.name.lower() == net["name"].lower()), None)
    if taken:
        raise SettingsError("The name %s is kept for the %s rooms. Pick another name." % (taken.name, taken.mode))
    if find_net(others, net["name"]):
        raise SettingsError("%s is already in the list." % net["name"])
    mates = [n for n in others if server_of(n) == server_of(net)]
    if old is None and len([n for n in nets if not bridge_of(n)]) >= NET_MAX:
        raise SettingsError("The list holds %d networks." % NET_MAX)
    prefix = net_prefix(net, old, others, mates, raw.get("prefix", 0), saved)
    net.update(password=word, prefix=prefix, on=raw.get("on") is not False, node=_text(raw.get("node"), 24),
               level=_choice(raw.get("level", (old or (mates or [{}])[0]).get("level", 0)), LEVELS, "the voice level"),
               help=check_help(raw.get("help", (old or (mates or [{}])[0]).get("help", {}))))
    nets = [net if n is old else dict(n, prefix=prefix, level=net["level"], help=net["help"]) if n in mates else n for n in nets] + ([] if old else [net])
    return bridges_last(nets)


def put_fav(favs, nets, raw, typed=False):
    if not isinstance(raw, dict):
        raise SettingsError("Type the talkgroup's number and pick its network.")
    net = find_net(nets, raw.get("net"))
    num = pick_num(net, raw.get("num"))
    if typed and net:
        num = net_tg(net, num)
    if net and bridge_of(net):
        num = check_room(bridge_of(net), num)
    try:
        fav = _norm_fav({"mode": "DMR", "num": num, "net": raw.get("net"), "label": raw.get("label") or pick_text(num, net and net["name"])}, nets)
    except ValueError as exc:
        raise SettingsError("%s." % exc)
    if any(f["num"] == num and f["net"] == fav["net"] for f in favs):
        raise SettingsError("%s on %s is already a favorite." % (pick_text(num, fav["net"]), fav["net"]))
    if len(favs) >= FAV_MAX:
        raise SettingsError("The list holds %d favorites." % FAV_MAX)
    return favs + [{key: fav[key] for key in ("label", "num", "net")}]


def tg_text(num):
    return "Private " + num[:-1] if num.endswith("#") else "TG " + num


def pick_text(num, net):
    bridge = bridge_named(net)
    return "Room " + room_text(bridge, num) if bridge and num != OFF_TG else tg_text(num)


def clean_tune(raw):
    if not isinstance(raw, dict) or type(raw.get("at")) not in (int, float) or not 0 <= raw["at"] < 1e11:
        raise SettingsError("it does not hold a talkgroup")
    return {"net": _text(raw.get("net"), 24), "tg": check_tg(raw.get("tg")), "at": raw["at"]}


NET_HEAD = "DMR Network "
EDITS_MAX = 200
INI_KEY = re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,39}")
INI_PART = re.compile(r"[A-Za-z][A-Za-z0-9_ .:-]{0,299}")
INI_MANY = re.compile(r"Rewrite|^PassAll")
INI_FIXED = {(HOST_INI, "UARTPort"): "The page finds the radio's port by itself, so UARTPort can't be changed here.",
             (NET_INI, "Name"): "The page knows a network by its Name in this file. Rename the network on its card instead."}


def line_mark(value):
    return hashlib.sha256(value.encode("utf-8", "replace")).hexdigest()[:16]


def ini_value(value):
    return isinstance(value, str) and len(value) <= 200 and value.isprintable() and value == value.strip()


def check_help(raw, old=None):
    if not isinstance(raw, dict) or not all(isinstance(raw.get(key, True), bool) for key in HELPS):
        raise SettingsError("Turn that on or off.")
    return {key: raw.get(key, old[key] if old else True) for key in HELPS}


def help_sum(helps):
    return sum(HELPS[key][1] for key in HELPS if helps[key])


def check_tone(raw):
    if not isinstance(raw, dict) or not all(type(raw.get(key, 0)) is int and -TONE_MAX <= raw.get(key, 0) <= TONE_MAX for key in TONES):
        raise SettingsError("Bass and treble go from -%d to +%d dB." % (TONE_MAX, TONE_MAX))
    return {key: raw.get(key, 0) for key in TONES}


def clean_edit(raw):
    row = {key: raw.get(key) for key in ("file", "part", "key", "was", "now")} if isinstance(raw, dict) else dict.fromkeys(("file", "part", "key", "was", "now"))
    if (row["file"] not in (HOST_INI, NET_INI, *BRIDGE_INIS) or not isinstance(row["part"], str) or not INI_PART.fullmatch(row["part"]) or
            not isinstance(row["key"], str) or not INI_KEY.fullmatch(row["key"]) or not isinstance(row["was"], str) or
            not re.fullmatch(r"([0-9a-f]{16})?", row["was"]) or not (ini_value(row["now"]) or (row["now"] is None and row["was"]))):
        raise SettingsError("it does not hold a changed line")
    if (row["file"], row["key"]) in INI_FIXED:
        raise SettingsError(INI_FIXED[row["file"], row["key"]])
    return row


def prefix_rival(settings, bridge):
    rival = next((net["name"] for net in settings["nets"] if net["prefix"] == bridge.prefix and not bridge_of(net)), "")
    return rival and "%s uses its prefix, %d, and no other prefix is free. Remove a network first." % (rival, bridge.prefix)


def left_out(where, exc, what="left out"):
    log_event("Settings: %s was %s: %s" % (where, what, exc), "warn")


def clean_settings(raw, say=left_out):
    out = default_settings()
    if not isinstance(raw, dict):
        return out
    with settings_held(out):
        return clean_parts(raw, out, say)


def clean_parts(raw, out, say):
    server = raw.get("server") if isinstance(raw.get("server"), dict) else {}
    for key in out["server"]:
        if isinstance(server.get(key), bool):
            out["server"][key] = server[key]
    have = raw.get("radio") if isinstance(raw.get("radio"), dict) else {}
    for key in out["radio"]:
        if have.get(key) in (None, ""):
            continue
        try:
            out["radio"] = check_radio({key: have[key]}, out["radio"])
        except SettingsError as exc:
            say("radio.%s" % key, exc, "left at its default")
    if isinstance(raw.get("bm"), dict) and "nets" not in raw:
        raw = dict(raw, nets=[dict(bm_net(), address=raw["bm"].get("server"), password=raw["bm"].get("password"))])
    if isinstance(raw.get("nets"), list):
        plain = [server_of(net) for net in raw["nets"] if isinstance(net, dict) and net.get("prefix") == 0]
        raw = dict(raw, nets=move_prefixes([dict(net, prefix=0) if isinstance(net, dict) and server_of(net) in plain else net for net in raw["nets"]], say))
    for part, put in (("nets", lambda item: put_net(out["nets"], item, saved=True)), ("repeaters", lambda item: put_repeater(out["repeaters"], item)), ("favs", lambda item: put_fav(out["favs"], out["nets"], item)),
                      ("tunes", lambda item: out["tunes"] + [clean_tune(item)]), ("edits", lambda item: (out["edits"] + [clean_edit(item)])[:EDITS_MAX])):
        if not isinstance(raw.get(part), list):
            continue
        out[part] = []
        for item in raw[part]:
            try:
                out[part] = put(item)
            except SettingsError as exc:
                say("one of the %s" % part, exc)
    out["nets"] = bridges_last(out["nets"] + [bridge_net(bridge, False) for bridge in BRIDGES if not bridge_row(out, bridge)])
    for bridge in BRIDGES:
        rival = prefix_rival(out, bridge)
        if rival and bridge_row(out, bridge)["on"]:
            say(bridge.name, rival, "turned off")
            bridge_row(out, bridge)["on"] = False
    names = [net["name"] for net in out["nets"]]
    out["favs"] = [fav for fav in out["favs"] if fav["net"] in names]
    out["tunes"] = out["tunes"][-TUNES_KEPT:]
    out["open"] = _text(raw.get("open"), 24)
    out["ids_daily"] = raw.get("ids_daily") is not False
    out["slow"] = raw["slow"] if raw.get("slow") in SLOW_CHOICES else "auto"
    levels = raw.get("levels") if isinstance(raw.get("levels"), dict) else {}
    for name in [name for name in out["levels"] if name in levels]:
        try:
            out["levels"][name] = _choice(levels[name], LEVELS, "the voice level")
        except SettingsError as exc:
            say("levels.%s" % name, exc, "left at 0")
    helps = raw.get("helps") if isinstance(raw.get("helps"), dict) else {}
    for name in [name for name in out["helps"] if name in helps]:
        try:
            out["helps"][name] = check_help(helps[name])
        except SettingsError as exc:
            say("helps.%s" % name, exc, "left on")
    try:
        out["tone"] = check_tone(raw.get("tone", {}))
    except SettingsError as exc:
        say("tone", exc, "left at 0")
    skip = raw.get("node_skip")
    out["node_skip"] = [name for name in (_text(item, 24) for item in skip[:50]) if name] if isinstance(skip, list) else []
    return out


def load_settings():
    try:
        with open(CONF_PATH, encoding="utf-8") as fh:
            raw = json.load(fh)
        if not isinstance(raw, dict):
            raise ValueError("it does not hold settings")
    except FileNotFoundError:
        raw = None
    except (OSError, ValueError) as exc:
        log_event("Settings: could not read %s (%s); using defaults" % (CONF_PATH, exc), "warn")
        settings_set_aside(CONF_PATH)
        raw = None
    return clean_settings(raw)


def make_config_dir():
    os.makedirs(CONFIG_DIR, mode=0o700, exist_ok=True)
    os.chmod(CONFIG_DIR, 0o700)


def settings_set_aside(path):
    kept = "%s.damaged-%s" % (path, time.strftime("%Y%m%d-%H%M%S"))
    try:
        os.replace(path, kept)
    except OSError as e:
        log_event("Settings: could not keep the damaged file: %s" % e, "err")
        return
    log_event("Settings: the damaged file is kept as %s" % kept, "warn")


def write_settings(s):
    body = json.dumps(s, indent=2, sort_keys=True) + "\n"
    os.makedirs(CONFIG_DIR, exist_ok=True)
    return atomic_write(CONF_PATH, body, mode=0o600, skip_same=True)


def settings_now():
    if _SETTINGS["now"] is None:
        _SETTINGS["now"] = load_settings()
    return _SETTINGS["now"]


def settings_missing(settings):
    out = []
    if not settings["radio"]["call"]:
        out.append("your call sign")
    if not settings["radio"]["id"]:
        out.append("your DMR ID")
    if not used_nets(settings):
        need = next((net["name"] for net in settings["nets"] if net["on"] and not bridge_of(net)), "")
        out.append("your %s hotspot password" % need if need else "a DMR network that is turned on")
    return out


def used_nets(settings):
    return [net for net in settings["nets"] if net["on"] and net["password"] and (not bridge_of(net) or bridge_ready(bridge_of(net)))]


Look = collections.namedtuple("Look", "settings nets tune open silent links main")


def look(settings):
    nets = used_nets(settings)
    tune = settings["tunes"][-1] if settings["tunes"] and find_net(nets, settings["tunes"][-1]["net"]) else {"net": "", "tg": "", "at": 0}
    first = find_net(nets, settings["open"]) or find_net(nets, tune["net"]) or {"name": ""}
    links = [(next((net for name in (first["name"], tune["net"]) for net in group if net["name"] == name), group[0]), [net["name"] for net in group])
             for group in by_server(nets)]
    return Look(settings, nets, tune, first["name"], tune["tg"] == OFF_TG and not settings["open"], links,
                next((net["name"] for net, _names in links if not net["prefix"]), ""))


def tune_now(settings):
    return look(settings).tune


def open_net(settings):
    return look(settings).open


def link_tags(links):
    return net_tags([{"name": names[0]} for _net, names in links])


SIGNED_IN = ("ok", "warn")
LATE_WAIT = 300
LATE = threading.Event()
KEY_WAIT = 20
KEY_LOCK = threading.Lock()
KEYED = {"at": -1.0}
KEYS = {}
OFFS = {}
RF_TIMEOUT = 10
NET_TIMEOUT = 7
RF_HOLD = RF_TIMEOUT + 0.5
NET_HOLD = NET_TIMEOUT + 0.5
KEY_HEAD = "00200808023815002ca01460846d5d7f77fd757e30300110014003c013c11e806f"
KEY_TAIL = "004f08dc028815782cd014c084ad5d7f77fd75796524022806200f801bc107805c"
KEY_VOICE = ["b9e881526173002a6bb9e881526%s173002a6bb9e881526173002a6b" % mid for mid in
             ("7f7d5dd57dfd", "130000090091", "170009000074", "170003140074", "150a171d1707", "1100000000e2")]
KEY_FRAMES = [(kind, bytes.fromhex(frame)) for kind, frame in [(0x21, KEY_HEAD)] + list(zip((0x10, 1, 2, 3, 4, 5), KEY_VOICE)) * 3 + [(0x22, KEY_TAIL)]]


def hand_keyed(sock, ours, wait):
    end = time.monotonic() + wait
    while (left := end - time.monotonic()) > 0:
        sock.settimeout(left)
        try:
            packet = sock.recv(2048)
        except socket.timeout:
            break
        at = (packet[0] & 15) * 4
        call = packet[at + 8:]
        if packet[at:at + 4] == struct.pack("!2H", HOST_UDP, GATE_UDP) and call[:4] == b"DMRD" and len(call) >= 53 and call[16:20] != ours and (call[15] & 0x3F == 0x21 or not call[15] & 0x20):
            return call
    return b""


def hand_ear():
    sock = socket.socket(socket.AF_INET, socket.SOCK_RAW, socket.IPPROTO_UDP)
    sock.bind(("127.0.0.1", 0))
    return sock


def hand_quiet(secs):
    with hand_ear() as sock:
        return not hand_keyed(sock, b"", secs)


def key_up(settings, number=9, cut=False):
    top = int(settings["radio"]["id"]).to_bytes(3, "big") + number.to_bytes(3, "big") + int(hotspot_id(settings)).to_bytes(4, "big")
    stream = os.urandom(4)
    with HOTSPOT_LOCK, socket.socket(socket.AF_INET, socket.SOCK_RAW, socket.IPPROTO_UDP) as sock:
        def send(count, middle, frame):
            data = b"DMRD" + bytes([count]) + middle + frame + bytes(2)
            sock.sendto(struct.pack("!4H", HOST_UDP, GATE_UDP, 8 + len(data), 0) + data, ("127.0.0.1", 0))

        sock.bind(("127.0.0.1", 0))
        for count, (kind, frame) in enumerate(KEY_FRAMES):
            wait = 0.06 if count else 0.1
            hand = hand_keyed(sock, stream, wait)
            if hand:
                if count:
                    kind, frame = KEY_FRAMES[-1]
                    send(count, top + bytes([0x80 | kind]) + stream, frame)
                if count or not hand[15] & 0x20:
                    spot = count - 1 if count else (hand[15] & 0x0F) + 1
                    for kind, frame in (KEY_FRAMES[1 + spot % 6], KEY_FRAMES[-1])[:2 if cut else 0]:
                        send(hand[4], hand[5:15] + bytes([hand[15] & 0xC0 | kind]) + hand[16:20], frame)
                    send(hand[4], hand[5:15] + bytes([hand[15] & 0xC0 | 0x21]) + hand[16:20], hand[20:53] if hand[15] & 0x20 else KEY_FRAMES[0][1])
                return False
            send(count, top + bytes([0x80 | kind]) + stream, frame)
    return True


def send_off(settings, net):
    sent = key_up(settings, net["prefix"] * 1000000 + int(OFF_TG), bool(bridge_of(net)))
    if sent:
        OFFS[net["name"]] = time.time()
        log_event("Disconnect sent to %s" % net["name"])
    return sent


def held_nets(use, calls):
    used = dict(KEYS)
    for call in calls:
        on = place(use, call["to"], call["at"])
        if call["way"] == "in" and call["to"] and on["tg"] != OFF_TG:
            used[on["net"]] = max(used.get(on["net"], 0), call["at"])
    out = []
    for net, names in use.links:
        off = max(OFFS.get(name, 0) for name in names)
        if max(used.get(name, 0) for name in names) > off or (not off and use.open in names and not use.silent):
            out.append((net, names))
    return out


def signed_in(settings, name):
    seen = WATCH.refresh(settings["radio"]["limit"])
    return next((row["state"] for row in net_states(look(settings), units_state(), seen) if row["name"] == name), "") in SIGNED_IN


def slot_opens():
    return job_load()["commits"].get("net") == PROGRAMS["net"]["commit"] + edits_id(PROGRAMS["net"])


def slot_held(use, net, seen, off=True):
    calls = [call for call in seen["calls"] if call["to"]]
    if seen["now"] or not calls or (off and slot_opens()):
        return 0
    last = calls[-1]
    end = last["at"] + last["secs"]
    if end < seen["net_since"] or any({net, place(use, last["to"], last["at"])["net"]} <= set(names) for _net, names in use.links):
        return 0
    return max(0, end + (RF_HOLD if last["way"] == "in" else NET_HOLD) - time.time())


def leave_net(settings, target):
    use = look(settings)
    held = [(net, names) for net, names in held_nets(use, WATCH.refresh(settings["radio"]["limit"])["calls"]) if target not in names]
    now, gone = [net for net, names in held if use.open in names], []
    for net in now:
        if signed_in(settings, net["name"]):
            time.sleep(slot_held(use, net["name"], WATCH.refresh(settings["radio"]["limit"])))
            if (not send_off(settings, net) or not hand_quiet(0.4)) and slot_opens():
                continue
        gone.append(net)
    return [net for net, _names in held if net not in gone], gone


def leave_rest(nets):
    late = []
    for net in nets:
        end = time.time() + KEY_WAIT
        while not signed_in(settings_now(), net["name"]) and time.time() < end:
            WATCH.hurry()
            time.sleep(1)
        if signed_in(settings_now(), net["name"]):
            if send_off(settings_now(), net):
                time.sleep(0.4 if slot_opens() else RF_HOLD)
            else:
                late.append(net)
    return late


def key_turn():
    return KEY_LOCK.acquire(timeout=RF_HOLD + 5 if LATE.is_set() else 0)


def leave_late(nets):
    began = time.time()
    end = began + LATE_WAIT
    while nets and time.time() < end:
        time.sleep(1)
        try:
            if not hand_quiet(2):
                continue
            WATCH.hurry()
            settings, net = settings_now(), nets[0]
            use, seen = look(settings), WATCH.refresh(settings["radio"]["limit"])
            if OFFS.get(net["name"], 0) > began or any(use.open in names and net["name"] in names for _net, names in use.links) or net["name"] not in [row["name"] for row in use.nets]:
                nets = nets[1:]
            elif not seen["now"] and signed_in(settings, net["name"]) and KEY_LOCK.acquire(blocking=False):
                LATE.set()
                try:
                    if send_off(settings, net):
                        nets = nets[1:]
                        time.sleep(0.4)
                finally:
                    LATE.clear()
                    KEY_LOCK.release()
        except OSError as exc:
            log_event("The disconnect could not be sent: %s" % exc, "err")
            return


def held_off(use, pick, now):
    if not now or now["way"] == "in":
        return bool(now)
    on = place(use, now["to"], now["at"])
    return pick["tg"] != OFF_TG and (on["net"], on["tg"]) == (pick["net"], pick["tg"])


def key_pick(pick):
    use, net = look(settings_now()), pick["net"]
    limit = use.settings["radio"]["limit"]
    if use.open != net or keyed_net(use, WATCH.refresh(limit)["calls"]) not in ("", net):
        code, said = tune({"net": net, "tg": pick["tg"]})
        if code != 200:
            return code, said
        time.sleep(1)
    end = time.time() + KEY_WAIT
    first = pick["tg"] != OFF_TG and not pick["tg"].endswith("#")
    while True:
        use, seen = look(settings_now()), WATCH.refresh(limit)
        if (use.tune["net"], use.tune["tg"]) != (net, pick["tg"]):
            return 409, "The pick changed, so nothing was sent. Press Start again."
        state = next(row for row in net_states(use, units_state(), seen) if row["name"] == net)
        held = slot_held(use, net, seen, first)
        if state["state"] in SIGNED_IN and not held:
            break
        if time.time() > end:
            return 409, "Nothing was sent: " + ("another network was in use until just now. Press Start again." if held else "%s is not signed in yet. Try again when its dot is green." % net)
        WATCH.hurry()
        time.sleep(min(held, 1) or 1)
    if held_off(use, pick, seen["now"]):
        return 409, "Someone is talking. Press Start again when they stop."
    try:
        done = not first or send_off(use.settings, find_net(use.settings["nets"], net))
        if done:
            time.sleep(0.4 if first else 0)
            done = key_up(use.settings, cut=bool(bridge_named(net)))
    except OSError as exc:
        log_event("Start: the key-up could not be sent: %s" % exc, "err")
        return 500, "The key-up could not be sent: %s" % exc
    if not done:
        if pick["tg"] != OFF_TG:
            KEYS[net] = time.time()
        log_event("Start: the handheld keyed up, so this page stopped its own key-up on %s" % net)
        return 200, "Your handheld keyed up, so this page stopped its own key-up. On TG 9 the handheld %s by itself." % ("sends the disconnect" if pick["tg"] == OFF_TG else "connects %s on %s" % (pick_text(pick["tg"], net), net))
    KEYED["at"] = (OFFS if pick["tg"] == OFF_TG else KEYS)[net] = time.time()
    log_event("Start: keyed up on %s on %s from this page" % (pick_text(pick["tg"], net), net))
    return 200, "The disconnect is sent to %s." % net if pick["tg"] == OFF_TG else "Keyed up on %s on %s for you. Leave the handheld on TG 9 to hear it." % (pick_text(pick["tg"], net), net)


def no_key(pick):
    if not hotspot_complete():
        return 409, "Install the hotspot programs first, on the Edit tab."
    if not pick["tg"]:
        return 409, "Pick a talkgroup first."
    if pick["tg"] == "9" and not bridge_named(pick["net"]):
        return 409, "Start can't be used for TG 9 itself. Key up once on the handheld."
    if units_state()[HOST_UNIT]["active"] != "active":
        return 409, "Transmit is off. Press Transmit on first."
    return None


def start(_body):
    pick = tune_now(settings_now())
    bad = no_key(pick)
    if bad:
        return bad
    if not key_turn():
        return 409, "A start is already on its way."
    try:
        return key_pick(pick)
    finally:
        KEY_LOCK.release()


def tune_cycle(body):
    if body.get("key") is not True:
        return tune(body)
    if not key_turn():
        return 409, "A start is already on its way."
    try:
        settings, rest, gone, ear = settings_now(), [], [], None
        use, off = look(settings), body.get("off") is True
        target = {"net": use.tune["net"], "tg": OFF_TG} if off else {"net": body.get("net"), "tg": pick_num(find_net(settings["nets"], body.get("net")), body.get("tg"))}
        net = find_net(use.nets, target["net"])
        if net and no_key(target) is None:
            try:
                rest, gone = leave_net(settings, net["name"])
                ear = hand_ear() if gone else None
            except OSError as exc:
                log_event("The disconnect could not be sent: %s" % exc, "err")
        with ear or contextlib.nullcontext():
            code, said = tune(body)
            if ear and slot_opens() and hand_keyed(ear, b"", 0.1):
                rest = [*gone, *rest]
        pick = tune_now(settings_now())
        if code != 200 or no_key(pick):
            return code, said
        late = leave_rest(rest)
        if late and not slot_opens():
            log_event("Your handheld keyed up, so the disconnect to %s was not sent. Press Update on the Install card, on the Edit tab, to have it sent later." % _spell([net["name"] for net in late]), "warn")
        elif late:
            log_event("Your handheld keyed up. The disconnect to %s waits until it stops." % _spell([net["name"] for net in late]))
            threading.Thread(target=leave_late, args=(late,), daemon=True).start()
        settings, now = settings_now(), WATCH.refresh(settings["radio"]["limit"])["now"]
        if now and now["way"] == "out" and held_off(look(settings), pick, now):
            return 200, "%s on %s is connected. Someone is talking on it now." % (pick_text(pick["tg"], pick["net"]), pick["net"])
        return key_pick(pick)
    finally:
        KEY_LOCK.release()


def net_tags(nets):
    out = []
    for net in nets:
        tag = re.sub(r"[^A-Za-z0-9._+-]", "", net["name"]) or "Network"
        while tag in out:
            tag += "x"
        out.append(tag)
    return out


def hotspot_id(settings):
    return settings["radio"]["id"] + settings["radio"]["suffix"] if settings["radio"]["id"] else ""


def read_sys(path):
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            return fh.read().strip()
    except OSError:
        return ""


def find_radio():
    for pattern in ("ttyACM*", "ttyUSB*"):
        for tty in sorted(glob.glob(os.path.join(SYS_DIR, "class", "tty", pattern))):
            here = os.path.realpath(os.path.join(tty, "device"))
            for _ in range(5):
                if (read_sys(os.path.join(here, "idVendor")).lower(), read_sys(os.path.join(here, "idProduct")).lower()) == RADIO_USB:
                    dev = os.path.basename(tty)
                    port = os.path.join(DEV_DIR, dev)
                    for link in sorted(glob.glob(os.path.join(DEV_DIR, "serial", "by-id", "*"))):
                        if os.path.realpath(link) == os.path.realpath(port):
                            port = link
                            break
                    return {"dev": dev, "port": port, "product": read_sys(os.path.join(here, "product"))[:60]}
                here = os.path.dirname(here)
    return None


def _ini(sections):
    out = []
    for name, rows in sections:
        out.append("[%s]" % name)
        out.extend("%s=%s" % (key, value) for key, value in rows)
        out.append("")
    return "\n".join(out)


def freq_hz(settings):
    return int(Decimal(settings["radio"]["freq"]) * 1000000)


INI_HEAD = "# Written by DMR_1701_Gateway from its settings page. Changes here are replaced.\n"


LOG_SHOWN = ("Log", [("DisplayLevel", 2), ("MQTTLevel", 0)])


def host_sections(settings, port):
    r = settings["radio"]
    hz = freq_hz(settings)
    off = [(name, [("Enable", 0)]) for name in ("Transparent Data", "D-Star", "DMR Trunking", "System Fusion", "P25", "NXDN",
                                                 "POCSAG", "FM", "D-Star Network", "System Fusion Network", "P25 Network",
                                                 "NXDN Network", "POCSAG Network", "FM Network", "Lock File", "Remote Control")]
    return [
        ("General", [("Callsign", r["call"]), ("Id", hotspot_id(settings)), ("Timeout", r["limit"]), ("Duplex", 0),
                     ("RFModeHang", 10), ("NetModeHang", 3), ("Daemon", 0)]),
        LOG_SHOWN,
        ("MQTT", [("Host", "127.0.0.1"), ("Port", 1883), ("Keepalive", 60), ("Auth", 0), ("Name", "mmdvm")]),
        ("CW Id", [("Enable", 1 if r["cwid"] else 0), ("Time", r["cwid"] or 10), ("Callsign", r["call"])]),
        ("Modem", [("Protocol", "uart"), ("UARTPort", port), ("UARTSpeed", 115200), ("RXFrequency", hz),
                   ("TXFrequency", hz), ("RFLevel", RF_LEVELS[r["power"]]), ("Trace", 0), ("Debug", 0)]),
        ("DMR", [("Enable", 1), ("Beacons", 0), ("ColorCode", r["cc"]), ("SelfOnly", 0), ("EmbeddedLCOnly", 0),
                 ("DumpTAData", 0), ("CallHang", 3), ("TXHang", 4)]),
        ("DMR Network", [("Enable", 1), ("LocalAddress", "127.0.0.1"), ("LocalPort", HOST_UDP),
                         ("GatewayAddress", "127.0.0.1"), ("GatewayPort", GATE_UDP), ("Jitter", 360), ("Slot1", 0), ("Slot2", 1), ("ModeHang", 3), ("Debug", 0)]),
    ] + off


def net_rules(net, names, tune, quiet):
    rows = [("TGRewrite", "1,1,2,1,%d" % TG_LAST)] if quiet else []
    tg = tune["tg"]
    if tune["net"] in names and tg.endswith("#"):
        rows += [("TypeRewrite", "2,9,2,%s,1" % tg[:-1]), ("SrcRewrite", "2,%s,2,9,1" % tg[:-1])]
    elif tune["net"] in names and tg:
        rows.append(("TGRewrite", "2,9,2,%s,1" % tg))
    if net["prefix"]:
        bridge = bridge_of(net)
        rows.append(("TGRewrite", "2,%d000001,2,1,%d" % (net["prefix"], bridge.span if bridge else 999999)))
        return rows + ([("TGRewrite", "2,%d000000,2,%s,1" % (net["prefix"], OFF_TG))] if bridge else [])
    return rows + [("PassAllTG", 2), ("PassAllPC", 2)]


def voice_rows(key, level, helps):
    return [(name, value) for name, value in ((key, level), ("VoiceHelp", help_sum(helps))) if value]


def net_sections(settings):
    out, use = [], look(settings)
    for n, ((net, names), tag) in enumerate(zip(use.links, link_tags(use.links)), 1):
        host, _, port = net["address"].rpartition(":")
        local = [("Local", bridge_of(net).back)] if bridge_of(net) else []
        rules = net_rules(net, names, use.tune, use.silent or use.open not in ["", *names])
        out.append((NET_HEAD + str(n), [("Enabled", 1), ("Name", tag), ("Address", host), ("Port", port)] + local + rules +
                    [("Password", '"%s"' % net["password"]), ("Location", 0), ("Debug", 0)] + ([] if bridge_of(net) else voice_rows("VoiceLevel", net["level"], net["help"]))))
    return out


def gateway_sections(settings):
    r = settings["radio"]
    hz = freq_hz(settings)
    return [
        ("General", [("Id", hotspot_id(settings)), ("Timeout", 10), ("RFTimeout", RF_TIMEOUT), ("NetTimeout", NET_TIMEOUT),
                     ("RptAddress", "127.0.0.1"), ("RptPort", HOST_UDP), ("LocalAddress", "127.0.0.1"),
                     ("LocalPort", GATE_UDP), ("RuleTrace", 0), ("Daemon", 0), ("Debug", 0)]),
        LOG_SHOWN,
        ("Voice", [("Enabled", 0)]),
        ("Info", [("Callsign", r["call"]), ("TXFrequency", hz), ("RXFrequency", hz), ("Power", 1), ("ColorCode", r["cc"]),
                  ("Duplex", 0), ("Slot1", 0), ("Slot2", 1), ("Latitude", "0.0"), ("Longitude", "0.0"), ("Height", 0),
                  ("Location", "Hotspot"), ("Description", "DMR_1701_Gateway")]),
        ("XLX Network", [("Enabled", 0)]),
    ] + net_sections(settings) + [
        ("GPSD", [("Enable", 0)]),
        ("APRS", [("Enable", 0)]),
        ("MQTT", [("Address", "127.0.0.1"), ("Port", 1883), ("Keepalive", 60), ("Auth", 0), ("Name", "dmr-gateway")]),
        ("Dynamic TG Control", [("Enable", 0)]),
        ("Remote Commands", [("Enable", 0)]),
    ]


def link_ids(settings):
    r = settings["radio"]
    found = ids_find(r["id"]) if _hc_meminfo().get("MemTotal", 0) >= ROOMY_MB else None
    return IDS_PATH if found and found[0] == r["call"] else OWN_ID_PATH


def program_info(settings):
    hz = freq_hz(settings)
    return ("Info", [("RXFrequency", hz), ("TXFrequency", hz), ("Power", 1), ("Latitude", "0.0"), ("Longitude", "0.0"), ("Height", 0),
                     ("Name", "Hotspot"), ("Description", "DMR_1701_Gateway")])


def program_mqtt(name):
    return ("MQTT", [("Address", "127.0.0.1"), ("Port", 1883), ("Keepalive", 60), ("Auth", 0), ("Name", name)])


def log_part(name):
    return ("Log", [("DisplayLevel", 2), ("FileLevel", 0), ("FilePath", "."), ("FileRoot", name)])


def id_part(head, key, path):
    return (head, [(key, path), ("Time", 24)])


def dmr_part(settings, bridge, *more):
    level = settings["levels"].get(bridge.name)
    tone = [(TONES[key], value) for key, value in settings["tone"].items() if value and bridge is DSTAR]
    return ("DMR Network", [("Id", settings["radio"]["id"]), ("RptAddress", "127.0.0.1"), ("RptPort", bridge.back), ("LocalAddress", "127.0.0.1"),
                            ("LocalPort", bridge.udp), *more, ("Debug", 0)] + (voice_rows(bridge.level, level, settings["helps"][bridge.name]) if bridge.level else []) + tone)


def ysf_sections(settings):
    r = settings["radio"]
    return [
        ("General", [("Callsign", r["call"]), ("Suffix", "ND"), ("Id", hotspot_id(settings)), ("RptAddress", "127.0.0.1"), ("RptPort", YSF.link),
                     ("LocalAddress", "127.0.0.1"), ("LocalPort", YSF.gate), ("WiresXCommandPassthrough", 0), ("Debug", 0), ("Daemon", 0)]),
        program_info(settings),
        LOG_SHOWN,
        ("APRS", [("Enable", 0)]),
        program_mqtt("ysf-gateway"),
        ("Network", [("InactivityTimeout", 0), ("Revert", 0), ("Debug", 0)]),
        ("YSF Network", [("Enable", 1), ("Port", YSF.out), ("Hosts", YSF.run), ("ReloadTime", 0)]),
        ("FCS Network", [("Enable", 0)]),
        ("GPSD", [("Enable", 0)]),
        ("Remote Commands", [("Enable", 0)]),
    ]


def ysf_link_sections(settings):
    return [
        ("YSF Network", [("Callsign", settings["radio"]["call"]), ("GatewayAddress", "127.0.0.1"), ("GatewayPort", YSF.gate), ("LocalAddress", "127.0.0.1"),
                         ("LocalPort", YSF.link), ("DT1", "1,34,97,95,43,3,17,0,0,0"), ("DT2", "0,0,0,0,108,32,28,32,3,8"), ("Daemon", 0), ("Debug", 0)]),
        dmr_part(settings, YSF, ("DefaultDstTG", 9), ("TGUnlink", OFF_TG)),
        id_part("DMR Id Lookup", "File", link_ids(settings)),
        log_part("DMR2YSF"),
    ]


def nxdn_sections(settings):
    return [
        ("General", [("Callsign", room_name(settings["radio"], "nxend")), ("Suffix", "ND"), ("RptProtocol", "Icom"), ("RptAddress", "127.0.0.1"), ("RptPort", NXDN.link),
                     ("LocalPort", NXDN.gate), ("Debug", 0), ("Daemon", 0)]),
        program_info(settings),
        ("Voice", [("Enabled", 0)]),
        ("APRS", [("Enable", 0)]),
        id_part("Id Lookup", "Name", nx_ids(settings)),
        LOG_SHOWN,
        program_mqtt("nxdn-gateway"),
        ("Network", [("Port", NXDN.out), ("HostsFile1", NXDN.run), ("HostsFile2", "/dev/null"), ("ReloadTime", 0), ("ParrotPort", 0), ("NXDN2DMRPort", 0),
                     ("RFHangTime", 0), ("NetHangTime", 0), ("Debug", 0)]),
        ("GPSD", [("Enable", 0)]),
        ("Remote Commands", [("Enable", 0)]),
    ]


def nxdn_link_sections(settings):
    return [
        ("NXDN Network", [("GatewayAddress", "127.0.0.1"), ("GatewayPort", NXDN.gate), ("LocalAddress", "127.0.0.1"), ("LocalPort", NXDN.link),
                          ("DefaultID", settings["radio"]["nxid"] or NX_LAST), ("Daemon", 0)]),
        dmr_part(settings, NXDN),
        id_part("DMR Id Lookup", "File", link_ids(settings)),
        id_part("NXDN Id Lookup", "File", nx_ids(settings)),
        log_part("DMR2NXDN"),
    ]


def p25_sections(settings):
    return [
        ("General", [("Callsign", settings["radio"]["call"]), ("RptAddress", "127.0.0.1"), ("RptPort", P25.link), ("LocalPort", P25.gate), ("Debug", 0), ("Daemon", 0)]),
        program_info(settings),
        ("Voice", [("Enabled", 0)]),
        ("APRS", [("Enable", 0)]),
        id_part("Id Lookup", "Name", OWN_ID_PATH),
        LOG_SHOWN,
        program_mqtt("p25-gateway"),
        ("Network", [("Port", P25.out), ("HostsFile1", P25.run), ("HostsFile2", "/dev/null"), ("ReloadTime", 0), ("ParrotPort", 0), ("P252DMRPort", 0),
                     ("RFHangTime", 0), ("NetHangTime", 0), ("Debug", 0)]),
        ("GPSD", [("Enable", 0)]),
        ("Remote Commands", [("Enable", 0)]),
    ]


def p25_link_sections(settings):
    return [
        ("P25 Network", [("Callsign", settings["radio"]["call"]), ("LocalAddress", "127.0.0.1"), ("LocalPort", P25.link), ("DstAddress", "127.0.0.1"),
                         ("DstPort", P25.gate), ("Debug", 0)]),
        dmr_part(settings, P25),
        id_part("DMR Id Lookup", "File", OWN_ID_PATH),
        log_part("DMR2P25"),
    ]


def dstar_sections(settings):
    call = settings["radio"]["call"]
    rooms = os.path.dirname(DSTAR.run)
    return [
        ("General", [("Type", "Hotspot"), ("Callsign", call), ("HBAddress", "127.0.0.1"), ("HBPort", DSTAR.gate), ("Language", "English_US"), ("Voice", 0)]),
        ("IRCDDB 1", [("Enabled", 0)]),
        ("Repeater 1", [("Enabled", 1), ("Band", STAR_BAND), ("Callsign", call), ("Address", "127.0.0.1"), ("Port", DSTAR.link), ("Type", "HB"),
                        ("ReflectorAtStartup", 0), ("ReflectorReconnect", "Never")]),
        ("APRS", [("Enabled", 0)]),
        LOG_SHOWN,
        program_mqtt("dstar-gateway"),
        ("Hosts Files", [("HostsFiles", rooms), ("CustomHostsfiles", rooms)]),
        ("Dextra", [("Enabled", 1)]),
        ("D-Plus", [("Enabled", 1), ("Login", call)]),
        ("DCS", [("Enabled", 1)]),
        ("XLX", [("Enabled", 0)]),
        ("Remote Commands", [("Enabled", 0)]),
        ("Daemon", [("Daemon", 0)]),
    ]


def dstar_link_sections(settings):
    calls = {row["at"]: row["call"] for row in settings["repeaters"]}
    return [
        ("D-Star Network", [("Callsign", settings["radio"]["call"]), ("Module", STAR_BAND), ("LocalAddress", "127.0.0.1"), ("LocalPort", DSTAR.link),
                            ("GatewayAddress", "127.0.0.1"), ("GatewayPort", DSTAR.gate), ("Daemon", 0), ("Debug", 0)] +
                           ([("Repeaters", ",".join(calls.get(at, "") for at in range(max(calls) + 1)))] if calls else [])),
        dmr_part(settings, DSTAR),
        id_part("DMR Id Lookup", "File", link_ids(settings)),
        log_part("DMR2DSTAR"),
    ]


def m17_sections(settings):
    return [
        ("General", [("Callsign", room_name(settings["radio"], "m17end")), ("Suffix", "H"), ("RptAddress", "127.0.0.1"), ("RptPort", M17.link), ("LocalPort", M17.gate), ("Debug", 0), ("Daemon", 0)]),
        program_info(settings),
        ("Voice", [("Enabled", 0)]),
        ("APRS", [("Enable", 0)]),
        log_part("M17Gateway"),
        ("Network", [("Port", M17.out), ("HostsFile1", M17.run), ("HostsFile2", "/dev/null"), ("ReloadTime", 0), ("HangTime", 0), ("Revert", 0), ("Debug", 0)]),
        ("Remote Commands", [("Enable", 0)]),
    ]


def m17_link_sections(settings):
    return [
        ("M17 Network", [("Callsign", room_name(settings["radio"], "m17end")), ("LocalAddress", "127.0.0.1"), ("LocalPort", M17.link), ("DstAddress", "127.0.0.1"),
                         ("DstPort", M17.gate), ("Daemon", 0), ("Debug", 0)]),
        dmr_part(settings, M17),
        id_part("DMR Id Lookup", "File", link_ids(settings)),
        log_part("DMR2M17"),
    ]


BRIDGE_PAGES = dict(zip(BRIDGE_INIS, (ysf_sections, ysf_link_sections, nxdn_sections, nxdn_link_sections, p25_sections, p25_link_sections,
                                     dstar_sections, dstar_link_sections, m17_sections, m17_link_sections)))


def ini_page(name, settings, port=None):
    if name == HOST_INI:
        return [(head, head, rows) for head, rows in host_sections(settings, port or _last_port())]
    if name in BRIDGE_PAGES:
        return [(head, head, rows) for head, rows in BRIDGE_PAGES[name](settings)]
    nets = iter(look(settings).links)
    return [(head, NET_HEAD + server_of(next(nets)[0]) if head.startswith(NET_HEAD) else head, rows) for head, rows in gateway_sections(settings)]


def edit_rows(rows, edit):
    at = [n for n, (key, _value) in enumerate(rows) if key == edit["key"]]
    if edit["was"]:
        hit = next((n for n in at if line_mark(rows[n][1]) == edit["was"]), None)
        if hit is None:
            return False
        rows[hit:hit + 1] = [(edit["key"], edit["now"])] if edit["now"] is not None else []
        return True
    if at and not INI_MANY.search(edit["key"]):
        return False
    rows.insert(at[-1] + 1 if at else len(rows), (edit["key"], edit["now"]))
    return True


def with_edits(name, page, edits):
    mine = [edit for edit in edits if edit["file"] == name]
    parts = [(head, part, [(key, str(value)) for key, value in rows]) for head, part, rows in page]
    for edit in mine:
        if edit["part"] not in [part for _head, part, _rows in parts] and not (name == NET_INI and edit["part"].startswith(NET_HEAD)):
            parts.append((edit["part"], edit["part"], []))
    used = [edit for _head, part, rows in parts for edit in mine if edit["part"] == part and edit_rows(rows, edit)]
    return [(head, rows) for head, _part, rows in parts if rows], used


def ini_text(name, settings, port=None):
    return INI_HEAD + _ini(with_edits(name, ini_page(name, settings, port), settings["edits"])[0])


def mmdvm_ini(settings, port):
    return ini_text(HOST_INI, settings, port)


def gateway_ini(settings):
    return ini_text(NET_INI, settings)


def edits_known(settings):
    known = [NET_HEAD + server_of(net) for net in settings["nets"] if net["password"]]
    return [edit for edit in settings["edits"] if edit["file"] != NET_INI or not edit["part"].startswith(NET_HEAD) or edit["part"] in known]


def edits_away(settings):
    here = [part for _head, part, _rows in ini_page(NET_INI, settings)]
    return [edit for edit in edits_known(settings) if edit["file"] == NET_INI and edit["part"].startswith(NET_HEAD) and edit["part"] not in here]


def edits_now(settings):
    edits = edits_known(settings)
    if not edits or settings_missing(settings):
        return edits
    held = edits_away(settings)
    for name in (NET_INI, HOST_INI, *BRIDGE_INIS):
        held = held + with_edits(name, ini_page(name, settings), edits)[1]
    return [edit for edit in edits if edit in held]


def ini_read(text):
    parts, rows = OrderedDict(), None
    for n, line in enumerate(text.split("\n"), 1):
        line = line.strip()
        if not line or line[0] in "#;":
            continue
        if line[0] == "[":
            head = line[1:-1].strip()
            if line[-1] != "]" or not INI_PART.fullmatch(head):
                raise SettingsError("Line %d is not a [section]." % n)
            rows = parts.setdefault(head, [])
            continue
        key, eq, value = (piece.strip() for piece in line.partition("="))
        if not eq or not INI_KEY.fullmatch(key):
            raise SettingsError("Line %d is not a Name=value line." % n)
        if rows is None:
            raise SettingsError("Line %d comes before the first [section]." % n)
        if not ini_value(value):
            raise SettingsError("Line %d is too long, or holds a character that can't be used." % n)
        rows.append((key, value))
    return parts


def beyond(rows, other):
    left = list(other)
    out = []
    for row in rows:
        if row in left:
            left.remove(row)
        else:
            out.append(row)
    return out


def ini_diff(name, page, text):
    parts, edits = ini_read(text), []
    for head, part, rows in page:
        if part != head and not parts.get(head):
            raise SettingsError("[%s] is a network on this page. To leave it out, turn it off on its card or remove it there." % head)
        edits += line_diff(name, part, rows, parts.pop(head, []))
    for head, rows in parts.items():
        if name == NET_INI and head.startswith(NET_HEAD):
            raise SettingsError("[%s] is not on this page. Press Add a network for a new one." % head)
        edits += line_diff(name, head, [], rows)
    if len(edits) > EDITS_MAX:
        raise SettingsError("That changes too many lines. This page keeps %d." % EDITS_MAX)
    return edits


def line_diff(name, part, rows, typed):
    out = []
    for key in OrderedDict.fromkeys([key for key, _value in rows] + [key for key, _value in typed]):
        old, new = [str(value) for k, value in rows if k == key], [value for k, value in typed if k == key]
        if not INI_MANY.search(key):
            new = new[-1:]
        for was, now in zip_longest(beyond(old, new), beyond(new, old)):
            out.append(clean_edit({"file": name, "part": part, "key": key, "was": "" if was is None else line_mark(was), "now": now}))
    return out


CONF_FILE = os.path.basename(CONF_PATH)
FILE_MAX = 48000
FILES = OrderedDict([(NET_INI, "The networks, their passwords and talkgroup rules"), (HOST_INI, "The radio: frequency, color code, power and time limit"),
                     *[row for bridge in BRIDGES for row in zip(bridge.inis, ("The %s rooms" % bridge.mode, "DMR to %s and back" % bridge.mode))],
                     (CONF_FILE, "This page's own settings, favorites and passwords")])


def file_text(name, settings):
    if name == CONF_FILE:
        return json.dumps(settings, indent=2, sort_keys=True) + "\n"
    missing = settings_missing(settings)
    if missing:
        raise SettingsError("Add %s first. %s is written from your settings." % (_spell(missing), name))
    return ini_text(name, settings)[len(INI_HEAD):]


def file_changed(name, settings):
    return len([edit for edit in settings["edits"] if edit["file"] == name])


def files_view():
    settings = settings_now()
    unused = [name for bridge in BRIDGES if not bridge_wanted(settings, bridge) for name in bridge.inis]
    return {"ok": True, "files": [{"name": name, "about": about, "path": ini_path(name), "exists": os.path.isfile(ini_path(name)),
                                   "changed": file_changed(name, settings)} for name, about in FILES.items() if name not in unused]}


def file_view(name):
    if name not in FILES:
        raise SettingsError("Pick a file from the list.")
    settings = settings_now()
    text = file_text(name, settings)
    return {"ok": True, "name": name, "path": ini_path(name), "exists": os.path.isfile(ini_path(name)), "text": text, "mark": line_mark(text),
            "changed": file_changed(name, settings)}


def typed_settings(text):
    try:
        raw = json.loads(text)
    except json.JSONDecodeError as exc:
        raise SettingsError("Line %d: %s." % (exc.lineno, exc.msg)) from None
    except (ValueError, RecursionError):
        raise SettingsError("This is not a settings file.") from None
    blank = default_settings()
    for where, have, known in ("", raw, blank), ("server.", raw, blank["server"]), ("radio.", raw, blank["radio"]):
        have = have.get(where[:-1]) if where and isinstance(have, dict) else have
        if not isinstance(have, dict):
            raise SettingsError("%s has to be a list of settings between { and }." % (where[:-1] or "The file"))
        odd = [where + key for key in have if key not in known]
        if odd:
            raise SettingsError("%s is not a setting here." % odd[0][:60])
        lost = [where + key for key in known if key not in have]
        if lost:
            raise SettingsError("%s is missing." % lost[0])
        for key, value in known.items():
            if isinstance(value, (bool, list)) and type(have[key]) is not type(value):
                raise SettingsError("%s%s has to be %s." % (where, key, "true or false" if isinstance(value, bool) else "a list between [ and ]"))

    def refuse(where, exc, _what=""):
        raise SettingsError("Not saved, %s: %s" % (where, exc))
    return clean_settings(raw, refuse)


def file_save(body):
    name, text, undo = _text(body.get("name"), 40), body.get("text"), body.get("undo") is True
    if name not in FILES or (undo and name == CONF_FILE):
        raise SettingsError("Pick a file from the list.")
    if not undo and (not isinstance(text, str) or len(text) > FILE_MAX):
        raise SettingsError("That is too long for this file.")

    def edit(new):
        if body.get("mark") != line_mark(file_text(name, new)):
            raise SettingsError("This file changed after you opened it. Copy your changes, then press Reload.")
        if name == CONF_FILE:
            new.update(typed_settings(text))
            return
        kept = [row for row in new["edits"] if row["file"] != name]
        new["edits"] = kept + ([] if undo else (edits_away(new) if name == NET_INI else []) + ini_diff(name, ini_page(name, new), text))
    old = change_settings(edit)
    log_event("Config files: %s %s" % (name, "put back" if undo else "saved"))
    said = "Your changes in %s are undone." % name if undo else "Saved %s." % name
    if not undo and name != CONF_FILE and re.search(r"^\s*[#;]", text, re.M):
        said += " Comments are not kept in it."
    return hotspot_apply(old, said)


def ini_path(name):
    return os.path.join(CONFIG_DIR, name)


def program_path(key):
    return os.path.join(PROGRAM_DIR, "bin", PROGRAMS[key]["name"])


def unit_text(text, key, ini, after=(), wants=(), more="", run=""):
    path = ini_path(ini)
    return """%s
[Unit]
Description=%s
After=%s
Wants=%s
%sConditionPathExists=%s
StartLimitIntervalSec=0

[Service]
Type=simple
DynamicUser=yes
%sLoadCredential=%s:%s
%sExecStart=%s ${CREDENTIALS_DIRECTORY}/%s
Restart=always
RestartSec=10
TimeoutStopSec=%d
NoNewPrivileges=yes
ProtectHome=yes
ProtectKernelTunables=yes
ProtectControlGroups=yes
RestrictSUIDSGID=yes
StandardOutput=journal
StandardError=journal

[Install]
WantedBy=multi-user.target
""" % (UNIT_MARK, text, " ".join(("network-online.target", "mosquitto.service", *after)), " ".join(("network-online.target", *wants)), more, path,
       "SupplementaryGroups=dialout\n" if key == "host" else "", ini, path, run, program_path(key), ini, 3 if key == "dstar" else 10)


REPORT_RUN = "/run/dmrgate-radio"
REPORT_PATH = os.path.join(REPORT_RUN, "report.json")
REPORT_TOOL = os.path.join(PROGRAM_DIR, "bin", "dm1701-report")
REPORT_MAX = 262144
RADIO_READER = r'''#!/usr/bin/python3 -I
import contextlib
import json
import os
import re
import select
import sys
import termios
import time
import tty

VERSION, LOG, VIEW = 0x02, 0x08, 0x09
SECTIONS = (5, 7, 21, 23)
WHOLE, FIRST = 4.0, 0.5
KEPT = 12000


def crc(data):
    value = 0xFFFF
    for byte in data:
        value ^= byte << 8
        for _ in range(8):
            value = (value << 1 ^ 0x1021 if value & 0x8000 else value << 1) & 0xFFFF
    return value.to_bytes(2, "little")


class Link:
    def __init__(self, fd, end):
        self.fd, self.end, self.seq, self.buf = fd, end, 0, b""

    def frame(self, until):
        while True:
            at = self.buf.find(b"\xa5\x5a")
            self.buf = self.buf[at:] if at >= 0 else self.buf[-1:]
            if at >= 0 and len(self.buf) >= 6:
                size = int.from_bytes(self.buf[4:6], "little")
                if size > 1024:
                    self.buf = self.buf[2:]
                    continue
                if len(self.buf) >= size + 8:
                    body, tail = self.buf[2:size + 6], self.buf[size + 6:size + 8]
                    if crc(body) == tail:
                        self.buf = self.buf[size + 8:]
                        return body[0], body[1], body[4:]
                    self.buf = self.buf[2:]
                    continue
            left = min(until, self.end) - time.monotonic()
            if left <= 0 or not select.select([self.fd], [], [], left)[0]:
                return None
            more = os.read(self.fd, 2048)
            if not more:
                raise OSError("the radio is gone")
            self.buf += more

    def ask(self, command, payload=b"", tries=2):
        for _ in range(tries):
            self.seq = self.seq + 1 & 0xFF
            body = bytes((command, self.seq)) + len(payload).to_bytes(2, "little") + payload
            os.write(self.fd, b"\xa5\x5a" + body + crc(body))
            until = time.monotonic() + FIRST
            while True:
                got = self.frame(until)
                if got is None:
                    break
                if got[:2] == (command | 0x80, self.seq):
                    return got[2][1:] if got[2][:1] == b"\0" else None
        return None


def read(port, old):
    out = {"mono": time.monotonic(), "version": "", "views": {}, "log": old}
    fd = os.open(port, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
    try:
        tty.setraw(fd)
        mode = termios.tcgetattr(fd)
        mode[4] = mode[5] = termios.B115200
        termios.tcsetattr(fd, termios.TCSANOW, mode)
        termios.tcflush(fd, termios.TCIOFLUSH)
        link = Link(fd, time.monotonic() + WHOLE)
        out["version"] = (link.ask(VERSION) or b"").decode("ascii", "replace")
        if not out["version"]:
            return out
        for section in SECTIONS:
            got = link.ask(VIEW, bytes((section,)))
            if got:
                out["views"][str(section)] = got[5:].decode("ascii", "replace")
        said, lost, more = "", 0, 1
        while more and len(said) < 8000:
            got = link.ask(LOG, tries=1)
            if not got or len(got) < 5:
                break
            lost, more, said = lost + int.from_bytes(got[:4], "little"), got[4], said + got[5:].decode("ascii", "replace")
        if said or lost:
            up = re.search(r"^uptime_ms=(\d{1,15})$", out["version"], re.M)
            out["log"] = old + [[out["mono"], int(up.group(1)) if up else 0, lost, said]]
    finally:
        with contextlib.suppress(OSError, termios.error):
            termios.tcflush(fd, termios.TCOFLUSH)
        os.close(fd)
    while len(out["log"]) > 1 and sum(len(row[3]) for row in out["log"]) > KEPT:
        out["log"] = out["log"][1:]
    return out


def main(ini, path):
    with open(ini, encoding="utf-8") as fh:
        port = re.search(r"^UARTPort=(/dev/\S+)$", fh.read(), re.M).group(1)
    try:
        with open(path, encoding="utf-8") as fh:
            old = [row for row in json.load(fh)["log"] if len(row) == 4 and isinstance(row[3], str)]
    except (OSError, ValueError, KeyError, TypeError):
        old = []
    report = read(port, old)
    with open(path + ".new", "w", encoding="utf-8") as fh:
        json.dump(report, fh)
    os.replace(path + ".new", path)


if __name__ == "__main__":
    try:
        main(sys.argv[1], sys.argv[2])
    except (OSError, AttributeError, termios.error):
        sys.exit(1)
'''


def hotspot_units():
    read = "RuntimeDirectory=%s\nRuntimeDirectoryPreserve=yes\nExecStartPre=-/usr/bin/timeout 10 %s ${CREDENTIALS_DIRECTORY}/%s %s\n" % (
        os.path.basename(REPORT_RUN), REPORT_TOOL, HOST_INI, REPORT_PATH)
    return OrderedDict([
        (NET_UNIT, unit_text("DMRGateway: joins the DMR networks (DMR_1701_Gateway)", "net", NET_INI, after=[bridge.units[1] for bridge in BRIDGES])),
        (HOST_UNIT, unit_text("MMDVM-Host: runs the DM-1701 hotspot (DMR_1701_Gateway)", "host", HOST_INI, (NET_UNIT,), (NET_UNIT,), run=read)),
    ])


def bridge_units(bridge):
    rooms, (gate, link), (gate_ini, link_ini) = os.path.basename(bridge.json), bridge.units, bridge.inis
    run = "LoadCredential=%s:%s\nRuntimeDirectory=%s\nExecStartPre=/usr/bin/install -m 600 ${CREDENTIALS_DIRECTORY}/%s %s\n" % (
        rooms, bridge.json, os.path.basename(os.path.dirname(bridge.run)), rooms, bridge.run)
    return OrderedDict([
        (gate, unit_text("%s: joins the %s rooms (DMR_1701_Gateway)" % (PROGRAMS[bridge.keys[0]]["name"], bridge.mode), bridge.keys[0], gate_ini, run=run)),
        (link, unit_text("%s: turns DMR into %s and back (DMR_1701_Gateway)" % (bridge.name, bridge.mode), bridge.keys[1], link_ini, (gate,), (gate,), "PartOf=%s\n" % gate)),
    ])


def bridge_units_old(bridge):
    return [(name, text) for name, text in bridge_units(bridge).items() if unit_owner(name) == "ours" and file_old(os.path.join(UNIT_DIR, name), text)]


def write_reader():
    os.makedirs(os.path.dirname(REPORT_TOOL), exist_ok=True)
    atomic_write(REPORT_TOOL, RADIO_READER, mode=0o755, skip_same=True)


def report_words(text):
    rows = (line.partition("=") for line in text.splitlines()) if isinstance(text, str) else ()
    return {key: "".join(ch for ch in value if " " <= ch <= "~").strip()[:80] for key, sep, value in rows if sep}


def _whole(value):
    return int(value) if isinstance(value, str) and re.fullmatch(r"\d{1,12}", value) else 0


REPORT = {"stamp": None, "now": None, "told": None}


def _within(value, most):
    if not 0 <= value <= most:
        raise ValueError("out of range")
    return value


def radio_report():
    try:
        fd = os.open(REPORT_PATH, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError:
        return None
    with os.fdopen(fd, "rb") as fh:
        st = os.fstat(fh.fileno())
        stamp = (st.st_mtime_ns, st.st_size, st.st_ino)
        if stamp == REPORT["stamp"]:
            return REPORT["now"]
        body = fh.read(REPORT_MAX + 1) if stat.S_ISREG(st.st_mode) else b""
    try:
        raw = json.loads(body) if len(body) <= REPORT_MAX else None
        words = report_words(raw["version"])
        for section in ("5", "7", "21", "23"):
            words.update(report_words(raw["views"].get(section, "")))
        now = {"mono": _within(raw["mono"], time.monotonic() + 1), "words": words,
               "log": [(_within(mono, time.monotonic() + 1), _within(up, 1e12), _within(lost, 1e12), str(said)) for mono, up, lost, said in raw["log"][-20:]]}
    except (AttributeError, KeyError, TypeError, ValueError, OverflowError):
        now = None
    REPORT.update(stamp=stamp, now=now)
    return now


def wall_clock(mono):
    return time.time() - (time.monotonic() - mono)


LEFT_SAYS = {"none": ("Not since the radio was switched on", ""), "user": ("Ended on the radio itself", ""), "closed": ("Closed by the Pi, for a stop or a restart", ""),
             "gone": ("The USB connection was lost", "warn"), "idle": ("The radio heard nothing from the Pi for a while", "warn")}
START_SAYS = {"power": ("Switched on", ""), "watchdog": ("Restarted by its watchdog: the firmware had stopped answering", "warn"),
              "brownout": ("Restarted because its voltage dropped. The battery may be weak", "warn"), "pin": ("Restarted by its reset line", "")}
WHY_SAYS = {"crash": ("Restarted after a crash", "warn"), "capture_fault": ("Restarted after a fault", "warn"), "settings_reset": ("Restarted after its settings were reset", ""),
            "cps": ("Restarted by the programming software", ""), "power_key": ("Restarted with its power key", ""), "power_off": ("Switched off and on", ""), "debuglink": ("Restarted over USB", "")}
CRASH_SAYS = {"1": "A fault", "2": "A stack overflow", "3": "Out of memory", "4": "A failed check", "5": "A hang", "6": "A stall"}
SOURCE_SAYS = {"official": "official build", "service": "build service", "pr": "test build", "local": "local build", "fork": "build of a fork"}
BATTERY_SAYS = {"ok": ("Good", "ok"), "low": ("Low", "warn"), "critical": ("Almost empty", "bad")}


def _long(ms):
    minutes = ms // 60000
    return "%d days" % (minutes // 1440) if minutes >= 2880 else "%d hours" % (minutes // 60) if minutes >= 120 else _count(minutes, "minute", "minutes") if minutes else "less than a minute"


def report_rows(report):
    if report is None:
        return []
    words, at = report["words"], wall_clock(report["mono"])
    if not words:
        return [["Radio report", "The radio gave none when the hotspot started. An older RadioFoundry may not have it", "off", at]]
    rows, built = [], _whole(words.get("git_time"))
    build = [words.get("release"), SOURCE_SAYS.get(words.get("source")), words.get("git", "")[:10],
             time.strftime("%Y-%m-%d", time.gmtime(built)) if 0 < built < 1e11 else ""]
    if any(build):
        rows.append(["Firmware build", ", ".join(part for part in build if part), "", 0])
    if words.get("battery") in BATTERY_SAYS:
        text, tone = BATTERY_SAYS[words["battery"]]
        percent, volts = _whole(words.get("battery_pct")), _whole(words.get("battery_mv")) / 1000
        rows.append(["Battery", ", ".join([text] + ["%d%%" % percent] * (0 < percent <= 100) + ["%.1f V" % volts] * bool(volts) + ["charging"] * (words.get("charging") == "1")), tone, at])
    elif _whole(words.get("supply_mv")):
        rows.append(["Supply", "%.1f V" % (_whole(words["supply_mv"]) / 1000), "", at])
    if words.get("hostlink.left") in LEFT_SAYS:
        rows.append(["Hotspot last ended", *LEFT_SAYS[words["hostlink.left"]], 0])
    up = _whole(words.get("uptime_ms"))
    if words.get("reset.cause"):
        rows.append(["Radio last started", *(START_SAYS.get(words["reset.cause"]) or WHY_SAYS.get(words.get("reset.why")) or ("Restarted", "")), at - up / 1000 if up else 0])
    if words.get("crash.valid") == "1":
        rows.append(["Last crash", ", ".join([CRASH_SAYS.get(words.get("crash.kind"), "Unknown"), _long(_whole(words.get("crash.uptime_ms"))) + " after a start"] +
                                             ["build " + words["crash.build"][:10]] * bool(words.get("crash.build"))), "", 0])
    return rows + [["Radio report", "Read when the hotspot started", "", at]]


def report_text(rows):
    return ["%s: %s%s" % (name, text, ", " + time.strftime("%b %d %H:%M:%S", time.localtime(at)) if at else "") for name, text, _tone, at in rows]


def report_log(report):
    out = []
    for mono, up, lost, said in report["log"] if report else ():
        if lost:
            out.append("(%s lost)" % _count(lost, "older line was", "older lines were"))
        for line in said.splitlines():
            line = "".join(ch for ch in line if " " <= ch <= "~")[:300]
            ms, _, text = line.partition(" ")
            out.append("%s  %s" % (time.strftime("%H:%M:%S", time.localtime(wall_clock(mono) - (up - _whole(ms)) / 1000)), text) if up and _whole(ms) else line)
    return out[-200:]


def report_told():
    rows = report_rows(radio_report())
    if rows and REPORT["told"] != REPORT["stamp"]:
        REPORT["told"] = REPORT["stamp"]
        log_event("DM-1701: %s" % ". ".join(report_text(rows)), "warn" if any(tone in ("warn", "bad") for _name, _said, tone, _at in rows) else "info")


def our_units(names):
    return [name for name in names if unit_owner(name) == "ours"]


def unit_owner(name):
    for folder in UNIT_DIRS:
        path = os.path.join(folder, name)
        if not os.path.lexists(path):
            continue
        try:
            with open(path, encoding="utf-8", errors="replace") as fh:
                return "ours" if fh.readline().strip() == UNIT_MARK else "other"
        except OSError:
            return "other"
    return ""


def other_hotspot():
    for name in HOTSPOT_UNITS:
        if unit_owner(name) == "other":
            return "Another program on this Pi already has a service called %s, so the hotspot programs can't be installed next to it." % name
    return ""


def _why(done):
    return (done.stderr or done.stdout).strip()[-300:] or "%s failed" % " ".join(done.args)


Other = collections.namedtuple("Other", "name units path about stops")
DVSWITCH = Other("DVSwitch", DVS_UNITS, DVS_PATH, "The node's DMR, YSF, P25, NXDN and D-Star",
                 "This node's DMR, YSF, P25, NXDN and D-Star stop. AllStarLink keeps working.")
OTHERS = OrderedDict([
    ("asl3", Other("ASL3", ("asterisk.service",), os.path.join(STATE_DIR, "asl3.json"), "Asterisk, the AllStar node",
                   "The AllStar node stops, with its links and the sound in Node Talker and Node Recorder.")),
    ("allmon3", Other("Allmon3", ("allmon3.service",), os.path.join(STATE_DIR, "allmon3.json"), "The web page that shows the node's links",
                      "The Allmon3 web page stops. The node keeps working.")),
    ("dvswitch", DVSWITCH),
    ("usrp2m17", Other("USRP2M17", ("usrp2m17.service",), os.path.join(STATE_DIR, "usrp2m17.json"), "The node's M17",
                       "This node's M17 stops. M17 on the DMR handheld keeps working.")),
    ("svxlink", Other("SvxLink", ("svxlink.service", "svxlink-usrp.service", "remotetrx.service", "svxreflector.service"), os.path.join(STATE_DIR, "svxlink.json"),
                      "The node's SvxLink and its reflector", "SvxLink stops, with its link to the reflector.")),
])
OTHERS_LOCK = threading.RLock()


def units_now(units):
    names = [name for name in units if any(os.path.lexists(os.path.join(folder, name)) for folder in UNIT_DIRS)]
    if not names:
        return {}
    info = svc_unit_info(names, lambda args: _run(["systemctl", *args]))
    now = time.clock_gettime(time.CLOCK_MONOTONIC)
    out = {}
    for name in names:
        state, text, _found = svc_classify(info.get(name, {}), now)
        out[name] = {"enabled": bool(glob.glob(os.path.join(glob.escape(UNIT_DIR), "*.wants", name))),
                     "active": info.get(name, {}).get("ActiveState", "") in ("active", "activating", "reloading"), "text": text, "tone": SVC_TONES[state]}
    return out


def units_kept(other):
    try:
        with open(other.path, encoding="utf-8") as fh:
            kept = json.load(fh)
    except (OSError, ValueError):
        return {}
    if not isinstance(kept, dict):
        return {}
    return {name: {key: kept[name].get(key) is True for key in ("enabled", "active")}
            for name in other.units if isinstance(kept.get(name), dict)}


def unit_words(names):
    return ", ".join(name.split(".")[0] for name in names)


def units_off(other, say):
    with OTHERS_LOCK:
        rows = {name: row for name, row in units_now(other.units).items() if row["enabled"] or row["active"]}
        if not rows:
            return ""
        kept = units_kept(other)
        for name, row in rows.items():
            old = kept.get(name, {})
            kept[name] = {key: row[key] or old.get(key, False) for key in ("enabled", "active")}
        os.makedirs(STATE_DIR, exist_ok=True)
        atomic_write(other.path, json.dumps(kept, indent=2, sort_keys=True) + "\n")
        done = _systemctl("disable", "--now", *rows)
        bad = "" if done.returncode == 0 else "%s could not be turned off (%s): %s" % (other.name, unit_words(rows), _why(done))
        say(bad or "Turned off %s: %s" % (other.name, unit_words(rows)))
        return bad


def units_back(other, say, kept=None):
    with OTHERS_LOCK:
        kept, there, bad = kept or units_kept(other), units_now(other.units), ""
        for verb, key in (("enable", "enabled"), ("start", "active")):
            names = [name for name in kept if name in there and kept[name][key]]
            if names:
                done = _systemctl(verb, *names)
                if done.returncode != 0:
                    bad = "%s could not be turned back on (%s %s): %s" % (other.name, verb, unit_words(names), _why(done))
                say(bad if done.returncode != 0 else "%s: %s %s" % (other.name, verb, unit_words(names)))
        if not bad and os.path.exists(other.path):
            os.remove(other.path)
        return bad


def others_back(say):
    for other in OTHERS.values():
        if units_kept(other):
            units_back(other, say)


def other_switch(key, on):
    other = OTHERS.get(key) if isinstance(key, str) else None
    if other is None or not isinstance(on, bool):
        return 400, "Pick a service, and on or off."
    say = lambda text: log_event(text, "warn" if "could not" in text else "info")
    with OTHERS_LOCK:
        there = units_now(other.units)
        if not there:
            return 409, "%s is not installed on this Pi." % other.name
        if any(row["enabled"] or row["active"] for row in there.values()) == on:
            return 200, "%s is already %s." % (other.name, "on" if on else "off")
        if not on:
            bad = units_off(other, say)
            return (500, bad) if bad else (200, "%s is off." % other.name)
        if other is DVSWITCH and units_state()[HOST_UNIT]["active"] in ("active", "activating"):
            return 409, "DVSwitch can't run beside the hotspot. Press Transmit off on the Gateway tab first."
        kept = {name: row for name, row in units_kept(other).items() if name in there and (row["enabled"] or row["active"])}
        if not kept and len(there) > 1:
            return 409, "%s was not turned off here, so this page can't tell which of its services to start: %s. Start them where you stopped them." % (other.name, unit_words(there))
        kept = {name: {"enabled": row["enabled"], "active": True} for name, row in kept.items()} or {name: {"enabled": True, "active": True} for name in there}
        bad = units_back(other, say, kept)
        return (500, bad) if bad else (200, "%s is on.%s" % (other.name, " Transmit on turns it off again." if other is DVSWITCH and hotspot_complete() else ""))


def others_view(running):
    there = units_now([name for other in OTHERS.values() for name in other.units])
    if not there:
        return []
    out = []
    for key, other in OTHERS.items():
        rows = {name: there[name] for name in other.units if name in there}
        on = {name: row for name, row in rows.items() if row["enabled"] or row["active"]}
        up = [row for row in on.values() if row["tone"] == "ok"]
        bad = next(((name, row) for name, row in on.items() if row["tone"] != "ok"), None)
        if not rows:
            text, tone = "Not installed", "off"
        elif not on:
            text, tone = "Off while the hotspot runs" if other is DVSWITCH and running else "Off", "off"
        elif bad:
            text, tone = (bad[0].split(".")[0] + ": " if len(on) > 1 else "") + bad[1]["text"], bad[1]["tone"]
        else:
            text, tone = up[0]["text"] if len(up) == 1 else "%d services running" % len(up), "ok"
        out.append({"key": key, "name": other.name, "about": other.about, "stops": other.stops, "found": bool(rows), "on": bool(on), "text": text, "tone": tone})
    return out


HOTSPOT_LOCK = threading.RLock()


def write_ini(name, text):
    make_config_dir()
    atomic_write(ini_path(name), text, mode=0o600, skip_same=True)


def write_host_file(settings, port=None):
    if port is None:
        radio = find_radio()
        port = radio["port"] if radio else _last_port()
    write_ini(HOST_INI, mmdvm_ini(settings, port))


def write_net_file(settings):
    write_ini(NET_INI, gateway_ini(settings))


def write_hotspot_files(settings, port=None):
    write_host_file(settings, port)
    write_net_file(settings)


def bridge_files(settings, bridge):
    return OrderedDict([(ini_path(name), ini_text(name, settings)) for name in bridge.inis] +
                       [(bridge.json, rooms_json(settings, bridge)), (OWN_ID_PATH, "%s\t%s\n" % (settings["radio"]["id"], settings["radio"]["call"]))])


def bridge_old(settings, bridge):
    if not bridge_used(settings, bridge):
        return False
    if bridge_units_old(bridge) or (bridge is NXDN and settings["radio"]["nxid"] and not os.path.exists(NX_OWN_PATH)):
        return True
    for path, text in bridge_files(settings, bridge).items():
        try:
            with open(path, encoding="utf-8") as fh:
                if fh.read() != text:
                    return True
        except OSError:
            return True
    return False


def write_bridge_files(settings, bridge):
    make_config_dir()
    os.makedirs(STATE_DIR, mode=0o711, exist_ok=True)
    for path, text in bridge_files(settings, bridge).items():
        atomic_write(path, text, mode=0o600 if path.endswith(".ini") else 0o644, skip_same=True)
    if bridge is NXDN:
        nx_write(settings)


def bridge_run(settings, bridge, force=False):
    ours = our_units(bridge.units)
    if not bridge_used(settings, bridge):
        if ours and os.path.exists(ini_path(bridge.inis[1])):
            _systemctl("disable", "--now", *ours)
            drop_files([ini_path(name) for name in bridge.inis])
        return
    if not force and not bridge_old(settings, bridge):
        return
    write_bridge_files(settings, bridge)
    units = bridge_units_old(bridge)
    for name, text in units:
        atomic_write(os.path.join(UNIT_DIR, name), text, mode=0o644)
    if units:
        _systemctl("daemon-reload")
        log_event("The %s services are updated." % bridge.mode)
    for verb in ("enable", "restart"):
        done = _systemctl(verb, *bridge.units)
        if done.returncode != 0:
            log_event("The %s programs could not be started: %s" % (bridge.mode, _why(done)), "err")
            return


def bridges_run(settings, force=False):
    old = [bridge for bridge in BRIDGES if force or bridge_old(settings, bridge)]
    for bridge in BRIDGES:
        bridge_run(settings, bridge, bridge in old)


def drop_hotspot_files():
    return drop_files(hotspot_files())


def hotspot_files():
    return [ini_path(name) for name in (HOST_INI, NET_INI, *BRIDGE_INIS)] + [bridge.json for bridge in BRIDGES] + [OWN_ID_PATH, NX_OWN_PATH, REPORT_PATH]


def drop_files(paths):
    gone = []
    for path in paths:
        try:
            os.remove(path)
            gone.append(path)
        except FileNotFoundError:
            pass
    return gone


def _last_port():
    try:
        with open(ini_path(HOST_INI), encoding="utf-8") as fh:
            found = re.search(r"^UARTPort=(/dev/\S+)$", fh.read(), re.M)
        if found:
            return found.group(1)
    except OSError:
        pass
    return "/dev/ttyACM0"


def edits_id(prog):
    ours = "".join(repr(prog[key]) for key in ("edits", "files", "parts") if key in prog)
    return "-" + hashlib.sha256(ours.encode()).hexdigest()[:8] if ours else ""


def bridge_wanted(settings, bridge):
    return bool(bridge_row(settings, bridge) and bridge_row(settings, bridge)["on"])


def keys_wanted(settings):
    return HOTSPOT_KEYS + tuple(key for bridge in BRIDGES if bridge_wanted(settings, bridge) for key in bridge.keys)


def old_programs(job):
    wanted = keys_wanted(settings_now())
    return [prog["name"] for key, prog in PROGRAMS.items()
            if key in wanted and job["commits"].get(key) and job["commits"][key] != prog["commit"] + edits_id(prog) and os.path.isfile(program_path(key))]


def programs_ready():
    return all(os.path.isfile(program_path(key)) for key in HOTSPOT_KEYS)


def hotspot_complete():
    return programs_ready() and all(unit_owner(name) == "ours" for name in HOTSPOT_UNITS)


def bridge_ready(bridge):
    return all(os.path.isfile(program_path(key)) for key in bridge.keys) and all(unit_owner(name) == "ours" for name in bridge.units)


def bridge_used(settings, bridge):
    return bridge_wanted(settings, bridge) and bridge_ready(bridge)


def bridges_missing(settings):
    return [bridge.name for bridge in BRIDGES if bridge_wanted(settings, bridge) and not bridge_ready(bridge)] if hotspot_complete() else []


def file_old(name, text):
    try:
        with open(ini_path(name), encoding="utf-8") as fh:
            return fh.read() != text
    except OSError:
        return False


def networks_restart(rooms=True):
    with HOTSPOT_LOCK:
        settings, port = settings_now(), _last_port()
        both = file_old(HOST_INI, mmdvm_ini(settings, port))
        if both:
            write_host_file(settings, port)
        write_net_file(settings)
        if rooms:
            bridges_run(settings)
        began = time.time()
        done = _systemctl("restart", NET_UNIT)
        WATCH.restarted(began)
        if both and done.returncode == 0:
            done = _systemctl("try-restart", HOST_UNIT)
        WATCH.hurry()
    return "" if done.returncode == 0 else _why(done)


def hotspot_start(settings, say=None):
    units_off(DVSWITCH, say or (lambda text: log_event(text, "warn")))
    with HOTSPOT_LOCK:
        write_hotspot_files(settings)
        bridges_run(settings, True)
        for verb in ("enable", "restart"):
            done = _systemctl(verb, NET_UNIT, HOST_UNIT)
            if done.returncode != 0:
                return _why(done)
    return ""


def _job_blank():
    return {"action": "", "pid": 0, "running": False, "started": 0, "ended": 0, "ok": False, "message": "", "line": "",
            "steps": {}, "commits": {}, "versions": {}}


def job_load():
    job = _job_blank()
    try:
        with open(JOB_PATH, encoding="utf-8") as fh:
            raw = json.load(fh)
    except (OSError, ValueError):
        return job
    if isinstance(raw, dict):
        for key, blank in job.items():
            if type(raw.get(key)) in ((int, float) if type(blank) is int else (type(blank),)):
                job[key] = raw[key]
    return job


def job_save(job):
    os.makedirs(STATE_DIR, mode=0o711, exist_ok=True)
    atomic_write(JOB_PATH, json.dumps(job, sort_keys=True), mode=0o600)


def _pid_is_job(pid, word=b"--hotspot"):
    if not pid:
        return False
    try:
        with open("/proc/%d/cmdline" % pid, "rb") as fh:
            return word in fh.read()
    except OSError:
        return False


def job_now():
    job = job_load()
    if job["running"] and not _pid_is_job(job["pid"]):
        if time.time() - job["started"] > 20 or job["pid"]:
            job["running"] = False
            job["ok"] = False
            job["message"] = "It stopped before it finished."
            for key, state in job["steps"].items():
                if state == "run":
                    job["steps"][key] = "stop"
    return job


def job_leftovers(job):
    if job["running"]:
        return False
    pieces = os.path.isdir(BUILD_DIR) or (bool(job["action"]) and not job["ok"])
    if hotspot_complete():
        return pieces
    return pieces or os.path.isdir(PROGRAM_DIR) or bool(our_units(HOTSPOT_UNITS + BRIDGE_UNITS))


def step_log(key):
    return os.path.join(STATE_DIR, "install-%s.log" % key)


def step_stamp(key):
    try:
        st = os.stat(step_log(key))
    except OSError:
        return ""
    return "%d.%d" % (st.st_mtime_ns, st.st_size) if st.st_size else ""


def job_progress(job):
    if not job["running"]:
        return ""
    try:
        with open(PROGRESS_PATH, encoding="utf-8") as fh:
            return fh.read(2000)
    except OSError:
        return ""


def job_steps(job, radio, units):
    out = []
    settings, complete = settings_now(), hotspot_complete()
    wanted, bridges = keys_wanted(settings), [bridge for bridge in BRIDGES if bridge_wanted(settings, bridge)]
    for key, (name, note) in STEPS.items():
        if key in BRIDGE_KEYS and key not in wanted:
            continue
        state = job["steps"].get(key, "")
        if job["running"] and state == "run":
            pass
        elif key == "radio":
            state = "ok" if radio else "wait"
            note = radio["dev"] + ", USB ID 1FC9:0094" if radio else "Plug the DM-1701 in and switch it on"
        elif key in PROGRAMS:
            if os.path.isfile(program_path(key)) and state not in ("fail", "stop"):
                state = "ok"
            if state == "ok" and job["commits"].get(key):
                note = "%s, version %s" % (note, job["commits"][key][:7])
        elif key == "tools" and complete and state not in ("fail", "stop"):
            state = "ok"
        elif key == "boot":
            on = [units.get(name, {}).get("enabled") for name in (*HOTSPOT_UNITS, *[unit for bridge in bridges for unit in bridge.units])]
            if complete and all(on):
                state = "ok"
            elif complete and state not in ("fail", "stop"):
                state = "wait"
                note = "Starts when your settings are saved"
        out.append({"key": key, "name": name, "note": note, "state": state, "log": step_stamp(key)})
    return out


def _job_log(path: str) -> str:
    try:
        with open(path, "rb") as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - 65536))
            return f.read().decode("utf-8", "replace")
    except OSError:
        return ""


def job_spawn(action, **more):
    return unit_spawn(JOB_UNIT, "--hotspot", action, "-p", "Nice=10", "-p", "IOSchedulingClass=idle", "-p", "OOMScoreAdjust=500", "-p", "KillMode=mixed", **more)


def unit_spawn(unit, option, value, *limits, tool=""):
    if not shutil.which("systemd-run"):
        return "This system has no systemd-run, so the job can't be started."
    _systemctl("reset-failed", unit + ".service")
    cmd = ["systemd-run", "--unit=" + unit, "--collect", *limits, "/usr/bin/python3", tool or os.path.realpath(__file__), option, value]
    try:
        done = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return "The job could not be started: %s" % exc
    return "" if done.returncode == 0 else "The job could not be started: " + _why(done)


_JOB_START = threading.Lock()
NO_RESET = "There is nothing to reset. A working install is never touched."


def job_start(action):
    with _JOB_START:
        job = job_now()
        if job["running"]:
            return 409, "The install is running."
        if swap_now()["running"]:
            return 409, "This page is being updated. Try again in a minute or two."
        if action == "reset":
            if not job_leftovers(job):
                return 409, NO_RESET
        else:
            why = other_hotspot()
            if why:
                return 409, why
            if action == "install" and hotspot_complete():
                return 409, "The hotspot programs are already installed."
            if action == "update" and not (hotspot_complete() and (old_programs(job) or bridges_missing(settings_now()))):
                return 409, "There is nothing to update."
        new = dict(_job_blank(), action=action, running=True, started=time.time(),
                   commits=job["commits"], versions=job["versions"])
        job_save(new)
        bad = job_spawn(action)
        if bad:
            job_save(dict(new, running=False, message=bad))
            return 500, bad
    log_event("Hotspot programs: %s started" % action)
    return 200, "Resetting." if action == "reset" else "Started. This takes a while on a Pi Zero 2 W. You can close this page."


def slow_set(choice):
    if choice not in SLOW_CHOICES:
        return 400, "Pick Auto, On or Off."
    change_settings(lambda new: new.update(slow=choice))
    log_event("Slow internet: %s" % choice)
    return 200, "Slow internet: %s.%s" % (choice.capitalize(), " It counts from the next download on." if job_now()["running"] else "")


def stop_text(action):
    if action in ("rebuild", "update"):
        return "Stopped. The installed programs were left alone. Reset clears what the build left."
    return "Stopped. Install carries on from the last finished step. Reset clears it."


def job_stop():
    job = job_now()
    if not job["running"]:
        return 409, "Nothing is running."
    done = _systemctl("stop", JOB_UNIT + ".service", timeout=60)
    if done.returncode != 0:
        return 500, "It could not be stopped: " + _why(done)
    log_event("Hotspot programs: stopped from the page")
    return 200, stop_text(job["action"])


class JobError(Exception):
    pass


class JobStopped(JobError):
    pass


class Refused(JobError):
    pass


def stream_job(argv, line_cb, status_cb, timeout=1800, env=None, stall=20):
    import codecs
    import os
    import re
    import select
    import signal
    import subprocess
    import time
    status_re = re.compile(r"^(?:dlstatus|pmstatus):[^:]*:(\d+)(?:\.\d+)?:")
    argv = list(argv)
    if argv and os.path.basename(argv[0]) == "apt-get":
        argv[1:1] = ["-o", "APT::Status-Fd=1"]
    try:
        proc = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, env=env, start_new_session=True)
    except OSError as exc:
        line_cb("could not run %s: %s" % (argv[0], exc))
        return 127
    fd = proc.stdout.fileno()
    decode = codecs.getincrementaldecoder("utf-8")("replace").decode
    start = moved = time.monotonic()
    pending, pct, shown, timed_out = "", None, 0.0, False
    while True:
        ready = select.select([fd], [], [], 1.0)[0]
        now = time.monotonic()
        if ready:
            chunk = os.read(fd, 65536)
            if not chunk:
                break
            parts = re.split(r"[\r\n]", pending + decode(chunk))
            pending = parts.pop()
            for line in parts:
                m = status_re.match(line)
                if m:
                    if int(m.group(1)) != pct:
                        pct, moved = min(100, int(m.group(1))), now
                elif line.strip():
                    moved = now
                    line_cb(line)
        elif proc.poll() is not None:
            break
        if now - shown >= 1.0:
            shown = now
            text = "\u25b6 "
            if pct is not None:
                full = pct // 5
                text += "\u2588" * full + "\u2591" * (20 - full) + " %d%%  " % pct
            text += "%d s" % (now - start)
            if now - moved >= stall:
                text += "  No data for %d s. It may have stalled." % (now - moved)
            status_cb(text, pct)
        if now - start > timeout:
            timed_out = True
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except OSError:
                proc.kill()
            break
    if pending.strip() and not status_re.match(pending):
        line_cb(pending)
    proc.stdout.close()
    rc = proc.wait()
    status_cb("", None)
    if timed_out:
        line_cb("timed out after %d s and was stopped" % timeout)
        return 124
    return rc


_APT_DIRS = ("/var/cache/apt/archives", "/var/cache/apt/archives/partial", "/var/lib/apt/lists/partial")
_APT_NEED_RE = re.compile(r"^(?:Need to get|\s*Download size:)\s+([\d.,]+) ?([kMGT]?)B(?: ?/ ?[\d.,]+ ?[kMGT]?B)?(?: of archives.*)?$")
_APT_COUNT_RE = re.compile(r"^(\d+) upgraded, (\d+) newly installed, (?:(\d+) reinstalled, )?(?:\d+ downgraded, )?\d+ to remove")
_APT_GET_RE = re.compile(r"^(?:Get|Hit|Ign|Err):(\d+) ")
_APT_STALL_SEC = 20
_DPKG_PROGRESS_RE = re.compile(r"^\(Reading database \.\.\.\s*(?:\d+%)?\s*$")


def _apt_bytes(num: str, unit: str) -> float:
    try:
        return float(num.replace(",", "")) * 1000 ** " kMGT".index(unit or " ")
    except ValueError:
        return 0.0


def _apt_size_text(n: float) -> str:
    return f"{n / 1e6:.1f} MB" if n >= 1e6 else f"{n / 1e3:.0f} kB"


def _apt_bar(share: float) -> str:
    full = int(min(1.0, max(0.0, share)) * 20)
    return "\u2588" * full + "\u2591" * (20 - full) + f" {int(min(1.0, max(0.0, share)) * 100)}%"


class _AptProgress:
    def __init__(self, dirs: tuple = _APT_DIRS, now: float | None = None):
        self.dirs = dirs
        self.phase = ""
        self.need = self.base = 0.0
        self.steps = self.done = self.item = 0
        self.files: list[str] = []
        self.sizes = (0.0, 0.0)
        self.trail: deque = deque()
        self.moved = time.time() if now is None else now
        self._measure()

    def _measure(self) -> None:
        sizes, files = [], []
        for d in self.dirs:
            total = 0.0
            try:
                with os.scandir(d) as it:
                    for e in it:
                        if not e.is_file(follow_symlinks=False) or e.name == "lock":
                            continue
                        st = e.stat(follow_symlinks=False)
                        total += st.st_size
                        if d == self.dirs[1]:
                            files.append((st.st_mtime, e.name.split("_", 1)[0]))
            except OSError:
                total += 0.0
            sizes.append(total)
        self.sizes = (sizes[0] + sizes[1], sizes[2])
        self.files = [name for _t, name in sorted(files, reverse=True)[:2]]

    def _start(self, phase: str, now: float) -> None:
        self.phase = phase
        self.moved = now
        self.trail.clear()

    def feed(self, line: str, now: float) -> None:
        line = line.rstrip()
        m = _APT_COUNT_RE.match(line)
        if m:
            self.steps, self.done = 2 * sum(int(x or 0) for x in m.groups()), 0
            return
        m = _APT_NEED_RE.match(line)
        if m:
            self.need, self.base = _apt_bytes(m.group(1), m.group(2)), self.sizes[0]
            self._start("get" if self.need > 0 else "", now)
            return
        m = _APT_GET_RE.match(line)
        if m:
            if not self.phase or self.phase == "set":
                self._start("lists", now)
            self.item, self.moved = int(m.group(1)), now
        elif line.startswith("Fetched ") or line.startswith("Reading package lists"):
            self.phase = "" if self.phase in ("get", "lists") else self.phase
        elif line.startswith(("Unpacking ", "Setting up ")):
            self.phase = "set"
            self.done += 1

    def text(self, now: float) -> str:
        before = self.sizes
        self._measure()
        if self.sizes != before:
            self.moved = now
        idle = int(now - self.moved)
        wait = f"\nNo data for {idle} s. The connection may have stopped." if idle >= _APT_STALL_SEC else ""
        if self.phase == "lists":
            return f"\u25b6 Downloading package lists: item {self.item}" + wait
        if self.phase == "set" and self.steps:
            return f"\u25b6 Installing {_apt_bar(self.done / self.steps)}  step {min(self.done, self.steps)} of {self.steps}"
        if self.phase != "get":
            return ""
        got = min(self.need, max(0.0, self.sizes[0] - self.base))
        self.trail.append((now, got))
        while len(self.trail) > 2 and now - self.trail[0][0] > 10:
            self.trail.popleft()
        t0, b0 = self.trail[0]
        rate = max(0.0, got - b0) / (now - t0) if now > t0 else 0.0
        out = f"\u25b6 Downloading {_apt_bar(got / self.need)}  {_apt_size_text(got)} of {_apt_size_text(self.need)}"
        if rate >= 100 and not wait:
            left = int((self.need - got) / rate)
            out += f"  {_apt_size_text(rate)}/s  " + (f"{left // 60} min {left % 60} s left" if left >= 60 else f"{left} s left")
        return out + ("\n" + ", ".join(self.files) if self.files else "") + wait


def _proc_table():
    table = {}
    for name in os.listdir("/proc"):
        if not name.isdigit():
            continue
        pid = int(name)
        try:
            with open(f"/proc/{pid}/stat", encoding="utf-8", errors="replace") as fh:
                stat = fh.read()
            ppid = int(stat[stat.rindex(")") + 2:].split()[1])
            with open(f"/proc/{pid}/cmdline", "rb") as fh:
                argv = [a.decode("utf-8", "replace") for a in fh.read().split(b"\0") if a]
        except (OSError, ValueError, IndexError):
            continue
        table[pid] = (ppid, argv)
    return table


GIT_RE = re.compile(r"^(?:remote: )?(\w+ \w+): +(\d+)% \(")


class GitProgress:
    def __init__(self):
        self.now = None

    def feed(self, line, now):
        found = GIT_RE.match(line)
        if found:
            self.now = (found.group(1), int(found.group(2)))
        return bool(found) and not line.rstrip().endswith("done.")

    def text(self, now):
        return "\u25b6 %s %s" % (self.now[0], _apt_bar(self.now[1] / 100)) if self.now else ""


class FilesProgress(GitProgress):
    def __init__(self, at, group, total):
        super().__init__()
        self.at, self.group, self.total = at, group, total

    def text(self, now):
        at = self.at + (self.group * self.now[1] // 100 if self.now and self.now[0] == "Receiving objects" else 0)
        return "\u25b6 Downloading %s  file %d of %d" % (_apt_bar(at / self.total), at, self.total)


class MakeProgress:
    def __init__(self, total):
        self.total = total
        self.at = 0

    def feed(self, line, now):
        self.at += " -c " in line
        return False

    def text(self, now):
        at = min(self.at, self.total)
        return "\u25b6 Building %s  file %d of %d" % (_apt_bar((at - 1) / self.total), at, self.total) if at else ""


class Job:
    def __init__(self, action):
        old = job_load()
        self.state = dict(_job_blank(), action=action, running=True, pid=os.getpid(), started=old["started"] or time.time(),
                          commits=old["commits"], versions=old["versions"])
        os.makedirs(STATE_DIR, mode=0o711, exist_ok=True)
        os.chmod(STATE_DIR, 0o711)
        os.makedirs(RUN_DIR, mode=0o755, exist_ok=True)
        for path in glob.glob(os.path.join(glob.escape(STATE_DIR), "install*.log")):
            os.remove(path)
        self.log = None
        self.shown = None
        self.careful = None
        self.checked = set()
        self.build = BUILD_DIR
        self.progress("")
        self.save()

    def save(self):
        job_save(self.state)

    def start(self, key):
        self.close()
        self.path = step_log(key)
        self.log = open(self.path, "w", encoding="utf-8")
        os.chmod(self.path, 0o600)

    def begin(self, step):
        self.start(step)
        self.mark(step, "run")
        self.say(STEPS[step][0])

    def write(self, text):
        self.log.write(text + "\n")
        self.log.flush()

    def say(self, text):
        self.write("== %s  %s" % (time.strftime("%H:%M:%S"), text))

    def button(self):
        return {"install": "Install", "update": "Update"}.get(self.state["action"], "Build again")

    def said(self):
        return _job_log(self.path).rsplit("\n$ ", 1)[-1]

    def auto(self, careful, why):
        self.careful = careful
        self.state["line"] = "Auto: %s, %s." % ("on" if careful else "off", why)
        self.say("Slow internet, " + self.state["line"])
        self.save()

    def slow(self):
        choice = load_settings()["slow"]
        if choice != "auto":
            return choice == "on"
        if self.careful is None:
            self.say("Testing the internet line.")
            try:
                _gh_fetch_impl(GITHUB_RAW_BASE + "/README.md", GITHUB_LIST_MAX_BYTES, head=LINE_TEST_BYTES)
                self.auto(gh_link_slow(), "the line ran at %s" % (gh_link_note() or "full speed"))
            except (GhRejected, OSError):
                self.auto(True, "the test of the line did not get through")
        return self.careful

    def broke(self):
        if load_settings()["slow"] == "auto" and not self.careful:
            self.auto(True, "a download broke off")
        return self.slow()

    def mark(self, step, state):
        self.state["steps"][step] = state
        self.save()

    def progress(self, text):
        if text != self.shown:
            self.shown = text
            atomic_write(PROGRESS_PATH, text, mode=0o600)

    def setup(self, cmd, builder):
        env = dict(os.environ, DEBIAN_FRONTEND="noninteractive", GIT_TERMINAL_PROMPT="0", LC_ALL="C.UTF-8")
        if builder:
            env["HOME"] = self.build
            if os.geteuid() == 0:
                who = pwd.getpwnam("nobody")
                cmd = ["setpriv", "--reuid=%d" % who.pw_uid, "--regid=%d" % who.pw_gid, "--clear-groups", *cmd]
        return list(cmd), env

    def run(self, cmd, builder=False, timeout=3600, meter=None, stall=20):
        name = os.path.basename(cmd[0])
        cmd, env = self.setup(cmd, builder)
        self.write("$ " + shlex.join(cmd))
        apt = _AptProgress() if name == "apt-get" else None
        meter = apt or meter

        def line(text):
            if _DPKG_PROGRESS_RE.match(text) or (meter and meter.feed(text, time.time())):
                return
            self.write(text)

        def status(text, pct):
            bar = meter.text(time.time()) if text and meter else ""
            self.progress(bar if bar and apt else bar + "  " + text[2:] if bar else text)
        code = stream_job(cmd, line, status, timeout, env, stall)
        if code == 124:
            raise JobError("%s took too long and was stopped." % name)
        return code

    def read(self, cmd, builder=False, cwd=None, timeout=60):
        cmd, env = self.setup(cmd, builder)
        try:
            done = subprocess.run(cmd, cwd=cwd, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace",
                                  timeout=timeout, start_new_session=True)
        except (OSError, subprocess.TimeoutExpired) as exc:
            return 127, "", str(exc)
        return done.returncode, done.stdout, done.stderr

    def kill(self):
        kids = [pid for pid, (parent, _argv) in _proc_table().items() if parent == os.getpid()]
        for sig in (signal.SIGTERM, signal.SIGKILL):
            for pid in kids:
                try:
                    os.killpg(pid, sig)
                except OSError:
                    pass
            end = time.monotonic() + 5
            while kids and time.monotonic() < end:
                kids = [pid for pid in kids if _child_runs(pid)]
                time.sleep(0.05)

    def close(self):
        if self.log:
            self.log.close()

    def finish(self, ok, message, left="fail"):
        for key, state in self.state["steps"].items():
            if state == "run":
                self.state["steps"][key] = "ok" if ok else left
        self.say(message)
        self.progress("")
        self.state.update(running=False, ok=ok, ended=time.time(), message=message, pid=0)
        self.save()


def _child_runs(pid):
    try:
        return os.waitpid(pid, os.WNOHANG) == (0, 0)
    except ChildProcessError:
        return False


def _hc_meminfo() -> dict:
    out = {}
    try:
        for ln in Path("/proc/meminfo").read_text().splitlines():
            k, _, v = ln.partition(":")
            parts = v.split()
            if parts and parts[0].isdigit():
                out[k.strip()] = int(parts[0]) // 1024
    except OSError:
        pass
    return out


def build_jobs():
    total = _hc_meminfo().get("MemTotal", 0)
    return max(1, min(4, os.cpu_count() or 1, total // 900))


def packages_missing(job):
    out = job.read(["dpkg-query", "-W", "-f=${Package} ${db:Status-Abbrev}\n", *PACKAGES])[1]
    have = {line.split()[0].split(":")[0] for line in out.splitlines() if line.endswith(" ii ") or line.rstrip().endswith(" ii")}
    return [name for name in PACKAGES if name not in have]


def packages_mend(job):
    if not shutil.which("dpkg"):
        return
    if job.read(["dpkg", "--audit"])[1].strip():
        job.say("An earlier package install was cut off. Finishing it.")
        job.run(["dpkg", "--force-confdef", "--force-confold", "--configure", "-a"], timeout=1800)


def keep_trying(job, attempt, arrived=lambda: 0):
    idle, had = 0, arrived()
    while not attempt():
        if REFUSED_RE.search(job.said()):
            raise Refused("The download was refused. The output says why.")
        now = arrived()
        idle, had = 0 if now > had else idle + 1, now
        if idle >= SLOW_TRIES:
            return False
        wait = SLOW_WAITS[min(idle, len(SLOW_WAITS) - 1)]
        job.say("The download broke off. Carrying on in %d s." % wait)
        time.sleep(wait)
    return True


def lists_age():
    if not glob.glob(os.path.join(glob.escape(LISTS_DIR), "*_Packages*")):
        return None
    return max(0, time.time() - os.stat(LISTS_DIR).st_mtime)


def tools_slow(job, apt, missing):
    apt = [*apt, *SLOW_APT]
    install = [*apt, "install", "-y", "--no-install-recommends"]

    def refresh():
        if job.run([*apt, "update"], timeout=SLOW_SEC) != 0:
            job.say("The package list could not be refreshed. Trying with the one that is here.")

    def get():
        return keep_trying(job, lambda: job.run([*install, "--download-only", *missing], timeout=SLOW_SEC) == 0, lambda: _AptProgress().sizes[0])
    age = lists_age()
    fresh = age is None or age > LISTS_KEEP_SEC
    if fresh:
        refresh()
    else:
        job.say("The package list is less than a week old, so it is not downloaded again.")
    try:
        done = get()
    except Refused:
        if fresh:
            raise JobError("The packages could not be installed. The output says why.")
        refresh()
        done = get()
    if not done:
        raise JobError(KEPT % ("The packages", job.button()))
    if job.run([*install, *missing], timeout=SLOW_SEC) != 0:
        raise JobError("The packages could not be installed. The output says why.")


def step_tools(job):
    packages_mend(job)
    missing = packages_missing(job)
    if not missing:
        job.say("Every package is already here.")
        return
    job.say("Not here yet: %s" % ", ".join(missing))
    apt = ["apt-get", "-o", "DPkg::Lock::Timeout=300"]
    if job.slow():
        tools_slow(job, apt, missing)
        return
    if job.run([*apt, "update"], timeout=1200) != 0:
        job.say("The package list could not be refreshed. Trying with the one that is here.")
    if job.run([*apt, "install", "-y", "--no-install-recommends", *missing], timeout=3600) != 0:
        if re.search(r"(?:Failed|Unable) to fetch", job.said()) and job.broke():
            tools_slow(job, apt, missing)
            return
        raise JobError("The packages could not be installed. The output says why.")


def edit_source(job, prog, src):
    texts, swap = dict(prog.get("files", {})), prog.get("swap", ())
    try:
        for name, edits in prog["edits"]:
            with os.fdopen(os.open(os.path.join(src, name), os.O_RDONLY | os.O_NOFOLLOW), "r", encoding="utf-8", newline="") as fh:
                text = swap_names(fh.read(), swap)
            for old, new in edits:
                if text.count(old) != 1:
                    raise ValueError("the lines to change in %s are not there" % name)
                text = text.replace(old, new)
            texts[swap_names(name, swap)] = text
        for name, text in texts.items():
            os.makedirs(os.path.dirname(os.path.join(src, name)), exist_ok=True)
            with os.fdopen(os.open(os.path.join(src, name), os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o644), "w", encoding="utf-8", newline="") as fh:
                fh.write(text)
    except (OSError, ValueError) as exc:
        if "lack" not in prog:
            raise JobError("%s can't be built: %s." % (prog["name"], exc))
        job.say("%s is built as it is (%s). %s" % (prog["name"], exc, prog["lack"]))
        return
    job.say("Changed %s: %s." % (_spell([name.rsplit("/", 1)[-1] if name.startswith("../") else name for name in texts]), prog["fix"]))


def put_program(made, path, owner):
    with os.fdopen(os.open(made, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as src:
        found = os.fstat(src.fileno())
        if not stat.S_ISREG(found.st_mode) or found.st_uid != owner:
            raise OSError("it is not the file that was built")
        os.makedirs(os.path.dirname(path), mode=0o755, exist_ok=True)
        with open(path + ".new", "wb") as out:
            shutil.copyfileobj(src, out)
    os.chmod(path + ".new", 0o755)
    os.replace(path + ".new", path)


def source_kept(prog):
    return os.path.join(SOURCE_DIR, os.path.basename(prog["url"]))


def source_open(job, prog, src):
    kept = source_kept(prog)
    if os.path.isdir(kept) and kept not in job.checked:
        job.run(["find", kept, "(", "-name", "*.lock", "-o", "-name", "tmp_*", ")", "-type", "f", "-delete"], builder=True)
        packs = sorted(glob.glob(os.path.join(glob.escape(kept), "objects", "pack", "*.idx")))
        bad = packs and job.run(["git", "--git-dir=" + kept, "verify-pack", *packs], builder=True) != 0
        if bad:
            job.say("The kept source code of %s is damaged. It is downloaded again." % prog["name"])
        if bad or not packs:
            shutil.rmtree(kept, ignore_errors=True)
    shutil.rmtree(src, ignore_errors=True)
    for cmd in (["git", "init", "-q", "--separate-git-dir", kept, src], ["git", "-C", src, "config", "remote.origin.url", prog["url"]]):
        if job.run(cmd, builder=True) != 0:
            raise Refused("git could not make the build folder.")
    was = job.read(["git", "-C", src, "rev-parse", "-q", "--verify", "refs/kept/source"], builder=True)[1].strip()
    if re.fullmatch("[0-9a-f]{40}", was):
        job.run(["git", "-C", src, "update-ref", "refs/kept/" + was, was], builder=True)
    job.checked.add(kept)


def source_whole(job, prog, src):
    for tries in range(3):
        if job.run(["git", "-C", src, "-c", "http.lowSpeedLimit=500", "-c", "http.lowSpeedTime=90", "-c", "fetch.unpackLimit=1", "fetch", "--progress", "--no-filter",
                    "--depth", "1", "origin", prog["commit"]], builder=True, timeout=1800, meter=GitProgress()) == 0:
            return True
        if not REFUSED_RE.search(job.said()) and job.broke():
            return False
        time.sleep(RETRY_SEC * tries)
    raise JobError("%s could not be downloaded from GitHub. Check the internet connection." % prog["name"])


def source_pieces(job, prog, src):
    source_open(job, prog, src)
    git, commit, folder = ["git", "-C", src, *SLOW_GIT], prog["commit"], prog.get("folder", "")

    def get(meter, *what):
        cmd = [*git, "fetch", "--progress", "--filter=blob:none", *what]
        if not keep_trying(job, lambda: job.run(cmd, builder=True, timeout=SLOW_SEC, meter=meter) == 0):
            raise JobError(KEPT % (prog["name"], job.button()))

    def lacking():
        code, out, _why_ = job.read([*git, "rev-list", "--objects", "--missing=print", "--no-object-names", commit], builder=True)
        gone = {line[1:] for line in out.splitlines() if line.startswith("?")}
        return None if code or commit in gone else gone
    if lacking() is None and (job.slow() or not source_whole(job, prog, src)):
        get(GitProgress(), "--depth", "1", "origin", commit)
    code, out, why = job.read([*git, "ls-tree", "-r", "-z", commit, "--", folder or "."], builder=True)
    files = {name: line.split()[2] for line, _tab, name in (row.partition("\t") for row in out.split("\0") if row) if re.search(prog.get("only", SOURCE_RE), name)}
    lack = lacking()
    if code or lack is None or not files:
        raise Refused(why.strip() or "git could not read the download.")
    need = [blob for blob in dict.fromkeys(files.values()) if blob in lack]
    total = len(set(files.values()))
    job.say("%s needs %d files, %s." % (prog["name"], total, "%d are here. The rest comes in groups of %d" % (total - len(need), SLOW_GROUP) if need else "all are here"))
    for at in range(0, len(need), SLOW_GROUP):
        group = need[at:at + SLOW_GROUP]
        get(FilesProgress(total - len(need) + at, len(group), total), "--no-tags", "--no-write-fetch-head", "--recurse-submodules=no", "origin", *group)
    for cmd in (["update-ref", "--no-deref", "HEAD", commit], ["update-ref", "refs/kept/source", commit], ["update-ref", "refs/kept/" + commit, commit], ["read-tree", commit], ["checkout-index", "-f", "--", *files]):
        if job.run([*git[:3], *cmd], builder=True) != 0:
            raise Refused("git could not put the files in place.")


def source_get(job, prog, src):
    try:
        source_pieces(job, prog, src)
    except Refused as exc:
        job.say("%s Starting %s again." % (exc, prog["name"]))
        shutil.rmtree(source_kept(prog), ignore_errors=True)
        try:
            source_pieces(job, prog, src)
        except Refused:
            raise JobError("%s could not be downloaded from GitHub. The output says why." % prog["name"])


def own_sources():
    return sorted({(os.path.basename(part["url"]), part["commit"]) for prog in PROGRAMS.values() for part in (prog, *prog.get("parts", ()))})


def sources_tidy(job):
    wanted = {tuple(pair) for row in roll_rows() for pair in row["sources"]} | set(own_sources())
    for kept in filter(os.path.isdir, glob.glob(os.path.join(glob.escape(SOURCE_DIR), "*"))):
        for ref in job.read(["git", "--git-dir=" + kept, "for-each-ref", "--format=%(refname)", "refs/kept"], builder=True)[1].split():
            if ref != "refs/kept/source" and (os.path.basename(kept), os.path.basename(ref)) not in wanted:
                job.run(["git", "--git-dir=" + kept, "update-ref", "-d", ref], builder=True)


def source_ready(job, prog):
    src = os.path.join(job.build, prog["name"])
    source_get(job, prog, src)
    commit = job.read(["git", "-C", src, "rev-parse", "HEAD"], builder=True)[1].strip()
    if commit != prog["commit"]:
        raise JobError("The download of %s is not the version that was asked for." % prog["name"])
    return src, commit


def step_build(job, key):
    prog = PROGRAMS[key]
    if job.state["action"] != "rebuild" and os.path.isfile(program_path(key)) and job.state["commits"].get(key) == prog["commit"] + edits_id(prog):
        job.say("%s is already built." % prog["name"])
        return
    root = os.geteuid() == 0
    who = pwd.getpwnam("nobody") if root else pwd.getpwuid(os.geteuid())
    owner = ["-o", str(who.pw_uid), "-g", str(who.pw_gid)] if root else []
    if job.run(["install", "-d", "-m", "700", *owner, job.build, SOURCE_DIR]) != 0:
        raise JobError("The build folder could not be made.")
    free = os.statvfs(SOURCE_DIR)
    if free.f_bavail * free.f_frsize < BUILD_FREE_MB * 1048576:
        raise JobError("Building needs %d MB free on the SD card." % BUILD_FREE_MB)
    src, commit = source_ready(job, prog)
    parts = [source_ready(job, part)[0] for part in prog.get("parts", ())]
    folder = os.path.join(src, prog.get("folder", ""))
    if "edits" in prog:
        edit_source(job, prog, folder)
    jobs = build_jobs()
    make = ["make", "-C", folder.rstrip("/"), "--no-print-directory", "-j%d" % jobs, *prog["make"]]
    files = job.read([*make, "-n"], builder=True)[1].count(" -c ")
    job.say("Building %s %s, %d at a time." % (prog["name"], commit[:7], jobs))
    if job.run(make, builder=True, timeout=4 * 3600, meter=MakeProgress(files) if files else None, stall=BUILD_STALL_SEC) != 0:
        if re.search(r"\bKilled\b|out of memory|virtual memory exhausted", _job_log(job.path)[-6000:]):
            raise JobError("The Pi ran out of memory while building %s. Stop other programs, then try again." % prog["name"])
        raise JobError("%s did not build. The output says why." % prog["name"])
    made = os.path.join(folder, prog.get("made", prog["name"]))
    if os.path.islink(made) or not os.path.isfile(made):
        raise JobError("The build of %s made no program." % prog["name"])
    code, said, why = job.read([made, "-v"], builder=True, cwd=folder)
    if code < 0 or code in (126, 127):
        job.write(why.strip())
        raise JobError("%s was built but does not run on this Pi." % prog["name"])
    try:
        put_program(made, program_path(key), who.pw_uid)
    except OSError as exc:
        raise JobError("%s could not be put in its folder: %s" % (prog["name"], exc))
    job.say("Put %s in %s" % (prog["name"], program_path(key)))
    job.state["commits"][key] = commit + edits_id(prog)
    job.state["versions"][key] = " ".join(said.split())[:120] if code == 0 else ""
    for path in (src, *parts):
        shutil.rmtree(path, ignore_errors=True)


def step_boot(job):
    why = other_hotspot()
    if why:
        raise JobError(why)
    settings = load_settings()
    units = hotspot_units()
    for bridge in BRIDGES:
        if bridge_wanted(settings, bridge):
            units.update(bridge_units(bridge))
    write_reader()
    for name, text in units.items():
        atomic_write(os.path.join(UNIT_DIR, name), text, mode=0o644)
        job.say("Wrote %s" % os.path.join(UNIT_DIR, name))
    done = _systemctl("daemon-reload")
    if done.returncode != 0:
        raise JobError("systemd could not read the new services: " + _why(done))
    if settings_missing(settings):
        job.mark("boot", "wait")
        return
    bad = hotspot_start(settings, job.say)
    if bad:
        raise JobError("The hotspot could not be started: " + bad)


def build_place(job):
    builder = pwd.getpwnam("nobody").pw_uid if os.geteuid() == 0 else os.geteuid()
    for path in glob.glob(os.path.join(glob.escape(RAM_DIR), "dmrgate-build-*")):
        if os.lstat(path).st_uid in (os.geteuid(), builder):
            shutil.rmtree(path, ignore_errors=True)
    try:
        room = os.statvfs(RAM_DIR)
        if _hc_meminfo().get("MemAvailable", 0) >= RAM_BUILD_MB and room.f_bavail * room.f_frsize >= RAM_FREE_MB * 1048576 and not room.f_flag & os.ST_NOEXEC:
            job.build = tempfile.mkdtemp(prefix="dmrgate-build-", dir=RAM_DIR)
            job.say("The programs are built in memory, to spare the SD card.")
    except OSError:
        pass


def hotspot_job(action):
    if os.geteuid() != 0 and UNIT_DIR == _SYSTEMD_UNIT_DIR:
        print("Error: this needs root. Run with sudo.")
        return 1
    job = Job(action)
    job.start("reset" if action == "reset" else "radio")

    def _on_stop(signum, frame):
        raise JobStopped(stop_text(action))

    signal.signal(signal.SIGTERM, _on_stop)
    signal.signal(signal.SIGINT, _on_stop)
    try:
        if action == "reset":
            return hotspot_reset(job)
        radio = find_radio()
        job.mark("radio", "ok" if radio else "wait")
        job.say("Radio: %s" % (radio["port"] if radio else "not found. It can be plugged in later."))
        build_place(job)
        for key in ("tools", *keys_wanted(load_settings()), "boot"):
            job.begin(key)
            if key in PROGRAMS:
                step_build(job, key)
            else:
                (step_tools if key == "tools" else step_boot)(job)
            if job.state["steps"][key] == "run":
                job.mark(key, "ok")
        sources_tidy(job)
        shutil.rmtree(BUILD_DIR, ignore_errors=True)
        job.finish(True, "Finished. The hotspot programs are installed.")
        return 0
    except JobError as exc:
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        job.kill()
        job.finish(False, str(exc), "stop" if isinstance(exc, JobStopped) else "fail")
        return 1
    except Exception as exc:
        job.kill()
        job.finish(False, "It failed: %s: %s" % (type(exc).__name__, exc))
        return 1
    finally:
        if job.build != BUILD_DIR:
            shutil.rmtree(job.build, ignore_errors=True)
        job.close()


def hotspot_pieces():
    return (our_units(HOTSPOT_UNITS + BRIDGE_UNITS),
            [path for path in (PROGRAM_DIR, BUILD_DIR, SOURCE_DIR) if os.path.isdir(path)],
            [path for path in hotspot_files() if os.path.exists(path)])


def bridge_half():
    return [path for bridge in BRIDGES if not bridge_ready(bridge) for path in map(program_path, bridge.keys) if os.path.isfile(path)]


def remove_hotspot(say):
    ours, folders, _files = hotspot_pieces()
    if ours:
        _systemctl("disable", "--now", *ours)
        for name in ours:
            os.remove(os.path.join(UNIT_DIR, name))
            say("Removed %s" % os.path.join(UNIT_DIR, name))
        _systemctl("daemon-reload")
    for path in folders:
        shutil.rmtree(path)
        say("Removed %s" % path)
    for path in drop_hotspot_files():
        say("Removed %s" % path)
    units_back(DVSWITCH, say)


def reset_plan():
    job = job_now()
    if not job_leftovers(job):
        return {"ok": True, "remove": [], "keep": [], "message": "The install is running." if job["running"] else NO_RESET}
    ours, folders, files = hotspot_pieces()
    keep = ["Your settings, networks and favorites", "The Debian packages"]
    if hotspot_complete():
        ours, files = [], []
        folders = [path for path in folders if path != PROGRAM_DIR] + bridge_half()
        keep.insert(0, "The installed programs and their services")
    gone = [os.path.join(UNIT_DIR, name) for name in ours] + folders + files
    if not hotspot_complete() and units_kept(DVSWITCH):
        keep.append("DVSwitch. It is turned back on.")
    return {"ok": True, "remove": gone + ["The results and output of the last install"], "keep": keep, "message": ""}


def hotspot_reset(job):
    if hotspot_complete():
        for path in filter(os.path.isdir, (BUILD_DIR, SOURCE_DIR)):
            shutil.rmtree(path)
            job.say("Removed %s" % path)
        for path in drop_files(bridge_half()):
            job.say("Removed %s" % path)
        job.say("The installed programs were left alone.")
    else:
        remove_hotspot(job.say)
        job.state["commits"] = {}
        job.state["versions"] = {}
    packages_mend(job)
    commits, versions = job.state["commits"], job.state["versions"]
    said = "Reset done. Your settings are kept, and so are the Debian packages."
    job.finish(True, said)
    job_save(dict(_job_blank(), ok=True, message=said, commits=commits, versions=versions))
    return 0


def _run(cmd, timeout=10):
    try:
        done = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, errors="replace",
                              env=dict(os.environ, LC_ALL="C.UTF-8", SYSTEMD_COLORS="0"))
    except (OSError, subprocess.TimeoutExpired):
        return None
    return done.stdout if done.returncode == 0 else None


def svc_uptime_text(sec):
    sec = int(max(0, sec))
    if sec < 60:
        return "Running"
    if sec < 3600:
        return f"Running {sec // 60} min"
    if sec < 86400:
        return f"Running {sec // 3600} h {sec % 3600 // 60} min"
    return f"Running {sec // 86400} d {sec % 86400 // 3600} h"


def svc_unit_info(units, run):
    out = {}
    text = run(["show", "-p", "Id,LoadState,ActiveState,SubState,Result,ExecMainStatus,NRestarts,ActiveEnterTimestampMonotonic",
                *units]) or ""
    for block in text.split("\n\n"):
        kv = dict(ln.split("=", 1) for ln in block.splitlines() if "=" in ln)
        if kv.get("Id"):
            out[kv["Id"]] = kv
    return out


def svc_classify(kv, now_mono):
    if not kv:
        return "warn", "Could not read the service state", True
    if kv.get("LoadState") == "not-found":
        return "off", "Not installed", False
    active, sub = kv.get("ActiveState", ""), kv.get("SubState", "")
    try:
        restarts = int(kv.get("NRestarts") or 0)
    except ValueError:
        restarts = 0
    if active == "active":
        try:
            began = int(kv.get("ActiveEnterTimestampMonotonic") or 0) / 1e6
        except ValueError:
            began = 0.0
        up = now_mono - began if began > 0 else None
        if restarts >= 3 and up is not None and up < 600.0:
            return "warn", f"Restarting often: {restarts} restarts", True
        return "on", svc_uptime_text(up) if up is not None else "Running", True
    if active == "activating":
        if sub == "auto-restart":
            return "warn", "Restarting after a stop" + (f" ({restarts} restarts)" if restarts else ""), True
        return "warn", "Starting...", True
    if active == "reloading":
        return "warn", "Reloading...", True
    if active == "deactivating":
        return "warn", "Stopping...", True
    if active == "failed":
        code = kv.get("ExecMainStatus", "")
        nice = {"exit-code": "exited with an error", "signal": "killed by a signal", "core-dump": "crashed",
                "timeout": "timed out", "start-limit-hit": "restarted too often", "watchdog": "watchdog timeout",
                "oom-kill": "out of memory"}
        why = f"exit code {code}" if code not in ("", "0") else nice.get(kv.get("Result") or "", "")
        return "fail", "Failed" + (f": {why}" if why else ""), True
    if active == "inactive":
        return "fail", "Stopped", True
    return "warn", f"State: {active or 'unknown'}", True


SVC_TONES = {"on": "ok", "warn": "warn", "fail": "bad", "off": "off"}


def shown_units():
    return HOTSPOT_UNITS + tuple(our_units(BRIDGE_UNITS)) + (SERVICE_NAME,)


def units_state():
    out = {}
    names = shown_units()
    info = svc_unit_info(names, lambda args: _run(["systemctl", *args]))
    now = time.clock_gettime(time.CLOCK_MONOTONIC)
    for name in names:
        kv = info.get(name, {})
        if kv.get("ActiveState") == "failed" and name != SERVICE_NAME:
            kv = dict(kv, ActiveState="inactive")
        state, text, found = svc_classify(kv, now)
        active = kv.get("ActiveState", "")
        out[name] = {"found": found, "active": active, "text": text, "tone": "off" if active == "inactive" else SVC_TONES[state],
                     "enabled": os.path.islink(os.path.join(UNIT_DIR, "multi-user.target.wants", name))}
    return out


ROOM_HEARD_RE = re.compile(r"Received (?:(?:YSF Header|M17 audio|D-Star audio): Src:|NXDN (?:header|late entry) from) ([A-Za-z0-9]\S{2,9})\s")
ROOM_NAMED = r"(?:M17-\w{3}|(?:XRF|DCS|REF)\d{3}|%s) [A-Z]" % STAR_CALL
ROOM_CALL_RE = re.compile(r"(?:(?:Connect|\(re-\)connection) to (\d+) - \"([^\"]*?) *\"|(?:Switched|Linking) to reflector (%s|\d+))" % ROOM_NAMED)
ROOM_LOST_RE = re.compile(r"(?:Trying to find non existent YSF reflector with an id of|Unable to find reflector) (%s|\d+)" % ROOM_NAMED)
STAR_SAYS = tuple((re.compile(words.replace("ROOM", r"((?:XRF|DCS|REF)\d{3} [A-Z]|%s +[A-Z])" % STAR_CALL).replace("LINK", "(?:DExtra|D-Plus|DCS) link to")), shown) for words, shown in (
    ("Link command from .+ to ROOM issued via ", "Linking to reflector %s"), ("ROOM is unknown, ignoring link request", "Unable to find reflector %s"),
    ("LINK ROOM established", "Linked to %s"), ("LINK ROOM has failed, relinking", "Link lost to %s"), ("LINK ROOM was refused", "Linking rejected by %s"),
    ("LINK ROOM has failed$", "Link closed by %s"), ("Unlink command issued via |DExtra enabled: ", "Unlinking from "), ("Unable to load/parse ", "Unable to load/parse ")))
ROOM_NEAR = 5
ROOM_WAIT = 60
STAMP_RE = re.compile(r"^([DMIWEF]): \d{4}-\d\d-\d\d \d\d:\d\d:\d\d\.\d{3} ")
CALL_START_RE = re.compile(r"DMR Slot \d, received (RF|network) (?:voice header|late entry) from (\S+) to (TG )?(\w+)")
CALL_END_RE = re.compile(r"DMR Slot \d, (?:received )?(RF|network) (?:end of voice transmission|voice transmission lost|"
                         r"watchdog has expired)(.*)")
SECONDS_RE = re.compile(r"([\d.]+) seconds")
BER_RE = re.compile(r"BER: ([\d.]+)%")
LOSS_RE = re.compile(r"([\d.]+)% packet loss")
FIRMWARE_RE = re.compile(r"protocol version: *\d+, description: *(.+)")
NAME_SAYS = "The server's name was not found. Check the internet connection and the server name."
NET_SAYS = (
    ("Logged into the master successfully", "ok", "Signed in"),
    ("Login to the master has failed", "bad", "The sign-in was refused. Check the hotspot password and your DMR ID."),
    ("Could not lookup the address of the master", "bad", NAME_SAYS),
    ("Connection to the master has timed out", "bad", "The server does not answer. Trying again."),
    ("Master is closing down", "bad", "The server closed the connection. Trying again."),
    ("Socket has failed", "bad", "The connection broke. Trying again."),
)
NAME_AGAIN = " It is tried again every 10 seconds."
NAME_OLD = " The other networks cannot stay signed in until it is found. Update on the Install card, on the Edit tab, fixes that."
NAME_NEW = " The other networks go on without it."
UPDATE_SAYS = "There is a fix for %s. Press Update on the Install card, on the Edit tab, to build it. The hotspot keeps running until it is ready."
ROOMS_UNREAD = "No room can be linked: %s could not read its room list. Copy the %s log on the System tab."
ROOM_SILENT = "The room does not answer. It is called again %s."
ROOM_UNKNOWN = "%s is not in the room list of this Pi."
ROOM_REFUSED = "The reflector turned this Pi away. It may not have that module."
REP_REFUSED = "The repeater turned this Pi away. Over D-Plus it only takes call signs that are registered for D-Star."
REP_UNKNOWN = "%s was not found. Type or check its address under Repeaters, on the DMR2DSTAR card of the Edit tab."
REF_REFUSED = "The reflector turned this Pi away. REF reflectors only take call signs that are registered for D-Star."
ROOM_CLOSED = "The reflector closed the link. Press Start to call it again."
ROOM_NO_NAME = "The room's server name was not found. Check the internet connection, then press Start."
DROPS_SAYS = "The connection keeps dropping. Another hotspot or node may be using the same DMR ID and hotspot number. Try another hotspot number in the Hotspot settings, on the Edit tab."
HOST_SAYS = (
    ("Unable to read the firmware version", "The radio does not answer. On the radio, turn on Settings > Connections > Hotspot allowed."),
    ("No reply from the modem", "The radio stopped answering. Trying again."),
    ("Cannot open device", "The radio's USB port could not be opened."),
    ("Received a NAK to the SET_FREQ command", "The radio refused the frequency."),
    ("Received a NAK to the SET_CONFIG command", "The radio refused the hotspot settings."),
)


def _day(ts):
    return time.strftime("%Y-%m-%d", time.localtime(ts))


def journal_rows(units, args):
    names = [part for unit in units for part in ("-u", unit)]
    text = _run(["journalctl", "-q", *names, "-o", "json", "--output-fields=MESSAGE,_SYSTEMD_UNIT", *args], timeout=20)
    if text is None:
        return None
    rows = []
    for line in text.splitlines():
        try:
            row = json.loads(line)
            ts = int(row["__REALTIME_TIMESTAMP"]) / 1e6
        except (ValueError, KeyError, TypeError):
            continue
        said = row.get("MESSAGE")
        if isinstance(said, list):
            said = bytes(n for n in said if isinstance(n, int) and 0 <= n < 256).decode("utf-8", "replace")
        rows.append((row.get("_SYSTEMD_UNIT"), ts, said if isinstance(said, str) else "", row.get("__CURSOR") or ""))
    return rows


def star_says(said):
    found, shown = next(((found, shown) for found, shown in ((words.match(said), shown) for words, shown in STAR_SAYS) if found), (None, ""))
    rooms = [room.split() for room in found.groups()] if found else []
    known = [row["call"] for row in repeaters()]
    return "" if any(re.fullmatch(STAR_CALL, room) and room not in known for room, _module in rooms) else shown % tuple(map(" ".join, rooms))


class Watch:
    def __init__(self):
        self.lock = threading.Lock()
        self.cursor = ""
        self.empty_at = 0
        self.polled = 0.0
        self.firmware = ""
        self.ready = True
        self.now = None
        self.last = None
        self.error = None
        self.nets = {}
        self.rooms = {}
        self.called = {}
        self.heard = ("", "", 0)
        self.drops = {}
        self.net_since = 0
        self.calls = deque(maxlen=CALLS_KEPT)
        self.day = ""
        self.today = self._blank()

    @staticmethod
    def _blank():
        return {"calls": 0, "sent": 0.0, "longest": 0.0, "ber": None}

    def roll(self, ts):
        day = _day(ts)
        if day > self.day:
            self.day = day
            self.today = self._blank()

    def feed(self, unit, ts, text):
        self.roll(ts)
        found = STAMP_RE.match(text)
        level = found.group(1) if found else ""
        said = text[found.end():] if found else text
        if unit == NET_UNIT:
            self.feed_net(ts, said)
        elif unit in BRIDGE_UNITS:
            self.feed_bridge(next(bridge for bridge in BRIDGES if unit in bridge.units), ts, said)
        elif unit == HOST_UNIT:
            self.feed_host(ts, level, said)

    def feed_net(self, ts, said):
        if said.startswith("DMRGateway-") and said.endswith("is starting"):
            self.nets = {}
            self.net_since = ts
            return
        name, _, rest = said.partition(", ")
        for words, state, shown in NET_SAYS:
            if rest.startswith(words):
                was = self.nets.get(name)
                if was and was["state"] == "ok" and state == "bad":
                    self.drops[name] = self.drops.get(name, [])[1 - DROPS_TOLD:] + [ts]
                if not was or (state, shown) != (was["state"], was["text"]):
                    self.nets[name] = {"state": state, "text": shown, "since": ts}
                return

    def feed_bridge(self, bridge, ts, said):
        found = ROOM_HEARD_RE.match(said)
        if found:
            self.heard = (bridge.name, found.group(1), ts)
            return
        if bridge is DSTAR:
            said = star_says(said)
            if not said:
                return
        gate = PROGRAMS[bridge.keys[0]]["name"]
        room = self.rooms.get(bridge.name)
        calling, lost = ROOM_CALL_RE.match(said), ROOM_LOST_RE.match(said)
        if calling:
            num = str(int(room_num(bridge, calling.group(1) or calling.group(3))))
            told = calling.group(2) or num
            self.called[bridge.name] = (told, (room_find(bridge, num) or ("", told if calling.group(2) else pick_text(num, bridge.name)))[1])
            room = {"state": "warn", "text": "Calling %s" % self.called[bridge.name][1], "since": ts, "calling": True}
        elif said.startswith("Linked to "):
            name = said[10:70].strip()
            num = name[10:] if name.startswith("reflector ") else ""
            told, shown = self.called.get(bridge.name, ("", ""))
            if (num or name) == told:
                name = shown
            elif num:
                name = (room_find(bridge, num) or ("", pick_text(num, bridge.name)))[1]
            room = {"state": "ok", "text": "Linked to %s" % name, "since": ts}
        elif said.startswith(("Link has failed", "No answer from reflector", "Link lost to ", "Linking failed ", "Relinking to ")):
            room = {"state": "warn", "text": ROOM_SILENT % bridge.again, "since": ts}
        elif lost:
            num = str(int(room_num(bridge, lost.group(1))))
            own = repeater_link(lost.group(1)) if bridge is DSTAR else ""
            room = None if num == OFF_TG else {"state": "warn", "text": REP_UNKNOWN % lost.group(1) if own else (ROOM_UNKNOWN if bridge.words else "%s is not loaded. Pick it on the Gateway tab.") % pick_text(num, bridge.name), "since": ts, "stuck": True}
        elif said.startswith(("Linking rejected by ", "Link failed with ", "Unable to resolve ")):
            own = repeater_link(said[20:]) if bridge is DSTAR and said.startswith("Linking") else ""
            why = REP_REFUSED if own == "REF" else ROOM_REFUSED.replace("reflector", "repeater") if own else REF_REFUSED if " REF" in said else ROOM_REFUSED
            room = {"state": "warn", "text": why if said.startswith("Link") else ROOM_NO_NAME, "since": ts, "stuck": True}
        elif said.startswith("Link closed by "):
            if room and not room.get("stuck") and room_num(bridge, said[15:]) == self.called.get(bridge.name, ("",))[0]:
                closed = ROOM_CLOSED.replace("reflector", "repeater") if bridge is DSTAR and repeater_link(said[15:]) else ROOM_CLOSED
                room = {"state": "warn", "text": closed, "since": ts, "stuck": True}
        elif said.startswith(("Unable to load/parse ", "Loaded 0 M17 reflectors")):
            room = {"state": "warn", "text": ROOMS_UNREAD % (gate, bridge.mode), "since": ts, "stuck": True, "unread": True}
        elif said.startswith(("Disconnect", "Unlinking from ", gate + "-")) and not (said.endswith("is starting") and room and room.get("unread")):
            room = None
        self.rooms[bridge.name] = room

    def feed_host(self, ts, level, said):
        if level in ("E", "F"):
            self.error = {"text": next((text for words, text in HOST_SAYS if said.startswith(words)), said[:300]), "at": ts}
        if said.startswith("No reply from the modem") or (said.startswith("MMDVM-Host-") and said.endswith("is starting")):
            self.ready = False
            self.now = None
            return
        found = FIRMWARE_RE.search(said)
        if found:
            self.firmware = found.group(1).strip()[:80]
            self.ready = True
            self.error = None
            self.now = None
            return
        found = CALL_START_RE.search(said)
        if found:
            self.now = {"way": "in" if found.group(1) == "RF" else "out", "from": found.group(2)[:20],
                        "to": ("TG " if found.group(3) else "") + found.group(4), "at": ts}
            if self.now["way"] == "out" and 0 <= ts - self.heard[2] < ROOM_NEAR:
                self.now["heard"] = self.heard[:2]
            return
        found = CALL_END_RE.search(said)
        if not found:
            return
        way = "in" if found.group(1) == "RF" else "out"
        rest = found.group(2)
        number = SECONDS_RE.search(rest)
        secs = float(number.group(1)) if number else 0.0
        if _day(ts) == self.day:
            self.today["calls"] += 1
            if way == "out":
                self.today["sent"] += secs
                self.today["longest"] = max(self.today["longest"], secs)
            elif BER_RE.search(rest):
                self.today["ber"] = float(BER_RE.search(rest).group(1))
        was = self.now if self.now and self.now["way"] == way else None
        loss = LOSS_RE.search(rest)
        self.last = {"way": way, "from": was["from"] if was else "", "to": was["to"] if was else "", "secs": secs,
                     "at": was["at"] if was else ts - secs, "loss": float(loss.group(1)) if loss else None, "cut": way == "in" and "voice transmission lost" in said}
        if was and "heard" in was:
            self.last["heard"] = was["heard"]
        self.calls.append(self.last)
        if self.now and self.now["way"] == way:
            self.now = None

    def read(self, args):
        rows = journal_rows(HOTSPOT_UNITS + BRIDGE_UNITS, args)
        for unit, ts, said, cursor in rows or ():
            self.cursor = cursor or self.cursor
            if said:
                self.feed(unit, ts, said)
        return rows is not None

    def catch_up(self, now):
        if self.cursor:
            self.read(["--after-cursor=" + self.cursor])
            return
        if self.empty_at:
            self.empty_at = min(self.empty_at, int(now))
            self.read(["--since=@%d" % self.empty_at])
            return
        for words, count in (("protocol version:", 1), ("DMRGateway-.* is starting|Logged into the master", 40),
                             *[("%s-.* is starting|^[MWI]: [-0-9]+ [:.0-9]+ (%s)" % (PROGRAMS[bridge.keys[0]]["name"], bridge.tells), 4) for bridge in BRIDGES if our_units(bridge.units)]):
            self.read(["-b", "-n", str(count), "-g", words])
        self.cursor = ""
        if self.read(["-n", "4000"]):
            self.empty_at = int(now)

    def hurry(self):
        with self.lock:
            self.polled = 0.0

    def restarted(self, began):
        with self.lock:
            self.catch_up(time.time())
            if self.net_since <= began:
                self.nets, self.net_since = {}, time.time()

    def refresh(self, limit):
        with self.lock:
            now = time.time()
            if now - self.polled >= 2:
                self.polled = now
                self.catch_up(now)
            self.roll(now)
            if self.now and now - self.now["at"] > limit + 15:
                self.now = None
            return {"firmware": self.firmware, "ready": self.ready, "now": dict(self.now) if self.now else None,
                    "last": dict(self.last) if self.last else None, "error": dict(self.error) if self.error else None,
                    "nets": {name: dict(net) for name, net in self.nets.items()}, "drops": {name: list(at) for name, at in self.drops.items()}, "net_since": self.net_since,
                    "rooms": {name: dict(room) for name, room in self.rooms.items() if room},
                    "calls": [dict(call) for call in self.calls], "today": dict(self.today)}


WATCH = Watch()


def _spell(items):
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


BRIDGE_BUILD = "Its two programs are not built yet. Press Update on the Install card, on the Edit tab."


PLUG_SAYS = "Plug the DM-1701 into the Pi with its USB cable and switch it on."
OFF_SAYS = "Transmit is off. Press Transmit on on the Gateway tab to go back on the air."


def next_step(settings, job, complete, radio, units, blocked):
    if blocked and not complete:
        return blocked
    if job["running"]:
        return "The install is running. You can close this page." if job["action"] != "reset" else "Resetting."
    if not complete:
        return "Press Install on the Edit tab to build the hotspot programs."
    missing = settings_missing(settings)
    if missing:
        return "Add %s on the Edit tab to go on the air." % _spell(missing)
    if not radio:
        return PLUG_SAYS
    if units.get(HOST_UNIT, {}).get("active") == "inactive":
        return OFF_SAYS
    return ""


def host_state(complete, radio, units, seen):
    unit = units.get(HOST_UNIT, {})
    note = (seen["error"] or {}).get("text", "")
    if not complete:
        return {"tone": "off", "text": "Not installed"}
    if unit.get("active") == "active" and radio:
        if seen["ready"]:
            return {"tone": "ok", "text": "Hotspot running"}
        return {"tone": "warn", "text": "Waiting for the radio", "note": note}
    if unit.get("active") in ("inactive", "", None):
        return {"tone": "off", "text": "Stopped"}
    if not radio:
        return {"tone": "bad", "text": "Radio not found"}
    return {"tone": "bad", "text": "Not running, trying again", "note": note}


def spot(use, net, tg):
    names = [net] + next((names for _net, names in use.links if net in names), [])
    name = next((f["label"] for name in names for f in use.settings["favs"] if (f["net"], f["num"]) == (name, tg)), "")
    if not name and bridge_named(net):
        name = (room_find(bridge_named(net), tg) or ("", ""))[1]
    return {"net": net, "tg": tg, "name": "" if bridge_named(net) and name == room_text(bridge_named(net), tg) else name}


def place(use, to, at):
    if not to.startswith("TG "):
        return spot(use, use.main, to + "#" if to else "")
    num = to[3:]
    if num == "9":
        tune = next((t for t in reversed(use.settings["tunes"]) if t["at"] <= at), None)
        return spot(use, tune["net"], tune["tg"]) if tune else spot(use, use.main, num)
    if num.isdigit():
        for net, _names in use.links:
            rest = own_tg(net, int(num))
            if rest or (rest == 0 and bridge_of(net)):
                return spot(use, net["name"], str(rest or OFF_TG))
    return spot(use, use.main, num)


def tune_view(use, calls):
    tune = use.tune
    since = [call for call in calls if call["at"] >= tune["at"]]
    out = dict(spot(use, tune["net"], tune["tg"]), pending=bool(tune["tg"]) and KEYED["at"] < tune["at"] and not any(call["to"] == "TG 9" for call in since))
    out.update(off=tune["tg"] == OFF_TG, silent=use.silent)
    dialed = [call for call in since if call["way"] == "in"]
    out["dial"] = place(use, dialed[-1]["to"], dialed[-1]["at"]) if dialed and dialed[-1]["to"] not in ("TG 9", "") else None
    keyed = [call for call in calls if call["way"] == "in" and call["to"]]
    out["keyed"] = {"on": tg_text(keyed[-1]["to"] + "#") if keyed[-1]["to"].isdigit() else keyed[-1]["to"], "at": keyed[-1]["at"]} if keyed else None
    return out


def room_state(bridge, units, seen, now):
    if units.get(bridge.units[0], {}).get("active") in ("inactive", "failed"):
        return {"state": "bad", "text": "%s is not running. Restart it on the System tab." % PROGRAMS[bridge.keys[0]]["name"], "since": 0}
    room = seen["rooms"].get(bridge.name)
    if room and room.get("calling") and time.time() - room["since"] > ROOM_WAIT:
        return dict(room, text=ROOM_SILENT % bridge.again)
    return room or dict(now, text="Ready, no room linked")


def lost_call(calls):
    last = next((call for call in reversed(calls) if call["way"] == "in"), None)
    return {"at": last["at"], "secs": last["secs"]} if last and last.get("cut") and time.time() - last["at"] < LOST_SEC else None


def own_drops(drops, tag):
    rest = [at for name, times in drops.items() if name != tag for at in times]
    return [at for at in drops.get(tag, []) if time.time() - at < DROPS_SEC and not any(abs(at - other) < DROPS_NEAR for other in rest)]


def net_states(use, units, seen, old=False):
    tags = {name: tag for (_net, names), tag in zip(use.links, link_tags(use.links)) for name in names}
    mates = {name: names for _net, names in use.links for name in names}
    active = units.get(NET_UNIT, {}).get("active")
    out = []
    for net in use.settings["nets"]:
        now, bridge = seen["nets"].get(tags.get(net["name"])), bridge_of(net)
        if not net["on"]:
            now = {"state": "off", "text": "Off", "since": 0}
        elif not net["password"]:
            now = {"state": "wait", "text": "Needs its password", "since": 0}
        elif bridge and not bridge_ready(bridge):
            now = {"state": "wait", "text": BRIDGE_BUILD if hotspot_complete() else "Not installed yet", "since": 0}
        elif active in (None, "", "inactive") or (active != "active" and (not now or now["state"] != "bad")):
            now = {"state": "off", "text": "Stopped", "since": 0}
        elif not bridge and len(own_drops(seen["drops"], tags.get(net["name"]))) >= DROPS_TOLD:
            now = {"state": "bad", "text": DROPS_SAYS, "since": 0}
        elif now and now["text"] == NAME_SAYS:
            now = dict(now, text=NAME_SAYS + NAME_AGAIN + ("" if len(use.links) < 2 else NAME_OLD if old else NAME_NEW))
        elif bridge and now and now["state"] == "ok":
            now = room_state(bridge, units, seen, now)
        out.append(dict(now or {"state": "wait", "text": "Signing in", "since": seen["net_since"]}, name=net["name"], used=net["name"] in tags,
                        quiet=net["name"] in tags and (use.silent or use.open not in ["", *mates[net["name"]]]),
                        shares=mates[net["name"]][0] if net["name"] in tags and mates[net["name"]][0] != net["name"] else ""))
    return out


def lists_mark(settings):
    nets = [{key: value for key, value in net.items() if key not in ("level", "help")} for net in settings["nets"]]
    return line_mark(json.dumps([nets, settings["favs"], hosts_mark(), [[file_stamp(bridge.path), bridge_ready(bridge)] for bridge in BRIDGES], file_stamp(NXIDS_PATH)], sort_keys=True))


def status_view():
    settings = settings_now()
    use = look(settings)
    units = units_state()
    radio = find_radio()
    job = job_now()
    complete = hotspot_complete()
    seen = WATCH.refresh(settings["radio"]["limit"])
    running = units.get(HOST_UNIT, {}).get("active") == "active"
    if not running:
        seen["now"] = None
    old = old_programs(job) if complete else []
    update = "" if job["running"] else UPDATE_SAYS % _spell(old) if old else " ".join("%s: %s" % (name, BRIDGE_BUILD) for name in bridges_missing(settings)[:1])
    upnext = next_step(settings, job, complete, radio, units, other_hotspot()) or update
    tune = tune_view(use, seen["calls"] + ([seen["now"]] if seen["now"] else []))
    for call in (seen["now"], seen["last"], *seen["calls"]):
        if call:
            call["place"] = place(use, call["to"], call["at"])
            if settings["radio"]["call"] and call["from"] == settings["radio"]["id"]:
                call["from"] = settings["radio"]["call"]
            name, heard = call.pop("heard", ("", ""))
            if heard and call["place"]["net"] == name and (bridge_named(name).words or (call["from"].isdigit() and int(call["from"]) <= bridge_named(name).last)):
                call["from"] = heard
            ids_name(call)
    return {
        "ok": True, "version": VERSION, "time": time.time(), "up": int(_bt_uptime()), "lists": lists_mark(settings),
        "call": settings["radio"]["call"], "id": hotspot_id(settings),
        "next": upnext, "onpath": upnext in (PLUG_SAYS, OFF_SAYS),
        "radio": radio, "host": dict(host_state(complete, radio, units, seen), on=running), "firmware": seen["firmware"] if running else "", "report": report_rows(radio_report()),
        "nets": net_states(use, units, seen, bool(old)), "tune": tune, "main": use.main, "open": use.open,
        "lost": lost_call(seen["calls"]) if running else None, "now": seen["now"], "last": seen["last"], "calls": seen["calls"][::-1], "today": seen["today"],
        "power": POWERS[settings["radio"]["power"]],
        "install": {"running": job["running"], "action": job["action"], "ok": job["ok"], "message": job["message"],
                    "started": job["started"], "ended": job["ended"], "complete": complete, "reset": job_leftovers(job),
                    "update": bool(update), "progress": job_progress(job), "output": step_stamp("reset"),
                    "slow": settings["slow"], "line": job["line"], "steps": job_steps(job, radio, units)},
    }


def settings_view():
    settings = settings_now()
    return {"ok": True, "radio": dict(settings["radio"]), "node": bool(node_conf()),
            "nets": [dict(shown, password=net["password"], prefix=net["prefix"], on=net["on"], node=bool(net["node"]), level=net["level"], help=net["help"], rooms=rooms_about(settings, bridge_of(net)),
                          ready=not bridge_of(net) or bridge_ready(bridge_of(net))) for shown, net in zip(nets_public(settings["nets"]), settings["nets"])],
            "favs": settings["favs"], "known": [[name, list(servers)] for name, servers in NET_HINTS], "most": MOST_USE, "prefix": free_prefix(settings["nets"]),
            "powers": list(POWERS), "cwid": list(CW_MINUTES), "limits": list(LIMITS), "hosts": hosts_now(), "tgif": TGIF_PREFIX, "prefixes": sorted(PREFIXES), "kept": list(kept_prefixes(settings["nets"]).items()), "lent": list(lent_prefixes(settings["nets"]).items()),
            "installed": hotspot_complete(), "lists": lists_mark(settings)}


def change_settings(edit):
    with SETTINGS_LOCK:
        old = settings_now()
        new = json.loads(json.dumps(old))
        with settings_held(new):
            edit(new)
        typed, new["edits"] = new["edits"], edits_now(new)
        for row in beyond(typed, new["edits"]):
            log_event("%s: your change to %s in [%s] ended, because this page changed that line" % (row["file"], row["key"], row["part"]))
        make_config_dir()
        write_settings(new)
        _SETTINGS["now"] = new
    return old


def hotspot_apply(old, said="Saved.", whole=False):
    new = settings_now()
    if not hotspot_complete():
        return 200, said
    missing = settings_missing(new)
    whole = whole or bool(settings_missing(old))
    if (whole or missing) and job_now()["running"]:
        return 200, said + " The running install uses the new settings."
    if missing:
        done = _systemctl("disable", "--now", HOST_UNIT, NET_UNIT, *our_units(BRIDGE_UNITS))
        drop_hotspot_files()
        if done.returncode != 0:
            return 500, "Saved, but the hotspot could not be stopped: " + _why(done)
        return 200, "%s The hotspot is off until you add %s." % (said, _spell(missing))
    port = _last_port()
    if not whole and all(ini_text(name, old, port) == ini_text(name, new, port) for name in (NET_INI, HOST_INI, *[ini for bridge in BRIDGES if bridge_used(new, bridge) for ini in bridge.inis])):
        return 200, said
    bad = hotspot_start(new) if whole else networks_restart()
    if bad:
        log_event("The hotspot could not be restarted: %s" % bad, "err")
        return 500, "Saved, but the hotspot could not be restarted: %s" % bad
    return 200, said + (" The hotspot is restarting." if whole else "")


def save_settings(body):
    radio = body.get("radio")
    if not isinstance(radio, dict):
        raise SettingsError("Nothing to save.")

    def edit(new):
        new["radio"] = check_radio(radio, new["radio"])
    old = change_settings(edit)
    log_event("Settings saved")
    return hotspot_apply(old, whole=True)


def level_text(level):
    return "+%d dB" % level if level else "as it comes"


def bridge_level(bridge, level):
    level = _choice(level, LEVELS, "the voice level")
    change_settings(lambda new: new["levels"].update({bridge.name: level}))
    log_event("%s: voice level %s" % (bridge.name, level_text(level)))
    return bridge_voice(bridge, "Your voice goes to the %s rooms %s." % (bridge.mode, "%d dB louder" % level if level else "as it comes"))


def net_level(name, level):
    level = _choice(level, LEVELS, "the voice level")

    def edit(new):
        net = find_net(new["nets"], name)
        if net is None:
            raise SettingsError("%s is not in the list any more." % (name or "That network"))
        for mate in on_server(new["nets"], server_of(net)):
            mate["level"] = level
    old = change_settings(edit)
    log_event("%s: voice level %s" % (name, level_text(level)))
    said = "Your voice goes to %s %s." % (name, "%d dB louder" % level if level else "as it comes")
    if level and hotspot_complete() and PROGRAMS["net"]["name"] in old_programs(job_now()):
        said = "Saved. It works once DMRGateway is built again: press Update on the Install card, on the Edit tab."
    return hotspot_apply(old, said)


def voice_help(name, raw):
    bridge, kept = bridge_named(name), {}

    def edit(new):
        net = find_net(new["nets"], name)
        if net is None:
            raise SettingsError("%s is not in the list any more." % (name or "That network"))
        if bridge:
            kept.update(check_help(raw, new["helps"][name]))
            new["helps"][name] = dict(kept)
            return
        kept.update(check_help(raw, net["help"]))
        for mate in on_server(new["nets"], server_of(net)):
            mate["help"] = dict(kept)
    old = change_settings(edit)
    log_event("%s: %s" % (name, help_text(kept)))
    said = " ".join("%s is %s." % (HELPS[key][0], "on" if kept[key] else "off") for key in HELPS if key in raw)
    if bridge:
        return bridge_voice(bridge, said)
    if hotspot_complete() and PROGRAMS["net"]["name"] in old_programs(job_now()):
        said = "Saved. It works once DMRGateway is built again: press Update on the Install card, on the Edit tab."
    return hotspot_apply(old, said)


def help_text(helps):
    return ", ".join("%s %s" % (HELPS[key][0].lower(), "on" if helps[key] else "off") for key in HELPS)


def star_tone(tone):
    tone = check_tone(tone)
    change_settings(lambda new: new.update(tone=tone))
    text = ", ".join("%s %+d dB" % (key.replace("_", " "), value) for key, value in tone.items() if value) or "as it comes"
    log_event("%s: tone %s" % (DSTAR.name, text))
    return bridge_voice(DSTAR, "Bass and treble are saved." if any(tone.values()) else "Bass and treble are back at 0.")


def bridge_voice(bridge, said):
    settings = settings_now()
    if not settings_missing(settings) and hotspot_complete() and bridge_used(settings, bridge):
        with HOTSPOT_LOCK:
            write_bridge_files(settings, bridge)
            done = _systemctl("try-restart", bridge.units[1])
        if done.returncode != 0:
            return 500, "Saved, but %s could not be restarted: %s" % (bridge.name, _why(done))
        if bridge.name in old_programs(job_now()):
            return 200, "Saved. It works once %s is built again: press Update on the Install card, on the Edit tab." % bridge.name
        said += " Wait 15 seconds before you talk."
    return 200, said


def save_repeater(raw):
    raw = raw if isinstance(raw, dict) else {}
    call, module = _text(raw.get("call"), 10).upper(), _text(raw.get("module"), 4).upper()
    said = []

    def edit(new):
        old = next((row for row in new["repeaters"] if row["call"] == call), None)
        if raw.get("drop") is True:
            if old is None:
                raise SettingsError("%s is not in the list any more." % (call or "That repeater"))
            first = ROOM_FIRST + (STAR_OWN + old["at"]) * 26
            mine = {(DSTAR.name, str(num)) for num in range(first, first + 26)}
            if new["tunes"] and (new["tunes"][-1]["net"], new["tunes"][-1]["tg"]) in mine:
                raise SettingsError("TG 9 is on %s now. Pick another room or press Disconnect first." % call)
            new["repeaters"].remove(old)
            new["favs"] = [fav for fav in new["favs"] if (fav["net"], fav["num"]) not in mine]
            new["tunes"] = [tune for tune in new["tunes"] if (tune["net"], tune["tg"]) not in mine]
            said.append("Removed %s and its favorites." % call)
            return
        new["repeaters"] = put_repeater(new["repeaters"], raw)
        if not module and old is None:
            raise SettingsError("Pick the module of %s." % call)
        said.append("%s is saved." % call)
        if module:
            name = "%s %s" % (call, module)
            num = pick_num(find_net(new["nets"], DSTAR.name), name)
            if not any((fav["net"], fav["num"]) == (DSTAR.name, num) for fav in new["favs"]):
                if len(new["favs"]) < FAV_MAX:
                    new["favs"] = by_network(put_fav(new["favs"], new["nets"], {"num": num, "net": DSTAR.name, "label": name}), new["nets"])
                    said[0] = "%s is saved, and %s is in your favorites." % (call, name)
                else:
                    said[0] += " Your favorites are full, so %s is not among them." % name
    change_settings(edit)
    log_event("%s: repeater %s %s" % (DSTAR.name, call, "removed" if raw.get("drop") is True else "saved"))
    settings, now = settings_now(), job_now()
    if settings_missing(settings) or not hotspot_complete() or not bridge_used(settings, DSTAR) or now["running"]:
        return 200, said[0]
    if set(old_programs(now)) & {PROGRAMS[key]["name"] for key in DSTAR.keys}:
        said.append("It works once the D-Star programs are built again: press Update on the Install card, on the Edit tab.")
    if bridge_old(settings, DSTAR):
        with HOTSPOT_LOCK:
            bridge_run(settings, DSTAR)
        said.append("Wait 15 seconds before you use a D-Star room.")
    return 200, " ".join(said)


def bridge_switch(bridge, on):
    if not isinstance(on, bool):
        raise SettingsError("Turn %s on or off." % bridge.name)

    moved = []

    def edit(new):
        bridge_row(new, bridge)["on"] = on
        if on:
            new["nets"] = move_prefixes(new["nets"], lambda *row: moved.append(row))
        rival = prefix_rival(new, bridge)
        if on and rival:
            raise SettingsError("%s stays off: %s" % (bridge.name, rival))
    old = change_settings(edit)
    log_event("%s: turned %s" % (bridge.name, "on" if on else "off"))
    said = "%s is %s." % (bridge.name, "on" if on else "off")
    for name, why, what in moved:
        left_out(name, why, what)
        said += " %s was %s, so dial that first on the handheld now." % (name, what)
    if on and not rooms_now(bridge) and ids_start(bridge.lists)[0] == 200:
        said += " The room list is on its way."
    if on and bridge.name in bridges_missing(settings_now()):
        said += " " + BRIDGE_BUILD
    return hotspot_apply(old, said)


def save_net(body):
    action, was = body.get("action"), _text(body.get("was"), 24)
    if bridge_named(was):
        if action != "save" or not isinstance(body.get("net"), dict):
            raise SettingsError("%s is turned on and off on its own card." % was)
        if bridge_named(was).level and "level" in body["net"]:
            return bridge_level(bridge_named(was), body["net"]["level"])
        if bridge_named(was).level and "help" in body["net"]:
            return voice_help(was, body["net"]["help"])
        if bridge_named(was) is DSTAR and "tone" in body["net"]:
            return star_tone(body["net"]["tone"])
        if bridge_named(was) is DSTAR and "repeater" in body["net"]:
            return save_repeater(body["net"]["repeater"])
        return bridge_switch(bridge_named(was), body["net"].get("on"))
    if action == "save" and isinstance(body.get("net"), dict) and set(body["net"]) == {"level"}:
        return net_level(was, body["net"]["level"])
    if action == "save" and isinstance(body.get("net"), dict) and set(body["net"]) == {"help"}:
        return voice_help(was, body["net"]["help"])
    said = {"save": "Saved.", "remove": "Removed %s and its favorites." % was, "forget": "Forgot the password for %s." % was}
    if action not in said:
        raise SettingsError("Pick Save, Forget password or Remove.")

    def edit(new):
        old = find_net(new["nets"], was)
        if action == "save":
            before = new["nets"]
            new["nets"] = put_net(before, body.get("net"), was)
            net = new["nets"][before.index(old)] if old else fresh_net(before, new["nets"])
            if old is None and not net["password"]:
                raise SettingsError("Type the hotspot password for %s." % net["name"])
            if old and old["node"]:
                if (net["address"], net["password"]) == (old["address"], old["password"]):
                    net["node"] = old["node"]
                else:
                    node_leave(new, old)
            for row in (new["favs"] + new["tunes"]) if old else ():
                if row["net"] == old["name"]:
                    row["net"] = net["name"]
            if old and new["open"] == old["name"]:
                new["open"] = net["name"]
            return
        if old is None:
            raise SettingsError("%s is not in the list any more." % (was or "That network"))
        node_leave(new, old)
        if action == "forget":
            old.update(password="", node="")
            return
        new["nets"].remove(old)
        new["favs"] = [fav for fav in new["favs"] if fav["net"] != old["name"]]
    old = change_settings(edit)
    log_event("DMR networks: %s" % ("Saved %s." % _text(body["net"].get("name"), 24) if action == "save" else said[action]))
    return hotspot_apply(old, said[action])


def fresh_net(before, nets):
    names = [net["name"] for net in before]
    return next(net for net in nets if net["name"] not in names)


def by_network(favs, nets):
    order = [net["name"] for net in nets]
    return sorted(favs, key=lambda fav: order.index(fav["net"]))


def save_favs(body):
    rows = body.get("favs")
    if not isinstance(rows, list):
        raise SettingsError("Nothing to save.")
    named = {bridge.name: bridge for bridge in BRIDGES if bridge.words}
    rows = [dict(row, num=room_num(named[row["net"]], row.get("num"))) if isinstance(row, dict) and str(row.get("net")) in named else row for row in rows]
    notes = []

    def edit(new):
        favs = []
        for row in rows:
            fresh = row not in new["favs"]
            favs = put_fav(favs, new["nets"], row, typed=fresh)
            if fresh:
                num = favs[-1]["num"]
                net = find_net(new["nets"], favs[-1]["net"])
                note = tg_note(net, pick_num(net, row["num"]), num)
                notes.extend(["Saved as %s. %s" % (pick_text(num, favs[-1]["net"]), note)] if note else [])
        new["favs"] = by_network(favs, new["nets"])
    change_settings(edit)
    return 200, " ".join(notes[:3]) or "Saved."


def node_leave(new, net):
    name = net["node"] or net["name"]
    if name.lower() not in [skip.lower() for skip in new["node_skip"]]:
        new["node_skip"] = (new["node_skip"] + [name])[-50:]


def node_conf():
    try:
        with open(NODE_CONF, encoding="utf-8", errors="replace") as fh:
            return fh.read(1048576)
    except OSError:
        return ""


def node_nets(text):
    found = parse_fav_conf(text, fav_limit=5000, net_limit=50)
    used = {fav["net"] for fav in found["favs"] if fav["mode"] == "DMR"}
    used = {server_of(net) for net in found["nets"] if net["name"] in used}
    out = []
    for net in found["nets"]:
        host = net["address"].rsplit(":", 1)[0].lower()
        if host in ("example.com", "host") or host.endswith(".example.com"):
            continue
        out.append(dict(net, on=server_of(net) in used))
    return out


def on_server(nets, server):
    return [net for net in nets if server_of(net) == server]


def node_card(nets, name):
    return next((net for net in nets if net["node"].lower() == name.lower()), None)


def merge_node(new, text):
    skip = {name.lower() for name in new["node_skip"]}
    added, changed, left = [], [], []
    sources = node_nets(text)
    at = {source["name"].lower(): source["address"].lower() for source in sources}
    for source in sources:
        name = source["name"]
        if name.lower() in skip:
            continue
        mine = node_card(new["nets"], name) or next((net for net in on_server(new["nets"], server_of(source)) if net["node"] and net["node"].lower() not in at), None)
        if mine is None:
            mates = {mate["name"].lower() for mate in on_server(sources, server_of(source))}
            named = find_net(new["nets"], name)
            mine = named or next((net for net in new["nets"] if net["node"].lower() in mates or server_of(net) == server_of(source)), None)
            if (mine and (mine["node"] or mine["password"])) or (mates & skip and not named):
                continue
        try:
            if mine is None:
                new["nets"] = put_net(new["nets"], dict(source, prefix=free_prefix(new["nets"], source), node=name))
                added.append(name)
            elif (mine["node"], mine["address"], mine["password"]) != (name, source["address"].lower(), source["password"]):
                for net in new["nets"]:
                    if net is not mine and server_of(net) == server_of(mine):
                        net["address"] = at.get(net["node"].lower(), net["address"])
                new["nets"] = put_net(new["nets"], dict(mine, address=source["address"], password=source["password"], node=name), mine["name"])
                changed.append(mine["name"])
        except SettingsError as exc:
            left.append("%s: %s" % (name, exc))
    return added, changed, left


NODE_SEEN = {"stamp": None, "left": []}


def node_stamp():
    try:
        st = os.stat(NODE_CONF)
    except OSError:
        return None
    return st.st_mtime_ns, st.st_size, st.st_ino


def node_sync(force=False):
    stamp = node_stamp()
    if stamp is None or (stamp == NODE_SEEN["stamp"] and not force):
        return False
    text = node_conf()
    if not text:
        return False
    NODE_SEEN["stamp"] = stamp
    added, changed, left = merge_node(json.loads(json.dumps(settings_now())), text)
    if left and left != NODE_SEEN["left"]:
        log_event("Node Controller's networks: left out %s" % " ".join(left), "warn")
    NODE_SEEN["left"] = left
    if not added and not changed:
        return False
    old = change_settings(lambda new: merge_node(new, text))
    log_event("Node Controller's networks: %s" % "; ".join(
        "%s %s" % (what, ", ".join(names)) for what, names in (("added", added), ("updated", changed)) if names))
    code, said = hotspot_apply(old)
    if code != 200:
        log_event(said, "err")
    return True


def join_nets(new, servers):
    joined = OrderedDict()
    for server in servers:
        group = [net for net in on_server(new["nets"], server) if not bridge_of(net)]
        if len(group) < 2:
            continue
        first, extra = group[0], [net["name"] for net in group[1:]]
        giver = next((net for net in group if net["password"]), first)
        first.update({key: giver[key] for key in ("password", "address", "node")}, on=first["on"] or any(net["on"] and net["password"] for net in group))
        rows, favs = by_network(new["favs"], new["nets"]), OrderedDict()
        for row in rows + new["tunes"]:
            if row["net"] in extra:
                row["net"] = first["name"]
        for row in rows:
            favs.setdefault((row["net"], row["num"]), row)
        new["favs"] = list(favs.values())
        new["open"] = first["name"] if new["open"] in extra else new["open"]
        new["nets"] = [net for net in new["nets"] if net["name"] not in extra]
        joined[first["name"]] = extra
    return joined


def import_net(nets, source, first):
    cards = [find(nets, one["name"]) for one in (source, first) for find in (node_card, find_net)] + on_server(nets, server_of(first))
    mine = next((net for net in cards if net), None)
    if mine is None:
        before, nets = nets, put_net(nets, dict(first, prefix=free_prefix(nets, first)))
        return nets, fresh_net(before, nets)["name"], True
    if first["password"] and not mine["password"]:
        nets = put_net(nets, dict(mine, password=first["password"], address=first["address"]), mine["name"])
    return nets, mine["name"], False


def import_conf(new, found, joined):
    count = {"new": 0, "same": 0, "twice": 0, "full": 0, "bad": len(found["bad"]), "nets": 0}
    sources = OrderedDict((net["name"], net) for net in found["nets"])
    firsts = {net["name"]: group[0] for group in by_server(found["nets"]) for net in group}
    bm = next((net["name"] for net in found["nets"] if is_bm(net)), BM_NAME)
    rows = [(fav.get("net") or bm, fav) for fav in found["favs"] if fav["mode"] in ("DMR", "STFU")]
    count["other"] = len(found["favs"]) - len(rows)
    order = [bm] + list(sources) if bm not in sources else list(sources)
    names, had = {}, [(fav["net"], fav["num"]) for fav in new["favs"]]
    for name, fav in sorted(rows, key=lambda row: order.index(row[0])):
        try:
            if name not in names:
                source = sources.get(name) or bm_net()
                first = firsts.get(name, source)
                new["nets"], names[name], added = import_net(new["nets"], source, first)
                count["nets"] += added
                if first is not source and name != names[name] and name not in joined.setdefault(names[name], []):
                    joined[names[name]].append(name)
            key = (names[name], fav["num"])
            if key in had or any((f["net"], f["num"]) == key for f in new["favs"]):
                count["same" if key in had else "twice"] += 1
            elif len(new["favs"]) >= FAV_MAX:
                count["full"] += 1
            else:
                new["favs"] = put_fav(new["favs"], new["nets"], dict(fav, net=names[name]))
                count["new"] += 1
        except SettingsError as exc:
            log_event("Favorites file: %s %s was left out: %s" % (name, fav["num"], exc), "warn")
            count["bad"] += 1
    new["favs"] = by_network(new["favs"], new["nets"])
    return count


def _count(number, one, many):
    return "%d %s" % (number, one if number == 1 else many)


def load_conf(body):
    node = body.get("node") is True
    text = node_conf() if node else body.get("text")
    if not isinstance(text, str) or not text.strip():
        raise SettingsError("Node Controller's settings are not on this Pi." if node else "That file is empty.")
    count, joined = {}, OrderedDict()

    def edit(new):
        found = parse_fav_conf(text, fav_limit=500, net_limit=50)
        servers = [server_of(net) for net in found["nets"] + ([bm_net()] if any(fav["mode"] == "STFU" for fav in found["favs"]) else [])]
        joined.update(join_nets(new, list(OrderedDict.fromkeys(servers))))
        before = len(new["nets"])
        if node:
            new["node_skip"] = []
            merge_node(new, text)
        before = len(new["nets"]) - before
        count.update(import_conf(new, found, joined))
        count["nets"] += before
        if not count["new"] + count["same"] + count["full"]:
            raise SettingsError("Node Controller has no DMR talkgroups saved." if node else
                                "That file has no DMR favorites. Load nodetalker_favorites.conf or asl_dvs.conf from your node.")
    old = change_settings(edit)
    said = "Added %s and %s." % (_count(count["new"], "favorite", "favorites"), _count(count["nets"], "network", "networks"))
    for name, extra in joined.items():
        said += " %s %s the same network as %s, so %s talkgroups are under %s." % (_spell(extra), *(("is", name, "its") if len(extra) == 1 else ("are", name, "their")), name)
    if count["same"]:
        said += " %d %s already here." % (count["same"], "was" if count["same"] == 1 else "were")
    if count["twice"]:
        said += " %d %s listed twice." % (count["twice"], "was" if count["twice"] == 1 else "were")
    if count["full"]:
        said += " Left out %d: the list holds %d favorites." % (count["full"], FAV_MAX)
    if count["other"]:
        said += " Left out %d for other modes." % count["other"]
    if count["bad"]:
        said += " %s could not be used. The log says why." % _count(count["bad"], "line", "lines")
    log_event("Favorites file: %s" % said)
    return hotspot_apply(old, said)


def tune(body):
    settings = settings_now()
    off = body.get("off") is True
    if not hotspot_complete():
        return 409, "Install the hotspot programs first, on the Edit tab."
    missing = settings_missing(settings)
    if missing:
        return 409, "Add %s first." % _spell(missing)
    use = look(settings)
    name = (use.tune["net"] or use.main or use.nets[0]["name"]) if off else body.get("net")
    typed = tg = OFF_TG if off else pick_num(find_net(settings["nets"], name), body.get("tg"))
    note = ""

    def edit(new):
        nonlocal tg, note
        net = find_net(new["nets"], name)
        if net is None:
            raise SettingsError("Pick the network from the list.")
        bridge = bridge_of(net)
        if bridge and net["on"] and not bridge_ready(bridge):
            raise SettingsError("%s: %s" % (bridge.name, BRIDGE_BUILD))
        if net not in used_nets(new):
            raise SettingsError("%s %s on the Edit tab first." % ("Type the password for" if net["on"] else "Turn on", net["name"]))
        tg = net_tg(net, typed)
        if bridge and tg != OFF_TG and not room_find(bridge, check_room(bridge, tg)):
            raise SettingsError("%s is not in the room list." % pick_text(tg, bridge.name) if rooms_now(bridge) else NO_ROOMS)
        note = tg_note(net, typed, tg)
        new["tunes"] = (new["tunes"] + [{"net": net["name"], "tg": tg, "at": time.time()}])[-TUNES_KEPT:]
        new["open"] = "" if tg == OFF_TG else net["name"]
    old = change_settings(edit)
    log_event("Talkgroup: %s on %s" % (pick_text(tg, name), name))
    return hotspot_apply(old, "This Pi is silent now. Press Start, or key up once on TG 9, to tell %s too." % name if tg == OFF_TG else "%s is picked. %sPress Start, or key up once on TG 9, to start it." % (pick_text(tg, name), note and note + " "))


def keep_port():
    settings = settings_now()
    if not hotspot_complete() or settings_missing(settings) or job_now()["running"]:
        return False
    radio = find_radio()
    if not radio or os.path.realpath(radio["port"]) == os.path.realpath(_last_port()):
        return False
    log_event("The radio is on another port now: %s" % radio["port"])
    with HOTSPOT_LOCK:
        write_host_file(settings_now(), radio["port"])
        _systemctl("try-restart", HOST_UNIT)
    return True


def keyed_net(use, calls):
    keyed = [call for call in calls if call["way"] == "in" and call["to"].startswith("TG ") and call["at"] >= use.tune["at"]]
    last = place(use, keyed[-1]["to"], keyed[-1]["at"]) if keyed else {"tg": OFF_TG}
    return last["net"] if last["tg"] != OFF_TG else ""


def in_a_call(use, now):
    if not now or now["way"] == "in" or not now["to"].startswith("TG "):
        return bool(now)
    return place(use, now["to"], now["at"])["net"] == use.open


def keep_net():
    settings, job = settings_now(), job_now()
    use = look(settings)
    if (len(use.links) < 2 and not use.silent) or not hotspot_complete() or settings_missing(settings) or (job["running"] and job["action"] == "reset"):
        return False
    limit = settings["radio"]["limit"]
    seen = WATCH.refresh(limit)
    if seen["now"] and seen["now"]["way"] == "in":
        return False
    name = keyed_net(use, seen["calls"])
    if name and (use.silent or name != use.open):
        change_settings(lambda new: new.update(open=keyed_net(look(new), seen["calls"]) or new["open"]))
        if open_net(settings_now()) == name:
            log_event("The handheld keyed up on %s. The other networks are quiet now." % name)
    with HOTSPOT_LOCK:
        settings = settings_now()
        if not file_old(NET_INI, gateway_ini(settings)) or units_state()[NET_UNIT]["active"] not in ("active", "activating"):
            return False
        WATCH.hurry()
        if in_a_call(look(settings), WATCH.refresh(limit)["now"]):
            return False
        bad = networks_restart(rooms=False)
    if bad:
        log_event("The networks could not be restarted: %s" % bad, "err")
    return True


def keep_units():
    if not hotspot_complete() or job_now()["running"]:
        return False
    old = {name: text for name, text in hotspot_units().items() if file_old(os.path.join(UNIT_DIR, name), text)}
    if (not old and os.path.exists(REPORT_TOOL) and not file_old(REPORT_TOOL, RADIO_READER)) or WATCH.refresh(settings_now()["radio"]["limit"])["now"]:
        return False
    with HOTSPOT_LOCK:
        write_reader()
        for name, text in old.items():
            atomic_write(os.path.join(UNIT_DIR, name), text, mode=0o644)
        if old:
            _systemctl("daemon-reload")
            _systemctl("try-restart", *old)
            log_event("The hotspot's services are updated.")
    return True


def keep_rooms():
    settings = settings_now()
    if settings_missing(settings) or job_now()["running"]:
        return False
    old = [bridge for bridge in BRIDGES if bridge_old(settings, bridge)]
    seen = WATCH.refresh(settings["radio"]["limit"]) if old else {}
    old = [bridge for bridge in old if not seen["now"] and seen["rooms"].get(bridge.name, {"stuck": True}).get("stuck")]
    with HOTSPOT_LOCK:
        for bridge in old:
            bridge_run(settings_now(), bridge)
    return bool(old)


JOB_TOLD = {}


def job_told():
    job = job_now()
    state = (job["started"], job["ended"], job["running"])
    if JOB_TOLD.setdefault("state", state) != state and not job["running"] and job["started"]:
        log_event("Hotspot programs: %s" % " ".join([job["message"] or "It ended.", job["line"]]).strip(), "info" if job["ok"] else "warn")
    JOB_TOLD["state"] = state


def keeper_loop():
    beat, said = 0, {}
    while True:
        for what, check, every in (("Network in use", keep_net, 1), ("Hotspot programs", job_told, 1), ("Node Controller's networks", node_sync, 10), ("Port check", keep_port, 10), ("Rooms", keep_rooms, 5), ("Hotspot services", keep_units, 5), ("Radio report", report_told, 5), ("User IDs", ids_keep, 100)):
            if beat % every:
                continue
            try:
                check()
                said.pop(what, None)
            except Exception as exc:
                if said.get(what) != str(exc):
                    said[what] = str(exc)
                    log_event("%s: %s" % (what, exc), "warn")
        beat += 1
        time.sleep(KEEP_SEC)


SERVICE_ACTIONS = dict({unit: ("start", "restart", "stop") for unit in HOTSPOT_UNITS + BRIDGE_UNITS}, **{SERVICE_NAME: ("restart",)})


def service_action(unit, action):
    if action not in SERVICE_ACTIONS.get(unit, ()):
        return 400, "That service can't do that."
    if unit == SERVICE_NAME:
        log_event("Restart of this page asked for")
        threading.Timer(0.5, _systemctl, ("--no-block", "restart", unit)).start()
        return 200, "This page is restarting."
    if unit_owner(unit) != "ours":
        return 409, "That service is not installed yet."
    bridge = next((bridge for bridge in BRIDGES if unit in bridge.units), None)
    if action != "stop":
        missing = settings_missing(settings_now())
        if missing:
            return 409, "Add %s first." % _spell(missing)
        if bridge and not bridge_used(settings_now(), bridge):
            return 409, "Turn %s on first, on the Edit tab." % bridge.name
        if unit == HOST_UNIT:
            units_off(DVSWITCH, lambda text: log_event(text, "warn"))
    with HOTSPOT_LOCK:
        if action != "stop":
            if bridge:
                write_bridge_files(settings_now(), bridge)
            else:
                (write_host_file if unit == HOST_UNIT else write_net_file)(settings_now())
        done = _systemctl(action, unit)
    log_event("%s: %s" % (unit, action))
    if done.returncode != 0:
        return 500, "systemctl %s failed: %s" % (action, _why(done))
    return 200, {"start": "Started.", "restart": "Restarting.", "stop": "Stopped."}[action]


POWER_CMDS = {"reboot": (["reboot"], "Rebooting..."), "shutdown": (["shutdown", "-h", "now"], "Shutting down...")}


def system_power(what, who="?"):
    if what not in POWER_CMDS:
        return {"ok": False, "error": "Unknown action."}
    cmd, message = POWER_CMDS[what]
    if os.geteuid() != 0:
        return {"ok": False, "error": f"root required for {what}"}
    log_event(f"System {what} requested from {who}", "warn")

    def go():
        time.sleep(1)
        try:
            subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError as exc:
            log_event(f"System {what} failed: {exc}", "err")

    threading.Thread(target=go, daemon=True).start()
    return {"ok": True, "message": message}


def _bt_uptime() -> float:
    try:
        with open("/proc/uptime", "r") as f:
            return float(f.read().split()[0])
    except (OSError, ValueError, IndexError):
        return 0.0


_cpu_last = [0.0, 0, 0, None]
_cpu_lock = threading.Lock()


def _read_cpu_times():
    try:
        with open("/proc/stat", encoding="ascii") as fh:
            vals = [int(x) for x in fh.readline().split()[1:9]]
    except (OSError, ValueError):
        return None
    if len(vals) < 5:
        return None
    return sum(vals), vals[3] + vals[4]


def cpu_percent():
    with _cpu_lock:
        now = time.monotonic()
        if now - _cpu_last[0] > 30:
            _cpu_last[1], _cpu_last[2] = _read_cpu_times() or (0, 0)
            time.sleep(0.25)
        elif now - _cpu_last[0] < 1:
            return _cpu_last[3]
        total, idle = _read_cpu_times() or (0, 0)
        spent = total - _cpu_last[1]
        busy = round(100 * (1 - (idle - _cpu_last[2]) / spent)) if spent > 0 else _cpu_last[3]
        _cpu_last[:] = [time.monotonic(), total, idle, busy]
        return busy


PI_THROTTLE_NOW = {0: "under-voltage", 1: "frequency capped", 2: "throttled", 3: "soft temperature limit"}
PI_THROTTLE_SINCE = {16: "under-voltage", 17: "frequency capped", 18: "throttled", 19: "soft temperature limit"}


def pi_read_temp():
    try:
        with open("/sys/class/thermal/thermal_zone0/temp", encoding="ascii") as fh:
            return round(int(fh.read().strip()) / 1000.0, 1)
    except (OSError, ValueError):
        return None


def pi_read_throttled():
    try:
        r = subprocess.run(["vcgencmd", "get_throttled"], capture_output=True, text=True, timeout=3)
    except (OSError, subprocess.SubprocessError):
        return None
    m = re.search(r"0x([0-9a-fA-F]+)", r.stdout or "")
    return int(m.group(1), 16) if m else None


def pi_flags(bits):
    if bits is None:
        return [], []
    now = [name for b, name in PI_THROTTLE_NOW.items() if bits & (1 << b)]
    since = [name for b, name in PI_THROTTLE_SINCE.items() if bits & (1 << b)]
    return now, since


def supply_note():
    now, since = pi_flags(pi_read_throttled())
    if "under-voltage" in now:
        return "The supply voltage is low now. Use a better power supply."
    if "under-voltage" in since:
        return "The supply voltage has been low since the last start."
    if "throttled" in now:
        return "The Pi has slowed down because it is hot."
    return ""


def wifi_state():
    iface = ""
    for line in read_sys("/proc/net/route").splitlines()[1:]:
        part = line.split()
        if len(part) > 3 and part[1] == "00000000":
            iface = part[0]
            break
    for line in read_sys("/proc/net/wireless").splitlines()[2:]:
        name, _, rest = line.partition(":")
        name = name.strip()
        if iface and name != iface:
            continue
        try:
            strength = max(0, min(100, round(float(rest.split()[1].rstrip(".")) / 70 * 100)))
        except (IndexError, ValueError):
            strength = None
        ssid = (_run(["iwgetid", "-r", name], 5) or "").strip()
        if not ssid:
            found = re.search(r"^\s*SSID: (.+)$", _run(["iw", "dev", name, "link"], 5) or "", re.M)
            ssid = found.group(1).strip() if found else "connected"
        return {"label": "Wi-Fi", "text": "%s, %d%%" % (ssid[:40], strength) if strength is not None else ssid[:40],
                "tone": "ok" if strength is None or strength >= 40 else "warn"}
    if iface:
        return {"label": "Network", "text": "Wired, " + iface, "tone": "ok"}
    return {"label": "Network", "text": "Not connected", "tone": "bad"}


_REACH = {}
_reach_lock = threading.Lock()


def _reach_run(host):
    text, tone = "The server's name was not found", "bad"
    try:
        socket.getaddrinfo(host, None, type=socket.SOCK_DGRAM)
        out = _run(["ping", "-n", "-q", "-c", "1", "-W", "3", host], 8) or ""
        found = re.search(r"= [\d.]+/([\d.]+)/", out)
        text, tone = ("Reachable, %d ms" % round(float(found.group(1))), "ok") if found else ("Reachable, no ping answer", "ok")
    except OSError:
        pass
    with _reach_lock:
        _REACH[host] = {"at": time.monotonic(), "busy": False, "text": text, "tone": tone}


def reach_state(host):
    with _reach_lock:
        row = _REACH.setdefault(host, {"at": None, "busy": False, "text": "Checking", "tone": ""})
        if not row["busy"] and (row["at"] is None or time.monotonic() - row["at"] > 60):
            row["busy"] = True
            threading.Thread(target=_reach_run, args=(host,), daemon=True, name="reach").start()
        return {"text": row["text"], "tone": row["tone"]}


SD_BAD_RE = re.compile(r"(mmcblk|mmc\d|EXT4-fs).*(error|timeout|timed out|failed|remount)|I/O error", re.I)
_SD = {"at": 0.0, "health": None, "disk": ""}
_SD_TEST = {"running": False, "text": "", "tone": "", "at": 0}
_sd_lock = threading.Lock()


def _get_boot_disk():
    try:
        result = subprocess.run(
            ["findmnt", "-no", "SOURCE", "/"],
            capture_output=True, text=True, timeout=5,
        )
        root_src = result.stdout.strip() if result.returncode == 0 else ""
        if not root_src:
            return None
        result2 = subprocess.run(
            ["lsblk", "-no", "PKNAME", root_src],
            capture_output=True, text=True, timeout=5,
        )
        pkname = result2.stdout.strip() if result2.returncode == 0 else ""
        return pkname or None
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError) as exc:
        log_event(f"_get_boot_disk: could not resolve boot disk: {exc}", "warn")
        return None


def sd_state():
    with _sd_lock:
        if _SD["health"] is None or time.monotonic() - _SD["at"] > 600:
            text = _run(["journalctl", "-q", "-k", "-b", "-p", "4", "-o", "cat", "-n", "3000"], 20)
            bad = [line for line in (text or "").splitlines() if SD_BAD_RE.search(line)]
            _SD.update(at=time.monotonic(), disk=_get_boot_disk() or "", health={"text": "Not known" if text is None else "No errors since the start" if not bad else
                                                    "%d error lines since the start" % len(bad),
                                                    "tone": "" if text is None else "bad" if bad else "ok"})
        health = dict(_SD["health"])
        test = dict(_SD_TEST)
        disk = _SD["disk"]
    for line in read_sys("/proc/mounts").splitlines():
        part = line.split()
        if len(part) > 3 and part[1] == "/" and "ro" in part[3].split(","):
            health = {"text": "Read-only: the Pi can't save anything", "tone": "bad"}
    stat = read_sys(os.path.join(SYS_DIR, "block", disk, "stat")).split() if disk else []
    kept = os.path.isdir("/var/log/journal")
    return {"health": health, "written": int(stat[6]) * 512 if len(stat) > 6 and stat[6].isdigit() else None,
            "logs": "No, on the card" if kept else "Yes", "test": test, "can_test": bool(disk)}


def _sd_test_run(disk):
    tone, text = "bad", ""
    try:
        size = int(read_sys(os.path.join(SYS_DIR, "block", disk, "size")) or 0) * 512
        if size <= 0:
            raise ValueError("its size is not known")
        fd = os.open(os.path.join(DEV_DIR, disk), os.O_RDONLY)
        try:
            piece, count, got = min(size, 4 * 1048576), 64, 0
            began = time.monotonic()
            for i in range(count):
                at = (size - piece) * i // max(1, count - 1) // 4096 * 4096
                os.posix_fadvise(fd, at, piece, os.POSIX_FADV_DONTNEED)
                got += len(os.pread(fd, piece, at))
            secs = max(0.01, time.monotonic() - began)
        finally:
            os.close(fd)
        text = "Read %d MB across the card with no errors, %.0f MB/s" % (got // 1048576, got / 1048576 / secs)
        tone = "ok"
    except (OSError, ValueError) as exc:
        text = "Reading the card failed: %s" % exc
    log_event("SD card test: %s" % text, "ok" if tone == "ok" else "err")
    with _sd_lock:
        _SD_TEST.update(running=False, text=text, tone=tone, at=time.time())


def sd_test_start():
    disk = _get_boot_disk()
    if not disk:
        return 409, "The card could not be found."
    with _sd_lock:
        if _SD_TEST["running"]:
            return 409, "The test is running."
        _SD_TEST.update(running=True, text="Reading", tone="")
    threading.Thread(target=_sd_test_run, args=(disk,), daemon=True, name="sdtest").start()
    return 200, "Reading parts of the whole card. Nothing is written."


VOICE_LIMITS = (3.0, 3.0, 4.0)
VOICE_STEPS = 26
_VOICE_TEST = {"running": False, "rows": [], "at": 0}
_voice_lock = threading.Lock()


def voice_verdict(text):
    same = re.search(r"^same: (\d+) of (\d+)$", text, re.M)
    if same:
        good = same[1] == same[2] and same[2] != "0"
        return good, "Every piece came back unchanged" if good else "%s of %s pieces came back unchanged" % same.groups()
    steps = [(way, hertz, level, [abs(float(v)) for v in away]) for way, hertz, level, *away
             in re.findall(r"^(sent|heard) (\d+) Hz, (-?\d+) dB, \d+: loudness ([-+.\da-z]+), pitch ([-+.\da-z]+), tone ([-+.\da-z]+)$", text, re.M)]
    if len(steps) != VOICE_STEPS:
        return False, "The test stopped at step %d of %d" % (len(steps), VOICE_STEPS)
    bad = [step for step in steps if not all(v <= limit for v, limit in zip(step[3], VOICE_LIMITS))]
    if bad:
        return False, "%d of %d steps are off, the first %s at %s Hz and %s dB: loudness off by %.1f dB, pitch by %.1f %%, tone by %.1f dB" % (len(bad), VOICE_STEPS, *bad[0][:3], *bad[0][3])
    return True, "Loudness within %.1f dB, pitch within %.1f %%, tone within %.1f dB" % tuple(max(step[3][i] for step in steps) for i in range(3))


def voice_row(bridge, job):
    key = bridge.keys[1]
    row = {"name": bridge.mode, "tone": ""}
    if not os.path.isfile(program_path(key)):
        return dict(row, text="Not installed")
    if job["commits"].get(key) != PROGRAMS[key]["commit"] + edits_id(PROGRAMS[key]):
        return dict(row, tone="warn", text="Not tested. Press Update on the Install card first")
    said = _run([program_path(key), "--test"], 60)
    if said is None:
        return dict(row, tone="bad", text="Failed. The program stopped or took too long")
    good, text = voice_verdict(said)
    return dict(row, tone="ok" if good else "bad", text="%s. %s" % ("Passed" if good else "Failed", text))


def _voice_test_run():
    rows = []
    try:
        for bridge in BRIDGES:
            rows.append(voice_row(bridge, job_now()))
            with _voice_lock:
                _VOICE_TEST["rows"] = list(rows)
            log_event("Voice test, %s: %s" % (rows[-1]["name"], rows[-1]["text"]), "err" if rows[-1]["tone"] == "bad" else "ok")
    finally:
        with _voice_lock:
            _VOICE_TEST.update(running=False, at=time.time())


def voice_test_start():
    if job_now()["running"]:
        return 409, "Wait until the install is done."
    with _voice_lock:
        if _VOICE_TEST["running"]:
            return 409, "The test is running."
        _VOICE_TEST.update(running=True, rows=[])
    threading.Thread(target=_voice_test_run, daemon=True, name="voicetest").start()
    return 200, "Testing the voice of each network. Nothing is sent."


def voice_view():
    with _voice_lock:
        return dict(_VOICE_TEST, rows=list(_VOICE_TEST["rows"]))


ECHO_PATH = os.path.join(STATE_DIR, "echo_call.txt")
ECHO_RE = re.compile(r"\b(?:echo|parrot)", re.I)
ECHO_WAIT, ECHO_LATE, ECHO_END, ECHO_MOST = 120, 15, 2, 150000
_ECHO = {"running": False, "text": "", "tone": ""}


def echo_room(settings):
    use = look(settings)
    bridge, tg = bridge_named(use.open), use.tune["tg"]
    if not bridge or use.tune["net"] != use.open:
        return None, ""
    name = spot(use, bridge.name, tg)["name"] or room_text(bridge, tg)
    return bridge, name if ECHO_RE.search(name) else ""


def echo_listen(bridge):
    ways = {(bridge.back, bridge.udp): 0, (bridge.udp, bridge.back): 1, (bridge.link, bridge.gate): 2, (bridge.gate, bridge.link): 3}
    rows, size, last, back, end = [], 0, 0.0, False, time.monotonic() + ECHO_WAIT
    with hand_ear() as sock:
        while size < ECHO_MOST and (left := end - time.monotonic()) > 0:
            sock.settimeout(left)
            try:
                packet = sock.recv(2048)
            except socket.timeout:
                break
            at = (packet[0] & 15) * 4
            way, data, now = ways.get(struct.unpack("!2H", packet[at:at + 4])), packet[at + 8:], time.monotonic()
            voice = data[:4] == b"DMRD"
            if way is None or not (rows or (way == 0 and voice)):
                continue
            rows.append(struct.pack("!BHH", way, min(65535, int((now - last) * 1000)) if rows else 0, len(data)) + data)
            size, last = size + len(data), now
            if voice:
                back = back or way == 1
                end = now + (ECHO_END if back else ECHO_LATE)
    return b"".join(rows), back


def _echo_run(bridge, name):
    text, tone = "", "bad"
    try:
        kept, back = echo_listen(bridge)
        if kept:
            code = base64.encodebytes(zlib.compress(kept, 9)).decode()
            os.makedirs(STATE_DIR, mode=0o711, exist_ok=True)
            atomic_write(ECHO_PATH, "\n".join(row for row in (log_top(), "Echo call, %s, %s" % (bridge.mode, name), slider_text(bridge), code) if row))
            text, tone = ("Kept at %s, %s. Press Copy the echo call" % (time.strftime("%H:%M:%S"), name), "ok") if back else ("Your call was kept, but no echo came back", "warn")
        else:
            text, tone = "No call was heard in 2 minutes", "warn"
    except OSError as exc:
        text = "The call could not be kept: %s" % exc
    finally:
        with _voice_lock:
            _ECHO.update(running=False, text=text or "It stopped", tone=tone)
        log_event("Echo call: %s" % (text or "it stopped"), "err" if tone == "bad" else "info")


def echo_start():
    bridge, name = echo_room(settings_now())
    if not bridge or not name:
        return 409, "Pick an echo or parrot room of YSF, NXDN, P25, D-Star or M17 first."
    with _voice_lock:
        if _ECHO["running"]:
            return 409, "It is waiting for your call."
        _ECHO.update(running=True, text="Waiting for your call to %s" % name, tone="")
    threading.Thread(target=_echo_run, args=(bridge, name), daemon=True, name="echocall").start()
    return 200, "Key up on TG 9 within 2 minutes and say one short sentence. It is kept until the echo has ended."


def echo_view():
    with _voice_lock:
        return dict(_ECHO, kept=os.path.isfile(ECHO_PATH))


def echo_text():
    try:
        with open(ECHO_PATH, encoding="ascii", errors="replace") as fh:
            return fh.read()
    except OSError:
        return "No echo call is kept."


def system_view():
    settings = settings_now()
    mem = _hc_meminfo()
    disk = shutil.disk_usage("/")
    units = units_state()
    about = {HOST_UNIT: "Runs the radio", NET_UNIT: "Joins the DMR networks", SERVICE_NAME: "This page"}
    about.update((unit, STEPS[key][1]) for unit, key in zip(BRIDGE_UNITS, BRIDGE_KEYS))
    rows = []
    for name in units:
        rows.append(dict(units[name], unit=name, name=name.split(".")[0], about=about[name], actions=list(SERVICE_ACTIONS[name])))
    load = read_sys("/proc/loadavg").split()
    return {"ok": True, "cpu": cpu_percent(), "load": load[0] if load else "", "temp": pi_read_temp(), "supply": supply_note(),
            "mem": {"total": mem.get("MemTotal", 0), "used": max(0, mem.get("MemTotal", 0) - mem.get("MemAvailable", 0)),
                    "swap": max(0, mem.get("SwapTotal", 0) - mem.get("SwapFree", 0))},
            "disk": {"total": disk.total, "used": disk.used},
            "services": rows, "others": others_view(units[HOST_UNIT]["active"] in ("active", "activating")), "net": {"link": wifi_state(), "ips": [str(ip) for ip in tls_lan_ips() if not ipaddress.ip_address(str(ip)).is_loopback][:4],
                                      "reach": [dict(reach_state(net["address"].rpartition(":")[0]), name=net["name"]) for net, _names in look(settings).links if not bridge_of(net)],
                                      "modes": [{"name": bridge.name, "mode": bridge.mode} for bridge in log_modes()]},
            "sd": sd_state(), "voice": voice_view(), "echo": echo_view(), "update": update_view()}


LOG_VIEWS = {"radio": (HOST_UNIT,), "networks": (NET_UNIT,), **{bridge.keys[0]: bridge.units for bridge in BRIDGES}}
LOG_ROWS = 200
STAR_LIST_RE = re.compile(r"D-Plus: REF\d{3}\b")


def log_modes():
    settings = settings_now()
    return [bridge for bridge in BRIDGES if bridge_wanted(settings, bridge)]


def slider_text(bridge):
    settings = settings_now()
    rows = ["your voice " + level_text(settings["levels"][bridge.name]), help_text(settings["helps"][bridge.name])] if bridge.level else []
    if bridge is DSTAR:
        for key, value in settings["tone"].items():
            way, part = key.split("_")
            rows.append("%s you %s %s dB" % (part, way, "%+d" % value if value else "0"))
    return "%s sliders: %s" % (bridge.mode, ", ".join(rows)) if rows else ""


def log_top():
    return "%s %s, %s, system up %d minutes" % (APP_NAME, VERSION, time.strftime("%Y-%m-%d %H:%M:%S"), _bt_uptime() // 60)


def log_join(rows, parts):
    return "\n".join(rows + ["\n== %s ==\n%s" % (name, "\n".join(lines) or "None") for name, lines in parts])


def log_parts(views):
    return [(name, [log_view(which) or "No lines yet."]) for which, name in views]


def log_bridges():
    modes = log_modes()
    return [text for text in map(slider_text, modes) if text], [(bridge.keys[0], bridge.mode + " log") for bridge in modes]


def log_of_modes():
    sliders, views = log_bridges()
    return log_join([log_top(), *sliders], log_parts(views)) if views else "No mode is on. Switch one on on the Edit tab."


def log_all():
    s = status_view()
    sliders, views = log_bridges()
    clock = lambda at: time.strftime("%H:%M:%S", time.localtime(at))
    tune = s["tune"]
    rows = [log_top(),
            "Hotspot: %s" % ". ".join(text for text in (s["host"]["text"], s["host"].get("note")) if text),
            "Radio: %s" % ("%s, %s" % (s["radio"]["dev"], s["firmware"] or "firmware not known yet") if s["radio"] else "not plugged in"),
            "TG 9 is %s" % ("%s on %s, picked at %s" % (pick_text(tune["tg"], tune["net"]), tune["net"], clock(tune_now(settings_now())["at"])) if tune["tg"] else "not set"),
            "Handheld: %s" % ("last keyed up on %s at %s%s" % (tune["keyed"]["on"], clock(tune["keyed"]["at"]), ", signal lost after %.1f seconds" % s["lost"]["secs"]
                                                               if s["lost"] and s["lost"]["at"] == tune["keyed"]["at"] else "") if tune["keyed"] else "no key-up heard yet"),
            "Network in use: %s" % ("none, disconnected" if tune["silent"] else s["open"] or "all of them"), *sliders]
    rows += report_text(s["report"])
    rows += ["Other services: %s" % ", ".join("%s %s" % (row["name"], row["text"].lower()) for row in others if row["found"]) for others in (others_view(False),) if others]
    parts = [("Network states", ["%s: %s%s%s" % (net["name"], net["text"], " since " + clock(net["since"]) if net["state"] == "ok" and net["since"] else "",
                                                ", quiet" if net["quiet"] and net["state"] == "ok" else "") + (", shares %s's sign-in" % net["shares"] if net["shares"] else "") for net in s["nets"]]),
             ("Last Heard states", ["%s: %s" % (net["name"], net["text"]) for net in heard_nets()] if CALLERS.on() else ["Read only while the Last heard list is on the screen."])]
    parts += log_parts([("radio", "Radio log"), ("networks", "Networks log"), *views, ("page", "This page's log")])
    if radio_report():
        parts.insert(-1, ("The DM-1701's own log", report_log(radio_report())))
    return log_join(rows, parts)


def hide_words(text):
    for word in sorted({net["password"] for net in settings_now()["nets"] if not bridge_of(net)} - {""}, key=len, reverse=True):
        text = text.replace(word, "(hidden)")
    return text


def log_view(which):
    if which == "all":
        return log_all()
    if which == "modes":
        return log_of_modes()
    if which == "echo":
        return echo_text()
    if which == "page":
        with _log_lock:
            rows = [(stamp[11:], text) for stamp, _level, text in list(_log)[-LOG_ROWS:]]
    elif which in LOG_VIEWS:
        found = journal_rows(LOG_VIEWS[which], ["-n", str(LOG_ROWS * (3 if which == DSTAR.keys[0] else 1))])
        if found is None:
            return "The system log could not be read."
        said = [(ts, STAMP_RE.sub("", text)) for _unit, ts, text, _cursor in found if text]
        rows = [(time.strftime("%H:%M:%S", time.localtime(ts)), text) for ts, text in said if not STAR_LIST_RE.match(text)][-LOG_ROWS:]
    else:
        return None
    return hide_words("\n".join("%s  %s" % row for row in rows))


USER_AGENT = "dmrgate/" + VERSION
HEARD_SHOWN = 80
AIR_KEEP = 30
FEED_MAX = 200
FEED_MIN = 5
KERCHUNK_SEC = 2
LIVE_SWEEP_SEC = 300
BOARD_TYPES = ("m17", "ysf", "dstar", "p25", "nxdn", "fcs")
LOW_EVERY = {"timer": 30, "svx": 15, "asl": 15, "board": 60}
ASL_KEYED_EVERY = 5
CALLERS_ASK_SEC = 45
CALLERS_KEEP = 200
CALLERS_NODES = 50
HTML_MIN_EVERY = 15
HU_LIVE_SEC = 90
FDMR_LOG_RE = re.compile(r"^\s*(\d\d):(\d\d):(\d\d)\s+VOICE\s+(START|END)\b.*?\bTGID:\s*(\d+)\s*(.*?)\s*"
                         r"\bSUB:\s*(\d+)\s*;?\s*([^,]*?)\s*(?:,\s*(.*?))?\s*(?:Time:\s*(\d+)\s*s)?\s*$")
FDMR_INFLATE_MAX = 2 * 1024 * 1024
CALL_KEYS = ("sourcecall", "callsign", "call", "src_call", "source_call", "csign", "src_callsign", "user")
TG_KEYS = ("destinationid", "talkgroup", "tg", "tgid", "tg_id", "dst", "dst_id", "destination", "dest", "group")
TIME_KEYS = ("start", "timestamp", "time", "ts", "started", "start_time", "date", "datetime", "created_at",
             "last_heard", "lastheard", "heard")
NAME_KEYS = ("sourcename", "name", "fname", "first_name", "firstname", "src_name")
ID_KEYS = ("sourceid", "dmrid", "dmr_id", "src_id", "radio_id", "radioid", "source_id", "subscriber_id", "rid")
DUR_KEYS = ("duration", "dur", "tx_time", "txtime", "length", "seconds", "tx")
STOP_KEYS = ("stop", "end", "stop_time", "end_time")
VIA_KEYS = ("linkcall", "via", "repeater", "hotspot", "source_peer", "peer", "linkname", "rptr", "client")
TGNAME_KEYS = ("destinationname", "tg_name", "talkgroup_name", "tgname", "tg_label")
HEAD_MAP = (
    (("tg name", "talkgroup name", "tg label"), "tgname"),
    (("subscriber id", "sub id"), "dmrid"),
    (("source server",), "server"),
    (("callsign", "call sign", "call", "source call", "subscriber"), "callsign"),
    (("talkgroup", "talk group", "tg", "destination", "dst"), "talkgroup"),
    (("dmr id", "dmrid", "radio id", "source id"), "dmrid"),
    (("name",), "name"),
    (("duration", "dur", "tx (s)", "tx", "length", "seconds"), "duration"),
    (("timestamp", "time", "heard", "last heard", "start"), "time"),
    (("date",), "date"),
    (("repeater", "hotspot", "source", "via", "peer"), "via"),
)
HU_WORDS = ("hamunited", "hams united", "ham united", "hamsunited")
KNOWN_NETS = (
    ("brandmeister", "BrandMeister", ("brandmeister",), "https://brandmeister.network/?page=lh"),
    ("tgif", "TGIF", ("tgif",), "https://prime.tgif.network/lastheard-v3.php"),
    ("freedmr", "FreeDMR", ("freedmr",), "https://freedmr.uk/global-last-heard/"),
    ("dmrplus", "DMR+", ("dmr+", "dmrplus", "dmr-plus", "dmr_plus"), ""),
    ("amcomm", "AmComm", ("amcomm",), "https://amcomm.network/dashboards"),
    ("qrm", "QRM", ("qrm",), "https://kc3ol.net/last_heard"),
    ("freestar", "FreeSTAR", ("freestar", "system x", "systemx"), "https://dmr.freestar.network/dashboard"),
    ("quadnet", "QuadNet", ("quadnet", "openquad"), "https://openquad.net/last.php"),
    ("hamunited", "Ham United", HU_WORDS, "http://hamunited.com/"),
)
GROUP_FEEDS = {"freestar": ("fdmr", "https://dmr.freestar.network/dashboard"),
               "quadnet": ("fdmr", "https://%s/dashboard/"),
               "amcomm": ("fdmr", "http://%s/"),
               "adn": ("fdmr", "https://%s/ws"),
               "freedmr": ("html", "https://freedmr-lh.gb7fr.org.uk/?limit=25")}
DEFAULT_NETWORKS = OrderedDict([
    ("brandmeister", {
        "name": "STFU", "type": "bm", "enabled": True,
        "url": "https://api.brandmeister.network", "path": "/lh",
        "join": "everything",
        "tg_names_url": "https://api.brandmeister.network/v2/talkgroup",
        "tgs": "", "nc_lists": ["STFU"],
    }),
    ("tgif", {
        "name": "TGIF", "type": "tgif", "enabled": True,
        "url": "https://prime.tgif.network", "poll": 15, "utc": True,
        "path": "/socket.io", "join": "", "event": "",
        "tg_names_url": "https://api.tgif.network/dmr/talkgroups/json",
        "tgs": "", "nc_lists": ["NET_TGIF", "DMR"],
    }),
    ("hamsunited", {
        "name": "Ham United", "type": "hu", "enabled": True,
        "url": "https://hamunited.com/pages/home_live_data.php", "poll": 10, "utc": True, "tz": "America/Chicago",
        "path": "/socket.io", "join": "", "event": "", "tg_names_url": "",
        "tgs": "",
    }),
])


def _deepcopy(o):
    return json.loads(json.dumps(o))


def low_bw(nd):
    return nd.get("low") is True


def pace(nd, every, kind):
    return max(every, LOW_EVERY[kind]) if low_bw(nd) else every


def echo_node(num):
    s = str(num or "").strip()
    return "3%06d" % int(s) if s.isdigit() and 0 < int(s) < 1000000 else ""


def own_tgs(nd):
    if nd.get("type") in BOARD_TYPES:
        return ""
    out = []
    for f in nd.get("favs") or []:
        x = str(f.get("num") or "").strip().upper()
        if f.get("mode") == "EchoLink":
            x = echo_node(x)
        if x and x not in out:
            out.append(x)
    return ", ".join(out)


def split_list(text):
    return [x.strip().upper() for x in str(text or "").replace(";", ",").split(",") if x.strip()]


def kerchunk(row):
    d = row.get("dur")
    return not row.get("live") and isinstance(d, (int, float)) and d < KERCHUNK_SEC


class ActiveFeed:
    def __init__(self):
        self.items = {}
        self.prev = {}

    def drop(self, gone):
        for fk in [fk for fk, (n, r) in self.items.items() if gone(n)]:
            del self.items[fk]
            self.prev.pop(fk, None)

    def put(self, nid, row):
        call = str(row.get("call") or "").strip().upper()
        if not call or not row.get("t") or row.get("wait"):
            return None
        fk = "|".join((nid, call, str(row.get("tg", "")).upper(), str(row.get("mod") or "")))
        cur = self.items.get(fk)
        if kerchunk(row):
            if cur is None or cur[1].get("k") != row.get("k"):
                return None
            prev = self.prev.pop(fk, None)
            if prev is None:
                del self.items[fk]
                return {"e": "fd", "n": nid, "f": fk, "r": None}
            self.items[fk] = prev
            return {"e": "fd", "n": nid, "f": fk, "r": dict(prev[1])}
        if cur is not None:
            old = cur[1]
            if old.get("k") != row.get("k") and (row.get("t") or 0) < (old.get("t") or 0):
                return None
            if all(old.get(f) == row.get(f) for f in ("k", "t", "live", "dur", "name", "tgname")):
                return None
        if cur is not None and cur[1].get("k") != row.get("k"):
            self.prev[fk] = cur
        self.items[fk] = (nid, dict(row))
        while len(self.items) > FEED_MAX:
            self._evict()
        if fk not in self.items:
            return None
        return {"e": "fd", "n": nid, "f": fk, "r": dict(row)}

    def _evict(self):
        count = {}
        for n, r in self.items.values():
            count[n] = count.get(n, 0) + 1
        pool = [fk for fk, (n, r) in self.items.items() if count[n] > FEED_MIN] or list(self.items)
        fk = min(pool, key=lambda x: self.items[x][1].get("t") or 0)
        del self.items[fk]
        self.prev.pop(fk, None)

    def list(self):
        return [{"n": n, "f": fk, "r": dict(r)} for fk, (n, r) in
                sorted(self.items.items(), key=lambda x: x[1][1].get("t") or 0, reverse=True)]

    def sweep(self, now, seen=None):
        seen = seen or {}
        out = []
        for fk, (nid, r) in list(self.items.items()):
            if r.get("live") and now - max(r.get("t", now), seen.get((nid, r.get("k")), 0)) > LIVE_SWEEP_SEC:
                r["live"] = False
                out.append({"e": "fd", "n": nid, "f": fk, "r": dict(r)})
        return out


class Callers:
    def __init__(self):
        self.lock = threading.Lock()
        self.rows = OrderedDict()
        self.want = {}
        self.nodes = frozenset()
        self.until = -1e9
        self.asked = threading.Event()

    def on(self, now=None):
        return (time.monotonic() if now is None else now) < self.until

    def ask(self, nodes, now=None):
        nodes = nodes if isinstance(nodes, list) else []
        nodes = frozenset(n for n in nodes[:CALLERS_NODES] if isinstance(n, str) and n.isdigit() and len(n) <= 7)
        was = self.on(now)
        self.until = (time.monotonic() if now is None else now) + CALLERS_ASK_SEC
        if not was or nodes != self.nodes:
            self.nodes = nodes
            self.asked.set()

    def set_want(self, want):
        with self.lock:
            changed, self.want = want != self.want, want
        return changed

    def nets(self):
        with self.lock:
            return set(self.want)

    def feed(self, nid, nd, shown):
        with self.lock:
            nodes = self.want.get(nid)
        if not nodes or nd.get("type") != "aslnodes":
            return nd
        return dict(nd, poll=ASL_KEYED_EVERY, tgs=nd.get("tgs") if shown else ", ".join(sorted(nodes)))

    def note(self, nid, row):
        call, tg = str(row.get("call") or "").strip().upper(), str(row.get("tg", "")).strip().upper()
        with self.lock:
            if not call or not row.get("t") or row.get("wait") or tg not in self.want.get(nid, ()):
                return
            key = (nid, row.get("k"))
            old = self.rows.get(key, {})
            live, dur = bool(row.get("live")), row.get("dur")
            end = row["t"] + dur if dur is not None else 0 if live else old.get("end") or (time.time() if old else row["t"])
            self.rows[key] = {"n": nid, "tg": tg, "call": call, "name": str(row.get("name") or "") or old.get("name", ""),
                              "start": row["t"], "end": 0 if live else end, "src": str(row.get("src") or "")}
            while len(self.rows) > CALLERS_KEEP:
                self.rows.popitem(last=False)

    def since(self, when):
        with self.lock:
            return [dict(r) for r in self.rows.values() if (r["end"] or r["start"] + LIVE_SWEEP_SEC) >= when]


CALLERS = Callers()


class Hub:
    def __init__(self):
        self.lock = threading.RLock()
        self.rows = {}
        self.air = {}
        self.last = {}
        self.active = ActiveFeed()
        self.seen = {}
        self.status = {}
        self.tgnames = {}
        self.settings = {"slots": [], "networks": {}}

    def _keep(self, nid):
        try:
            return max(5, min(1000, int(self.settings["networks"][nid].get("keep", 10))))
        except Exception:
            return 200

    def _passes(self, nid, row):
        nd = self.settings["networks"].get(nid, {})
        if nd.get("type") in BOARD_TYPES or nd.get("type") == "aslnodes":
            return True
        return str(row.get("tg", "")).strip().upper() in split_list(own_tgs(nd))

    def wants_air(self, nid):
        act = self.settings.get("active") or {}
        return act.get("all") is True and nid not in (act.get("off") or [])

    def ingest_air(self, nid, row):
        air = self.air.setdefault(nid, OrderedDict())
        old = air.get(row["k"])
        if old is not None:
            if all(old.get(f) == row.get(f) for f in ("dur", "live", "name", "tgname")):
                return None
            old.update({f: row[f] for f in ("dur", "live", "name", "tgname", "via") if row.get(f) not in (None, "")})
            old["live"] = bool(row.get("live"))
            return dict(old)
        air[row["k"]] = dict(row)
        while len(air) > AIR_KEEP:
            air.popitem(last=False)
        return dict(row)

    def ingest(self, nid, row):
        CALLERS.note(nid, row)
        if not row.get("tgname"):
            n = self.tgnames.get(nid, {}).get(str(row.get("tg", "")))
            if n:
                row["tgname"] = n
        with self.lock:
            store = self.rows.setdefault(nid, OrderedDict())
            key = row["k"]
            self._mark(nid, row)
            if key not in store and (key in self.air.get(nid, {}) or not self._passes(nid, row)):
                out = self.ingest_air(nid, row) if self.wants_air(nid) else None
                if out is None:
                    return
                fd = self.active.put(nid, out)
                self.broadcast({"e": "air", "n": nid, "r": out})
                if fd:
                    self.broadcast(fd)
                return
            if key in store:
                old = store[key]
                changed = False
                for f in ("dur", "live", "name", "tgname", "via"):
                    v = row.get(f)
                    if v not in (None, "") and old.get(f) != v:
                        old[f] = v
                        changed = True
                if changed:
                    fd = self.active.put(nid, old)
                    self.broadcast({"e": "upd", "n": nid, "r": dict(old)})
                    if fd:
                        self.broadcast(fd)
                return
            if not self._passes(nid, row):
                return
            keep = self._keep(nid)
            if len(store) >= keep and (row.get("t") or 0) < min((r.get("t") or 0) for r in store.values()):
                return
            store[key] = row
            tg = str(row.get("tg", "")).upper()
            if tg:
                self.last.setdefault(nid, {})[tg] = row
            while len(store) > keep:
                store.popitem(last=False)
            out = dict(row)
            fd = self.active.put(nid, row)
        self.broadcast({"e": "add", "n": nid, "r": out})
        if fd:
            self.broadcast(fd)

    def ingest_many(self, nid, rows):
        for r in sorted(rows, key=lambda r: r.get("t", 0)):
            self.ingest(nid, r)

    def _mark(self, nid, row):
        if row.get("live"):
            self.seen[(nid, row.get("k"))] = time.time()
        else:
            self.seen.pop((nid, row.get("k")), None)

    def _stale(self, nid, r, now):
        return now - max(r.get("t", now), self.seen.get((nid, r.get("k")), 0)) > LIVE_SWEEP_SEC

    def sweep_live(self):
        now = time.time()
        stale = []
        with self.lock:
            for nid in set(self.rows) | set(self.last):
                seen = set()
                for r in list(self.rows.get(nid, {}).values()) + list(self.last.get(nid, {}).values()):
                    if id(r) in seen:
                        continue
                    seen.add(id(r))
                    if r.get("live") and self._stale(nid, r, now):
                        r["live"] = False
                        stale.append(("upd", nid, dict(r)))
            for nid, air in self.air.items():
                for r in air.values():
                    if r.get("live") and self._stale(nid, r, now):
                        r["live"] = False
                        stale.append(("air", nid, dict(r)))
            fds = [fd for fd in (self.active.put(nid, r) for _, nid, r in stale) if fd]
            fds += self.active.sweep(now, self.seen)
            for sk in [sk for sk, t in self.seen.items() if now - t > LIVE_SWEEP_SEC]:
                del self.seen[sk]
        for ev, nid, r in stale:
            self.broadcast({"e": ev, "n": nid, "r": r})
        for fd in fds:
            self.broadcast(fd)

    def set_status(self, nid, state, msg=""):
        with self.lock:
            cur = self.status.get(nid)
            if cur and cur["state"] == state and cur["msg"] == msg:
                return
            now = int(time.time())
            self.status[nid] = {"state": state, "msg": msg, "since": now}
            if state in ("error", "connecting"):
                self.status[nid]["down"] = (cur or {}).get("down") or now
            st = dict(self.status[nid])
        self.broadcast({"e": "st", "n": nid, "s": st})

    def demand(self):
        return None if CALLERS.on() else set()

    def broadcast(self, msg):
        pass


HUB = Hub()
_HTML_TROUBLE = set()
FEEDS = {}
FEEDS_LOCK = threading.Lock()


def unzip_body(raw, limit):
    z = zlib.decompressobj(16 + zlib.MAX_WBITS)
    out = z.decompress(raw, limit)
    if len(out) < limit and not z.unconsumed_tail:
        out += z.flush()
    return out[:limit]


def http_get_text(url, accept, timeout=15, limit=4 * 1024 * 1024):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": accept, "Accept-Encoding": "gzip"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        charset = r.headers.get_content_charset() or "utf-8"
        raw = r.read(limit)
        if (r.headers.get("Content-Encoding") or "").strip().lower() == "gzip":
            raw = unzip_body(raw, limit)
    try:
        return raw.decode(charset, "replace")
    except LookupError:
        return raw.decode("utf-8", "replace")


class WSClosed(Exception):
    pass


class WSClient:
    GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"

    def __init__(self, url, timeout=30):
        self.url = url
        self.timeout = timeout
        self.sock = None
        self.buf = b""
        self.send_lock = threading.Lock()

    def connect(self):
        u = urllib.parse.urlsplit(self.url)
        secure = u.scheme in ("wss", "https")
        host = u.hostname
        port = u.port or (443 if secure else 80)
        path = (u.path or "/") + ("?" + u.query if u.query else "")
        raw = socket.create_connection((host, port), timeout=self.timeout)
        if secure:
            raw = ssl.create_default_context().wrap_socket(raw, server_hostname=host)
        self.sock = raw
        key = base64.b64encode(os.urandom(16)).decode()
        req = ("GET %s HTTP/1.1\r\nHost: %s\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
               "Sec-WebSocket-Key: %s\r\nSec-WebSocket-Version: 13\r\n"
               "Origin: https://%s\r\nUser-Agent: %s\r\n\r\n") % (path, host, key, host, USER_AGENT)
        self.sock.sendall(req.encode())
        head = b""
        while b"\r\n\r\n" not in head:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise WSClosed("closed during handshake")
            head += chunk
            if len(head) > 65536:
                raise WSClosed("handshake too large")
        head, _, rest = head.partition(b"\r\n\r\n")
        self.buf = rest
        lines = head.decode("latin-1").split("\r\n")
        if " 101 " not in lines[0] + " ":
            raise WSClosed("handshake refused: " + lines[0][:80])
        hdrs = {}
        for ln in lines[1:]:
            k, _, v = ln.partition(":")
            hdrs[k.strip().lower()] = v.strip()
        want = base64.b64encode(hashlib.sha1((key + self.GUID).encode()).digest()).decode()
        if hdrs.get("sec-websocket-accept") != want:
            raise WSClosed("bad handshake accept")

    def _exact(self, n):
        while len(self.buf) < n:
            chunk = self.sock.recv(max(4096, n - len(self.buf)))
            if not chunk:
                raise WSClosed("connection closed")
            self.buf += chunk
        out, self.buf = self.buf[:n], self.buf[n:]
        return out

    def _frame(self, op, data):
        hdr = bytearray([0x80 | op])
        n = len(data)
        if n < 126:
            hdr.append(0x80 | n)
        elif n < 65536:
            hdr.append(0x80 | 126)
            hdr += n.to_bytes(2, "big")
        else:
            hdr.append(0x80 | 127)
            hdr += n.to_bytes(8, "big")
        mask = os.urandom(4)
        hdr += mask
        body = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
        with self.send_lock:
            self.sock.sendall(bytes(hdr) + body)

    def send_text(self, text):
        self._frame(0x1, text.encode("utf-8"))

    def recv_text(self):
        return self.recv_message()[1].decode("utf-8", "replace")

    def recv_message(self):
        parts = []
        first = None
        size = 0
        while True:
            b1, b2 = self._exact(2)
            fin, op = b1 & 0x80, b1 & 0x0F
            n = b2 & 0x7F
            if n == 126:
                n = int.from_bytes(self._exact(2), "big")
            elif n == 127:
                n = int.from_bytes(self._exact(8), "big")
            size += n
            if size > 8 * 1024 * 1024:
                raise WSClosed("message too large")
            mask = self._exact(4) if b2 & 0x80 else None
            data = self._exact(n)
            if mask:
                data = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
            if op == 0x9:
                self._frame(0xA, data)
                size -= n
                continue
            if op == 0xA:
                size -= n
                continue
            if op == 0x8:
                raise WSClosed("server closed")
            if op in (0x1, 0x2, 0x0):
                if first is None:
                    first = op
                parts.append(data)
                if fin:
                    return first, b"".join(parts)

    def abort(self):
        try:
            self.sock.shutdown(socket.SHUT_RDWR)
        except (OSError, AttributeError):
            pass

    def close(self):
        try:
            self._frame(0x8, b"")
        except Exception:
            pass
        try:
            self.sock.close()
        except Exception:
            pass


class Feed(threading.Thread):
    def __init__(self, nid, nd):
        super().__init__(daemon=True, name="feed-" + nid)
        self.nid = nid
        self.nd = nd
        self.stopping = threading.Event()
        self.fails = 0
        self.conn = None

    def stop(self):
        self.stopping.set()
        conn = self.conn
        if conn is not None:
            try:
                conn.abort() if hasattr(conn, "abort") else conn.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    def status(self, state, msg=""):
        if not self.stopping.is_set():
            HUB.set_status(self.nid, state, msg)

    def emit(self, row):
        if not self.stopping.is_set():
            HUB.ingest(self.nid, row)

    def emit_many(self, rows):
        if not self.stopping.is_set():
            HUB.ingest_many(self.nid, rows)

    def retry_wait(self):
        self.fails += 1
        self.stopping.wait(min(120, 10 * 2 ** min(6, max(0, self.fails - 1))))


def _int(v, default=0):
    try:
        return int(float(v))
    except Exception:
        return default


def _ct(p):
    ct = p.get("CallTypes")
    if isinstance(ct, list):
        return [str(x).lower() for x in ct]
    if isinstance(ct, str):
        return [ct.lower()]
    return []


def bm_row(p):
    ct = _ct(p)
    if any(k in t for t in ct for k in ("data", "text", "sms", "message")):
        return None
    if ct and "group" not in ct:
        return None
    if not ct and _int(p.get("DataCount")) > 0:
        return None
    sid = p.get("SourceID")
    tg = p.get("DestinationID")
    if tg in (None, "") or not _int(tg):
        return None
    start = _int(p.get("Start")) or int(time.time())
    stop = _int(p.get("Stop"))
    call = str(p.get("SourceCall") or "").strip()
    if not call and p.get("TalkerAlias"):
        call = (str(p["TalkerAlias"]).split() or [""])[0]
    if not call:
        call = str(sid or "?")
    live = not stop and p.get("Event") != "Session-Stop"
    return {
        "k": "%s:%s:%s" % (sid, tg, start),
        "t": start,
        "call": call.upper()[:16],
        "name": str(p.get("SourceName") or "").strip()[:40],
        "id": _int(sid) or None,
        "tg": str(_int(tg)),
        "tgname": str(p.get("DestinationName") or "").strip()[:60],
        "dur": (stop - start) if stop and stop >= start else None,
        "via": str(p.get("LinkCall") or p.get("LinkName") or "").strip()[:24],
        "live": bool(live),
    }


def decode_payload(msg):
    if isinstance(msg, (list, tuple)) and msg:
        msg = msg[0]
    payload = msg.get("payload", msg) if isinstance(msg, dict) else msg
    if isinstance(payload, (bytes, bytearray)):
        payload = payload.decode("utf-8", "replace")
    if isinstance(payload, str):
        payload = json.loads(payload)
    return payload if isinstance(payload, dict) else None


def _strip_tags(v):
    out, depth = [], 0
    for ch in str(v):
        if ch == "<":
            depth += 1
        elif ch == ">" and depth:
            depth -= 1
        elif not depth:
            out.append(ch)
    return "".join(out).strip()


def _first_digits(s):
    out = ""
    for ch in str(s):
        if ch.isdigit():
            out += ch
        elif out:
            break
    return out


def _pick(low, keys):
    for k in keys:
        v = low.get(k)
        if v not in (None, ""):
            return v
    return None


def parse_time(v, utc=True):
    if v in (None, "") or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)) or (isinstance(v, str) and v.strip().replace(".", "", 1).isdigit()):
        x = float(v)
        if x > 1e12:
            x /= 1000.0
        return int(x) if 1e9 <= x <= 4e9 else None
    s = _strip_tags(v).replace("/", "-").strip()
    hm = s.split(":")
    if 2 <= len(hm) <= 3 and all(x.isdigit() and len(x) <= 2 for x in hm):
        h, m = int(hm[0]), int(hm[1])
        sec = int(hm[2]) if len(hm) == 3 else 0
        if h > 23 or m > 59 or sec > 59:
            return None
        now = _dt.datetime.now(_dt.timezone.utc if utc else None)
        d = now.replace(hour=h, minute=m, second=sec, microsecond=0)
        if d > now + _dt.timedelta(minutes=5):
            d -= _dt.timedelta(days=1)
        return int(d.timestamp())
    for cand in (s, s.replace(" ", "T", 1)):
        try:
            d = _dt.datetime.fromisoformat(cand.replace("Z", "+00:00"))
        except ValueError:
            continue
        if d.tzinfo is None:
            if not utc:
                return int(time.mktime(d.timetuple()))
            d = d.replace(tzinfo=_dt.timezone.utc)
        return int(d.timestamp())
    for fmt in ("%m-%d-%Y %H:%M:%S", "%m-%d-%Y %H:%M", "%d.%m.%Y %H:%M:%S", "%d.%m.%Y %H:%M"):
        try:
            d = _dt.datetime.strptime(s, fmt)
        except ValueError:
            continue
        if utc:
            return int(d.replace(tzinfo=_dt.timezone.utc).timestamp())
        return int(time.mktime(d.timetuple()))
    return None


def generic_row(rec, utc=True):
    if not isinstance(rec, dict):
        return None
    low = {str(k).lower(): v for k, v in rec.items()}
    call = _pick(low, CALL_KEYS)
    tg = _pick(low, TG_KEYS)
    if call is None or tg is None:
        return None
    words = _strip_tags(call).split()
    call = words[0].upper()[:16] if words else ""
    tg = _strip_tags(tg)
    run = _first_digits(tg)
    tg_rest = ""
    if run:
        if tg.strip().startswith(run):
            tg_rest = tg.strip()[len(run):].strip(" #:-")
        tg = run
    if not call or not tg:
        return None
    t = parse_time(_pick(low, TIME_KEYS), utc) or int(time.time())
    dur = _pick(low, DUR_KEYS)
    if isinstance(dur, str):
        dur = dur.strip().rstrip("sS").strip()
    dur = _int(dur, None) if dur not in (None, "") else None
    if dur is not None and not 0 <= dur <= 86400:
        dur = None
    stop = parse_time(_pick(low, STOP_KEYS), utc)
    if dur is None and stop and stop >= t:
        dur = stop - t
    rid = _first_digits(_strip_tags(_pick(low, ID_KEYS) or ""))
    return {
        "k": "%s:%s:%s" % (rid or call, tg, t),
        "t": t,
        "call": call,
        "name": _strip_tags(_pick(low, NAME_KEYS) or "")[:40],
        "id": _int(rid) or None,
        "tg": tg[:12],
        "tgname": (_strip_tags(_pick(low, TGNAME_KEYS) or "") or tg_rest)[:60],
        "dur": dur,
        "via": _strip_tags(_pick(low, VIA_KEYS) or "")[:24],
        "live": False,
    }


class SocketIOFeed(Feed):
    EIO = 4

    def ws_url(self):
        base = self.nd.get("url", "").rstrip("/")
        u = urllib.parse.urlsplit(base)
        scheme = "wss" if u.scheme in ("https", "wss") else "ws"
        path = (self.nd.get("path") or "/socket.io").rstrip("/") + "/"
        return "%s://%s%s?EIO=%d&transport=websocket" % (scheme, u.netloc, path, self.EIO)

    def rooms(self):
        if self.nd.get("type") != "bm":
            return [x.strip() for x in str(self.nd.get("join") or "").split(",") if x.strip()]
        tgs = [t for t in split_list(self.nd.get("tgs")) if t.isdigit()]
        if tgs:
            return ["dst_" + t for t in tgs]
        return [self.nd.get("join") or "everything"]

    def to_row(self, p):
        if self.nd.get("type") == "bm" or "DestinationID" in p:
            return bm_row(p)
        return generic_row(p, self.nd.get("utc", True))

    def run(self):
        if not self.nd.get("url"):
            self.status("setup", "Feed address needed - set it in Settings")
            return
        while not self.stopping.is_set():
            ws = None
            try:
                self.status("connecting", "Connecting")
                ws = WSClient(self.ws_url(), timeout=20)
                self.conn = ws
                ws.connect()
                opened = ws.recv_text()
                if not opened.startswith("0"):
                    raise WSClosed("unexpected open packet")
                info = json.loads(opened[1:] or "{}")
                ping_every = (_int(info.get("pingInterval"), 25000) + _int(info.get("pingTimeout"), 20000)) / 1000.0
                ws.sock.settimeout(ping_every + 10)
                self.opened(ws, info)
                self.session(ws)
            except Exception as e:
                if self.stopping.is_set():
                    break
                self.status("error", "Retrying: " + friendly(e))
                log("%s: %s", self.nid, e)
            finally:
                self.conn = None
                if ws:
                    ws.close()
            if not self.stopping.is_set():
                self.retry_wait()

    def opened(self, ws, info):
        ws.send_text("40")

    def session(self, ws):
        history = []
        in_history = False
        while not self.stopping.is_set():
            msg = ws.recv_text()
            if msg == "2":
                ws.send_text("3")
                continue
            if msg.startswith("40"):
                self.fails = 0
                self.status("live", "Live")
                for room in self.rooms():
                    ws.send_text("42" + json.dumps(["join", room]))
                amount = _int(self.nd.get("history"), 0) if self.nd.get("type") == "bm" else 0
                if amount > 0:
                    in_history = True
                    ws.send_text("42" + json.dumps(["searchHouse", {"query": None, "amount": min(amount, 500)}]))
                continue
            if msg.startswith("41"):
                raise WSClosed("server disconnected")
            if msg.startswith("44"):
                raise WSClosed("server refused: " + msg[2:120])
            if not msg.startswith("42"):
                continue
            try:
                ev = json.loads(msg[2:])
            except ValueError:
                continue
            if not isinstance(ev, list) or not ev:
                continue
            name, data = ev[0], (ev[1] if len(ev) > 1 else None)
            if name == "searchHouseComplete":
                self.emit_many([r for r in (bm_row(p) for p in history) if r])
                history = []
                in_history = False
                continue
            if name != (self.nd.get("event") or "mqtt"):
                continue
            try:
                p = decode_payload(data)
            except Exception:
                continue
            if not p:
                continue
            if isinstance(data, dict) and data.get("topic") == "LH-Startup":
                if in_history and len(history) < 600:
                    history.append(p)
                continue
            row = self.to_row(p)
            if row:
                self.emit(row)


def no_unknown(name):
    return "" if name.lower() == "unknown" else name


def tgif_row(p, now=None):
    if not isinstance(p, dict):
        return None
    tg = _int(p.get("talkgroup"))
    sid = _int(p.get("streamid"), -1)
    if tg <= 0 or sid < 0:
        return None
    rid = _int(p.get("radio_id")) or None
    call = " ".join(str(p.get("callsign") or "").split()).upper()[:16] or str(rid or "?")
    t = parse_time(p.get("timestamp"), True) or int(now or time.time())
    return {
        "k": "tgif:%d:%s:%d" % (sid, rid or call, t),
        "t": t,
        "call": call,
        "name": no_unknown(" ".join(str(p.get("shortname") or p.get("name") or "").split()))[:40],
        "id": rid,
        "tg": str(tg),
        "tgname": " ".join(str(p.get("talkgroup_name") or "").split())[:60],
        "dur": None,
        "via": " ".join(str(p.get("rptcallsign") or "").split()).upper()[:24],
        "live": True,
    }


class TgifFeed(SocketIOFeed):
    EIO = 3
    MAX_STREAMS = 200

    def opened(self, ws, info):
        every = max(5.0, _int(info.get("pingInterval"), 25000) / 1000.0)
        threading.Thread(target=self.pinger, args=(ws, every), daemon=True, name="ping-" + self.nid).start()

    def pinger(self, ws, every):
        while not self.stopping.wait(every):
            if self.conn is not ws:
                return
            try:
                ws.send_text("2")
            except Exception:
                ws.abort()
                return

    def end_stream(self, sid, t):
        row = self.streams.pop(sid, None)
        if row is None:
            return
        row = dict(row)
        row["live"] = False
        row["dur"] = max(0, min(86400, t - row["t"]))
        self.emit(row)

    def on_record(self, p):
        if not isinstance(p, dict):
            return
        sid = _int(p.get("streamid"), -1)
        if sid < 0:
            return
        if _int(p.get("repeater_id")) == 0:
            self.end_stream(sid, parse_time(p.get("timestamp"), True) or int(time.time()))
            return
        row = tgif_row(p)
        if row is None:
            return
        cur = self.streams.get(sid)
        if cur is not None and (cur["id"], cur["call"]) != (row["id"], row["call"]):
            self.end_stream(sid, row["t"])
            cur = None
        if cur is None:
            if abs(row["t"] - time.time()) > 600:
                row["t"] = int(time.time())
                row["k"] = row["k"].rsplit(":", 1)[0] + ":%d" % row["t"]
            self.streams[sid] = row
            while len(self.streams) > self.MAX_STREAMS:
                self.streams.pop(next(iter(self.streams)))
        else:
            row["t"], row["k"] = cur["t"], cur["k"]
        self.emit(dict(row))

    def session(self, ws):
        self.streams = OrderedDict()
        while not self.stopping.is_set():
            msg = ws.recv_text()
            if msg == "2":
                ws.send_text("3")
                continue
            if msg.startswith("40"):
                self.status("connecting", "Signing in")
                ws.send_text("42" + json.dumps(["handshake", ""]))
                continue
            if msg.startswith("41"):
                raise WSClosed("server disconnected")
            if msg.startswith("44"):
                raise WSClosed("server refused: " + msg[2:120])
            if not msg.startswith("42"):
                continue
            try:
                ev = json.loads(msg[2:])
            except ValueError:
                continue
            if not isinstance(ev, list) or not ev:
                continue
            name, data = ev[0], (ev[1] if len(ev) > 1 else None)
            if name == "status":
                if data != 200:
                    raise WSClosed("TGIF did not let us in (status %s)" % str(data)[:20])
                self.fails = 0
                self.status("live", "Live")
                if _int(self.nd.get("history"), 10) > 0:
                    ws.send_text("42" + json.dumps(["cli-state", {"scope": "*", "page": "lastheard",
                                                                  "action": "lh-backlog"}]))
            elif name == "lastheard_backlog" and isinstance(data, list):
                amount = max(0, min(500, _int(self.nd.get("history"), 10)))
                rows = []
                for p in data[-amount:] if amount else []:
                    if isinstance(p, dict) and _int(p.get("repeater_id")) != 0:
                        r = tgif_row(p)
                        if r:
                            r["live"] = False
                            rows.append(r)
                self.emit_many(rows)
            elif name == "lastheard":
                self.on_record(data)


class _Tables(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tables, self.row, self.cell, self.depth = [], None, None, 0

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            self.depth += 1
            if self.depth == 1 and len(self.tables) < 50:
                self.tables.append([])
        elif self.depth == 1 and tag == "tr":
            self._end_row()
            self.row = []
        elif self.depth == 1 and tag in ("td", "th") and self.row is not None:
            self._end_cell()
            self.cell = []
        elif tag == "br" and self.cell is not None:
            self.cell.append(" ")

    def _end_cell(self):
        if self.cell is not None and self.row is not None:
            self.row.append(" ".join("".join(self.cell).split()))
        self.cell = None

    def _end_row(self):
        self._end_cell()
        if self.row and self.tables and len(self.tables[-1]) < 2000:
            self.tables[-1].append(self.row)
        self.row = None

    def handle_endtag(self, tag):
        if tag == "table":
            if self.depth == 1:
                self._end_row()
            self.depth = max(0, self.depth - 1)
        elif self.depth == 1 and tag in ("td", "th"):
            self._end_cell()
        elif self.depth == 1 and tag == "tr":
            self._end_row()

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)


def head_field(h):
    h = " ".join(h.lower().replace("#", " ").split())
    for words, field in HEAD_MAP:
        for w in words:
            if h == w or h.startswith(w + " ") or h.startswith(w + "(") or (len(w) > 4 and w in h):
                return field
    return None


def parse_html(p, html):
    try:
        p.feed(html)
        p.close()
    except Exception as e:
        what = "%s: %s" % (type(e).__name__, str(e)[:120])
        if what not in _HTML_TROUBLE and len(_HTML_TROUBLE) < 20:
            _HTML_TROUBLE.add(what)
            log("A dashboard page could not be read to the end (%s)", what)
    return p


def table_records(html):
    for tbl in parse_html(_Tables(), html).tables:
        if len(tbl) < 2:
            continue
        for hi in range(min(3, len(tbl))):
            fields = [head_field(h) for h in tbl[hi]]
            if "callsign" in fields and "talkgroup" in fields:
                recs = []
                for row in tbl[hi + 1:]:
                    rec = {}
                    for f, v in zip(fields, row):
                        if f and v and f not in rec:
                            rec[f] = v
                    tm = rec.get("time", "")
                    if rec.get("date") and ":" in tm and not any(c in tm for c in "-./"):
                        rec["time"] = rec["date"] + " " + tm
                    recs.append(rec)
                return recs
    return None


class HtmlTableFeed(Feed):
    def run(self):
        url = self.nd.get("url") or ""
        if not url:
            self.status("setup", "Feed address needed - set it in Settings")
            return
        every = pace(self.nd, max(HTML_MIN_EVERY, _int(self.nd.get("poll"), 15)), "timer")
        utc = self.nd.get("utc", True)
        while not self.stopping.is_set():
            try:
                recs = table_records(http_get_text(url, "text/html", 15))
                if recs is None:
                    self.status("error", "Page read, but it has no Callsign / Talkgroup table "
                                "(the site may build it in the browser) - try another address")
                else:
                    self.status("live", "Live (every %ds)" % every)
                    self.emit_many([r for r in (generic_row(x, utc) for x in recs) if r])
                    self.fails = 0
            except Exception as e:
                self.status("error", "Retrying: " + friendly(e))
                log("%s: %s", self.nid, e)
                self.retry_wait()
                continue
            self.stopping.wait(every)


class _Rows(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rows, self.text, self.stack = [], [], []

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.stack.append([None, []])
        elif tag in ("td", "th") and self.stack:
            self._end_cell()
            self.stack[-1][0] = []
        else:
            self.handle_data(" ")

    def _end_cell(self):
        top = self.stack[-1]
        if top[0] is not None:
            top[1].append(" ".join("".join(top[0]).split()))
            top[0] = None

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self.stack:
            self._end_cell()
        elif tag == "tr" and self.stack:
            self._end_cell()
            cells = self.stack.pop()[1]
            if cells and len(self.rows) < 2000:
                self.rows.append(cells)
        else:
            self.handle_data(" ")

    def handle_data(self, data):
        self.text.append(data)
        for top in self.stack:
            if top[0] is not None:
                top[0].append(data)


def fdmr_parse(html):
    p = parse_html(_Rows(), html[:4 * 1024 * 1024])
    return p.rows, " ".join(" ".join(p.text).split())


def _is_date(s):
    return len(s) == 10 and s[4] == "-" and s[7] == "-" and s.replace("-", "").isdigit()


def _is_clock(s):
    hm = s.split(":")
    return len(hm) == 3 and all(len(x) == 2 and x.isdigit() for x in hm)


def fdmr_rows(cells_list):
    out = []
    for c in cells_list:
        if len(c) < 6 or not _is_date(c[0]) or not _is_clock(c[1]):
            continue
        words = c[2].replace("(", " ").replace(")", " ").split()
        if not words:
            continue
        call = words[0].upper()[:16]
        rid = next((w for w in words[1:] if w.isdigit()), "") or (call if call.isdigit() else "")
        tg = _first_digits(c[4])
        if not tg:
            continue
        tx = c[6] if len(c) > 6 else ""
        if tx.upper().startswith("DATA"):
            continue
        try:
            naive = _dt.datetime.strptime(c[0] + " " + c[1], "%Y-%m-%d %H:%M:%S")
        except ValueError:
            continue
        out.append({"naive": naive, "call": call, "id": _int(rid) or None, "name": c[3][:40],
                    "tg": tg[:12], "tgname": c[5][:60], "dur": _int(tx, None) if tx.isdigit() else None})
    return out


def fdmr_active(text):
    out = {}
    words = text.split()
    for i, w in enumerate(words):
        call = tg = None
        if w == "RX" and i + 4 < len(words) and words[i + 1] == "|" and words[i + 3] == "TG":
            call, tg = words[i + 2], words[i + 4]
        elif w == ">>" and i >= 3 and i + 2 < len(words) and words[i - 2] == ":" and words[i + 1] == "TG":
            call, tg = words[i - 1], words[i + 2]
        tg = _first_digits(tg or "")
        if call and tg and len(out) < 100:
            out[call.upper()[:16]] = tg[:12]
    return out


def fdmr_log_line(line):
    m = FDMR_LOG_RE.match(line or "")
    if not m:
        return None
    h, mi, se = int(m.group(1)), int(m.group(2)), int(m.group(3))
    if h > 23 or mi > 59 or se > 59:
        return None
    words = (m.group(8) or "").split()
    call = words[0].upper()[:16] if words else ""
    sub = m.group(7)
    sm = re.search(r"\bSYS:\s*(\S+)", line)
    return {"sys": sm.group(1)[:32] if sm else "", "sec": h * 3600 + mi * 60 + se, "start": m.group(4) == "START", "tg": m.group(5)[:12],
            "tgname": " ".join((m.group(6) or "").split())[:60], "sub": sub[:12], "call": call or sub[:12],
            "name": " ".join((m.group(9) or "").split())[:40],
            "dur": int(m.group(10)) if m.group(10) else None}


def fdmr_inflate(data):
    d = zlib.decompressobj()
    out = d.decompress(data, FDMR_INFLATE_MAX)
    if d.unconsumed_tail:
        raise ValueError("compressed message too large")
    return out.decode("utf-8", "replace")


def fdmr_ws_urls(nd):
    page = nd.get("url") or ""
    u = urllib.parse.urlsplit(page)
    if not u.hostname:
        return []
    secure = u.scheme in ("https", "wss")
    ws = "wss" if secure else "ws"
    host = u.hostname if ":" not in u.hostname else "[%s]" % u.hostname
    if u.path in ("/ws", "/wss", "/wss/"):
        hp = host + (":%d" % u.port if u.port else "")
        return ["%s://%s%s" % (ws, hp, u.path + ("?z=1" if u.path == "/ws" else ""))]
    if u.port and u.port not in (80, 443):
        return ["%s://%s:%d/" % (ws, host, u.port)]
    proxied = "%s://%s/wss/" % (ws, host)
    direct = "%s://%s:9000/" % (ws, host)
    return [proxied, direct] if secure else [direct, proxied]


def zone_of(name):
    try:
        import zoneinfo
        return zoneinfo.ZoneInfo(str(name or "UTC"))
    except Exception:
        return None


class FdmrFeed(Feed):
    SAME_SEC = 90
    QUIET_SEC = 180
    STALE_SEC = 300
    DUP_SEC = 5
    SUBSCRIBE = "conf,log"

    def offset_of(self, naive):
        tz = zone_of(self.nd.get("tz")) if self.nd.get("tz") else None
        if tz is not None:
            return int(naive.replace(tzinfo=tz).utcoffset().total_seconds())
        return self.offset

    def learn(self, naive, now):
        off = round((naive.replace(tzinfo=_dt.timezone.utc).timestamp() - now) / 900.0) * 900
        if abs(off) <= 14 * 3600:
            self.offset = int(off)

    def stamp(self, r):
        return int(r["naive"].replace(tzinfo=_dt.timezone.utc).timestamp()) - self.offset_of(r["naive"])

    def take_rows(self, rows, now):
        fresh = [r for r in rows if (r["call"], r["tg"], r["naive"]) not in self.seen]
        if not fresh:
            return
        newest = max(fresh, key=lambda r: r["naive"])
        if not self.nd.get("tz") and (self.offset is None or not self.first):
            self.learn(newest["naive"], now)
        self.first = False
        if self.offset is None:
            self.offset = 0
        out = []
        for r in fresh:
            self.seen.add((r["call"], r["tg"], r["naive"]))
            t = self.stamp(r)
            if t > now + 600:
                continue
            row = {"k": "fdmr:%s:%s:%s" % (r["id"] or r["call"], r["tg"], r["naive"].strftime("%Y%m%d%H%M%S")),
                   "t": t, "call": r["call"], "name": r["name"], "id": r["id"], "tg": r["tg"],
                   "tgname": r["tgname"], "dur": r["dur"], "via": "", "live": False}
            for d in self.done:
                if d["call"] == r["call"] and d["tg"] == r["tg"] and \
                        d["t"] - self.SAME_SEC <= t <= d["t"] + (d.get("dur") or 0) + self.SAME_SEC:
                    row.update(k=d["k"], t=d["t"])
                    break
            out.append(row)
        if len(self.seen) > 4000:
            self.seen = set(list(self.seen)[-2000:])
        self.emit_many(out)

    def take_active(self, talk, now):
        for call, row in list(self.live.items()):
            if talk.get(call) == row["tg"]:
                continue
            row = dict(row, live=False, dur=max(1, int(now - row["t"])))
            self.emit(row)
            self.done.append(row)
            del self.live[call]
        for call, tg in talk.items():
            if call in self.live:
                continue
            row = {"k": "fdmr:live:%s:%s:%d" % (call, tg, int(now)), "t": int(now), "call": call,
                   "name": "", "id": _int(call) if call.isdigit() else None, "tg": tg,
                   "tgname": "", "dur": None, "via": "", "live": True}
            self.live[call] = row
            self.emit(row)
        del self.done[:-200]

    def end_live(self, now):
        for call, row in list(self.live.items()):
            self.emit(dict(row, live=False, dur=max(1, int(now - row["t"]))))
        self.live = {}
        for key, row in list(self.live_log.items()):
            self.emit(dict(row, live=False, dur=max(1, int(now - row["t"]))))
        self.live_log = {}

    def server_secs(self, now):
        tz = zone_of(self.nd.get("tz")) if self.nd.get("tz") else None
        if tz is not None:
            off = int(_dt.datetime.fromtimestamp(now, tz).utcoffset().total_seconds())
        else:
            off = self.offset or 0
        return int(now + off) % 86400

    def log_time(self, sec, now):
        if not self.nd.get("tz") and self.offset is None:
            utc_sec = int(now) % 86400
            diff = (sec - utc_sec + 43200) % 86400 - 43200
            off = int(round(diff / 900.0) * 900)
            self.offset = off if abs(off) <= 14 * 3600 else 0
        age = (self.server_secs(now) - sec) % 86400
        if age > 86400 - 600:
            age = 0
        return int(now - age)

    def take_log(self, r, now):
        t = self.log_time(r["sec"], now)
        key = (r["sub"], r["tg"])
        self.got_log = True
        if r["start"]:
            if key in self.live_log:
                return
            row = {"k": "fdmr:%s:%s:%d" % (r["sub"], r["tg"], t), "t": t, "call": r["call"], "name": r["name"],
                   "id": _int(r["sub"]) or None, "tg": r["tg"], "tgname": r["tgname"], "dur": None,
                   "via": "", "live": True}
            self.live_log[key] = row
            self.live_sys[key] = r["sys"]
            self.emit(row)
            return
        if key in self.live_log and self.live_sys.get(key) != r["sys"]:
            return
        row = self.live_log.pop(key, None)
        self.live_sys.pop(key, None)
        dur = r["dur"]
        if row is None:
            start = t - (dur or 0)
            if self.seen_end(r, t):
                return
            row = {"k": "fdmr:%s:%s:%d" % (r["sub"], r["tg"], start), "t": start, "call": r["call"],
                   "name": r["name"], "id": _int(r["sub"]) or None, "tg": r["tg"], "tgname": r["tgname"],
                   "dur": None, "via": "", "live": False}
        row = dict(row, live=False, dur=dur if dur else max(1, t - row["t"]))
        if not row.get("tgname"):
            row["tgname"] = r["tgname"]
        self.emit(row)
        self.done.append(row)
        del self.done[:-200]

    def seen_end(self, r, t):
        sub = _int(r["sub"])
        return any(d["id"] == sub and d["tg"] == r["tg"] and abs(d["t"] + (d.get("dur") or 0) - t) <= self.DUP_SEC
                   for d in self.done[-50:])

    def end_stale(self, now):
        for key, row in list(self.live_log.items()):
            if now - row["t"] > self.STALE_SEC:
                del self.live_log[key]
                self.emit(dict(row, live=False, dur=max(1, int(now - row["t"]))))

    def handle(self, msg, now):
        op, body = msg[:1], msg[1:]
        if op == "v":
            return True
        if op == "l":
            for line in body[:1024 * 1024].splitlines():
                r = fdmr_log_line(line)
                if r and r["tg"] and r["sub"]:
                    self.take_log(r, now)
            self.end_stale(now)
            return True
        if op not in ("i", "3", "4", "h") or "<" not in body:
            return False
        if op == "3":
            text = " ".join(" ".join(x.split(">", 1)[-1] for x in body[:1024 * 1024].split("<")).split())
            if text != self.last_active:
                self.last_active = text
                self.take_active(fdmr_active(text), now)
            return True
        cells, text = fdmr_parse(body)
        if op == "i":
            self.last_active = None
            self.take_active(fdmr_active(text), now)
        if op in ("i", "4", "h"):
            rows = fdmr_rows(cells)
            if rows:
                self.take_rows(rows, now)
        return True

    def run(self):
        urls = fdmr_ws_urls(self.nd)
        if not urls:
            self.status("setup", "Dashboard address needed - set it in Settings")
            return
        self.offset, self.seen, self.live, self.done, self.first = None, set(), {}, [], True
        self.last_active = None
        self.live_log, self.live_sys, self.got_log = {}, {}, False
        pick = 0
        while not self.stopping.is_set():
            ws = None
            worked = False
            url = urls[pick % len(urls)]
            try:
                self.status("connecting", "Connecting")
                ws = WSClient(url, timeout=20)
                self.conn = ws
                ws.connect()
                ws.sock.settimeout(self.QUIET_SEC)
                ws.send_text(self.SUBSCRIBE)
                got = False
                while not self.stopping.is_set():
                    op, data = ws.recv_message()
                    msg = fdmr_inflate(data) if op == 0x2 else data.decode("utf-8", "replace")
                    if self.handle(msg, time.time()) and not got:
                        got = worked = True
                        self.fails = 0
                        self.status("live", "Live")
            except Exception as e:
                if self.stopping.is_set():
                    break
                if not worked:
                    pick += 1
                self.status("error", "Retrying: " + friendly(e))
                log("%s: %s: %s", self.nid, url, e)
            finally:
                self.conn = None
                if ws:
                    ws.close()
                self.end_live(time.time())
            if not self.stopping.is_set():
                self.retry_wait()


def hu_records(text, tz, now=None):
    data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError("the reply is not a Ham United dashboard")
    rows_html = data.get("lastheard")
    if not isinstance(rows_html, str):
        raise ValueError("the reply has no lastheard rows")
    p = _Tables()
    try:
        p.feed("<table>" + rows_html[:2 * 1024 * 1024] + "</table>")
        p.close()
    except Exception:
        pass
    out = []
    now = now or time.time()
    for cells in (p.tables[0] if p.tables else []):
        if len(cells) < 6:
            continue
        date, tm, call, name, tg, tgname = cells[:6]
        tg = _first_digits(tg)
        call = (call.split() or [""])[0].upper()[:16]
        if not tg or not call:
            continue
        try:
            d = _dt.datetime.strptime(date.strip() + " " + tm.strip(), "%Y-%m-%d %H:%M:%S")
        except ValueError:
            continue
        if tz is not None:
            t = int(d.replace(tzinfo=tz).timestamp())
        else:
            t = int(time.mktime(d.timetuple()))
        if t > now + 600:
            continue
        row = {
            "k": "hu:%s:%s:%d" % (call, tg, t),
            "t": t,
            "call": call,
            "name": no_unknown(name.strip())[:40],
            "id": None,
            "tg": tg[:12],
            "tgname": tgname.strip()[:60],
            "dur": None,
            "via": "",
            "live": False,
        }
        out.append((row, (cells[6].strip().upper() if len(cells) > 6 else "")))
    rows, pending = [], {}
    for row, ev in sorted(out, key=lambda x: (x[0]["t"], x[1] != "TX")):
        pk = (row["call"], row["tg"])
        if ev == "TX":
            if pk in pending:
                rows.append(pending[pk])
            pending[pk] = row
        elif ev == "RX" and pk in pending and pending[pk]["t"] <= row["t"]:
            tx = pending.pop(pk)
            tx["dur"] = row["t"] - tx["t"]
            rows.append(tx)
        else:
            rows.append(row)
    for row in pending.values():
        if now - row["t"] <= HU_LIVE_SEC:
            row["live"] = True
        rows.append(row)
    rows.sort(key=lambda r: -r["t"])
    return rows


class HamUnitedFeed(Feed):
    def run(self):
        url = self.nd.get("url") or ""
        if not url:
            self.status("setup", "Feed address needed - set it in Settings")
            return
        every = pace(self.nd, max(5, _int(self.nd.get("poll"), 10)), "timer")
        tz = zone_of(self.nd.get("tz") or "America/Chicago")
        note = "" if tz is not None else " - time zone not found, using this node's"
        while not self.stopping.is_set():
            try:
                rows = hu_records(http_get_text(url, "application/json", 15), tz)
                self.status("live", "Live (every %ds)%s" % (every, note))
                self.emit_many(rows)
                self.fails = 0
            except Exception as e:
                self.status("error", "Retrying: " + friendly(e))
                log("%s: %s", self.nid, e)
                self.retry_wait()
                continue
            self.stopping.wait(every)


def friendly(e):
    code = getattr(e, "code", None)
    if isinstance(code, int):
        return "The site answered %s%s" % (code, " (address not found)" if code == 404 else
                                          " (refused)" if code in (401, 403) else
                                          " (too many requests - slow down)" if code == 429 else "")
    t = str(e)
    low = t.lower()
    if "refused" in low:
        return "Can't reach the feed address (connection refused)"
    if "timed out" in low or "timeout" in low:
        return "No answer from the feed address"
    if "name or service" in low or "nodename" in low or "getaddrinfo" in low or "name resolution" in low:
        return "Unknown host name in the feed address"
    if "certificate" in low:
        return "The site's certificate is not valid"
    if "expecting value" in low or "json" in low:
        return "The reply is not JSON - check the address or feed type"
    return t[:120]


def _srv_host(address):
    a = str(address or "").strip().lower()
    if a.startswith("["):
        return a[1:].split("]", 1)[0]
    return a.rsplit(":", 1)[0] if a.count(":") == 1 else a


def net_group(srv):
    text = (srv.get("name", "") + " " + srv.get("address", "")).lower()
    for gid, label, words, _url in KNOWN_NETS:
        if any(w in text for w in words):
            return gid, label
    h = _srv_host(srv.get("address"))
    try:
        ipaddress.ip_address(h)
        h = ""
    except ValueError:
        pass
    if h and "." in h:
        base = ".".join(h.split(".")[-2:])
        gid = "".join(ch for ch in base.split(".")[0] if ch.isalnum())[:16]
        if gid:
            return gid, srv.get("name") or base
    gid = "".join(ch for ch in srv.get("name", "").lower() if ch.isalnum())[:16]
    return (gid or "dmr"), srv.get("name") or "DMR"


def group_feed(g):
    typ, url = GROUP_FEEDS.get(g["id"], ("", ""))
    if "%s" in url:
        host = next((h for h in (_srv_host(x.get("address")) for x in g.get("servers", []))
                     if h and "." in h and all(ch.isalnum() or ch in ".-" for ch in h)), "")
        url = url % host if host else ""
    return (typ, url) if url else None


def nc_network(g, base):
    nd = _deepcopy(base)
    nd.update({"name": g["label"][:24], "enabled": True, "auto": True, "nc_group": g["id"],
               "nc_lists": ["NET_" + g["id"].upper()], "tgs": ""})
    if g["id"] != "brandmeister":
        nd.update({"type": "json", "url": "", "tg_names_url": ""})
        if g["id"] not in HU_WORDS:
            nd["tz"] = ""
        feed = group_feed(g)
        if feed:
            nd.update({"type": feed[0], "url": feed[1]})
    return nd


def start_feeds():
    with FEEDS_LOCK:
        with HUB.lock:
            s = HUB.settings
            wanted = [x for x in s["slots"] if x]
            for nid in s["networks"]:
                if nid not in wanted:
                    wanted.append(nid)
            wanted = list(OrderedDict.fromkeys(wanted))
            nets = {nid: dict(s["networks"].get(nid, {})) for nid in wanted}
            dem = HUB.demand()
        nets = {nid: CALLERS.feed(nid, nd, dem is None or nid in dem) for nid, nd in nets.items()}
        if dem is not None:
            dem = dem | CALLERS.nets()
        for nid in list(FEEDS):
            if nid not in wanted or FEEDS[nid].nd != nets.get(nid) or (dem is not None and nid not in dem):
                FEEDS.pop(nid).stop()
        for nid in wanted:
            nd = nets[nid]
            if nid in FEEDS:
                continue
            if not nd.get("enabled"):
                HUB.set_status(nid, "off", "Turned off in Settings")
                continue
            if dem is not None and nid not in dem:
                HUB.set_status(nid, "paused", "Paused - not on screen")
                continue
            cls = FEED_CLASSES.get(nd.get("type"))
            if not cls:
                HUB.set_status(nid, "setup", "Unknown feed type - pick one in Settings")
                continue
            f = cls(nid, dict(nd))
            FEEDS[nid] = f
            f.start()


def apply_settings(new):
    with HUB.lock:
        old = HUB.settings
        HUB.settings = new
        for nid, nd in new["networks"].items():
            od = old["networks"].get(nid, {})
            store = HUB.rows.get(nid)
            if any(od.get(k) != nd.get(k) for k in ("type", "url", "path", "event", "join", "node")):
                HUB.rows.pop(nid, None)
                HUB.last.pop(nid, None)
                HUB.active.drop(lambda n: n == nid)
                continue
            last = HUB.last.get(nid)
            if last and any(od.get(k) != nd.get(k) for k in ("tgs", "favs")):
                for k in [k for k, r in last.items() if not HUB._passes(nid, r)]:
                    del last[k]
            if store and any(od.get(k) != nd.get(k) for k in ("tgs", "favs", "keep")):
                for k in [k for k, r in store.items() if not HUB._passes(nid, r)]:
                    del store[k]
                keep = HUB._keep(nid)
                while len(store) > keep:
                    store.popitem(last=False)
        for nid in list(HUB.rows):
            if nid not in new["networks"]:
                HUB.rows.pop(nid, None)
        for nid in list(HUB.last):
            if nid not in new["networks"]:
                HUB.last.pop(nid, None)
        HUB.active.drop(lambda n: n not in new["networks"])
        for nid in list(HUB.air):
            nd, od = new["networks"].get(nid), old["networks"].get(nid, {})
            if not nd or not HUB.wants_air(nid) or any(od.get(k) != nd.get(k) for k in ("type", "url", "tgs")):
                HUB.air.pop(nid, None)
        for nid in list(HUB.status):
            if nid not in new["networks"]:
                HUB.status.pop(nid, None)
        for nid in new["networks"]:
            HUB.status.setdefault(nid, {"state": "off", "msg": "", "since": 0})
    start_feeds()
    HUB.broadcast({"e": "cfg"})


FEED_CLASSES = {"bm": SocketIOFeed, "html": HtmlTableFeed, "fdmr": FdmrFeed, "tgif": TgifFeed, "hu": HamUnitedFeed}
HEARD_LOCK = threading.Lock()
HEARD_ALL = {"until": -1e9}


def heard_net(net, nums, whole):
    gid, label = net_group(net)
    gid = "hamsunited" if gid == "hamunited" else gid
    if gid in DEFAULT_NETWORKS:
        nd = _deepcopy(DEFAULT_NETWORKS[gid])
    else:
        nd = nc_network({"id": gid, "label": label, "servers": [net]}, DEFAULT_NETWORKS["hamsunited"])
        nd["tz"] = ""
    nd.update(name=net["name"], favs=[{"num": num} for num in nums], tgs="" if whole else ", ".join(nums),
              enabled=bool(nd["url"]) and (whole or bool(nums)), history=100, keep=50)
    return nd


def heard_settings(settings, whole):
    tune = tune_now(settings)
    mine = [(fav["net"], fav["num"]) for fav in settings["favs"]] + [(tune["net"], tune["tg"])]
    nets = {}
    for group in by_server(net for net in settings["nets"] if net["on"] and not bridge_of(net)):
        names = [net["name"] for net in group]
        nums = OrderedDict.fromkeys(num for name, num in mine if name in names and num.isdigit() and num != OFF_TG)
        nets[names[0]] = heard_net(group[0], list(nums), whole)
    return {"slots": [], "networks": nets, "active": {"all": whole}}


def heard_step():
    with HEARD_LOCK:
        new = heard_settings(settings_now(), time.monotonic() < HEARD_ALL["until"])
        if new != HUB.settings:
            apply_settings(new)
        elif bool(FEEDS) != CALLERS.on():
            start_feeds()


def heard_loop():
    while True:
        CALLERS.asked.wait()
        CALLERS.asked.clear()
        try:
            while CALLERS.on():
                time.sleep(5)
                HUB.sweep_live()
            heard_step()
            HUB.active.sweep(time.time() + 2 * LIVE_SWEEP_SEC)
        except Exception as exc:
            log_event("Last heard: %s: %s" % (type(exc).__name__, exc), "err")


HEARD_TONES = {"live": "ok", "error": "bad"}


def heard_nets():
    with HUB.lock:
        rows = [(nid, nd, dict(HUB.status.get(nid) or {"state": "", "msg": ""})) for nid, nd in HUB.settings["networks"].items()]
    shown = []
    for nid, nd, now in rows:
        state, text = HEARD_TONES.get(now["state"], "wait"), now["msg"]
        if not nd["url"]:
            state, text = "off", "This network has no public list this page can read."
        elif not nd["enabled"]:
            state, text = "off", "None of its talkgroups are in your favorites."
        shown.append({"name": nid, "tone": state, "text": text or "Connecting"})
    return shown


def heard_on(settings, nid, tg):
    group = next((group for group in by_server(net for net in settings["nets"] if net["on"]) if group[0]["name"] == nid), [])
    ready = [net["name"] for net in group if net["password"]]
    label = {fav["net"]: fav["label"] for fav in settings["favs"] if fav["num"] == tg and fav["net"] in ready}
    net = next((name for name in ready if name in label), ready[0] if ready else nid)
    return {"net": net, "name": label.get(net, ""), "can": bool(ready)}


def heard_view(whole):
    if whole:
        HEARD_ALL["until"] = time.monotonic() + CALLERS_ASK_SEC
    CALLERS.ask([])
    heard_step()
    settings = settings_now()
    with HUB.lock:
        rows = [(item["n"], item["r"]) for item in HUB.active.list() if whole or HUB._passes(item["n"], item["r"])][:HEARD_SHOWN]
    out = []
    for nid, r in rows:
        on, known = heard_on(settings, nid, r["tg"]), ids_who(r["call"])
        out.append({"net": on["net"], "at": r["t"], "from": known[0] if known else r["call"], "who": r.get("name") or (known[1] if known else ""), "tg": r["tg"], "secs": r.get("dur"), "live": bool(r.get("live")),
                    "name": on["name"] or r.get("tgname") or "", "can": on["can"]})
    return {"ok": True, "nets": heard_nets(), "rows": out}


_page_cache = {}
_TLS_NOTE = ""


def _csp(nonce):
    return ("default-src 'self'; script-src 'nonce-" + nonce + "'; style-src 'unsafe-inline'; "
            "img-src 'self' data:; font-src data:; connect-src 'self'; frame-ancestors 'none'; "
            "base-uri 'none'; object-src 'none'; form-action 'self'")


def render_page(nonce):
    html = _page_cache.get("html")
    if html is None:
        html = PAGE.replace("__FONTS__", _FONTS).replace("__VERSION__", VERSION).replace("__TLS_NOTE__", _TLS_NOTE)
        html = login_ui_inject(html, "pw", "__NONCE__")
        html = login_focus_inject(html, "pw", "__NONCE__")
        _page_cache["html"] = html
    return html.replace("__NONCE__", nonce).encode("utf-8")


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    request_queue_size = 32
    ssl_ctx = None

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self._lock = threading.Lock()
        self._total = 0
        self._per_ip = {}

    def process_request(self, request, client_address):
        ip = client_address[0]
        with self._lock:
            if self._total >= MAX_CONN_GLOBAL or self._per_ip.get(ip, 0) >= MAX_CONN_PER_IP:
                self.shutdown_request(request)
                return
            self._total += 1
            self._per_ip[ip] = self._per_ip.get(ip, 0) + 1
        try:
            super().process_request(request, client_address)
        except BaseException:
            self._release(ip)
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._release(client_address[0])

    def finish_request(self, request, client_address):
        tls_finish_request(self, request, client_address, self.server_address[1])

    def _release(self, ip):
        with self._lock:
            self._total = max(0, self._total - 1)
            n = self._per_ip.get(ip, 0) - 1
            if n > 0:
                self._per_ip[ip] = n
            else:
                self._per_ip.pop(ip, None)

    def handle_error(self, request, client_address):
        exc = sys.exc_info()[1]
        if isinstance(exc, (BrokenPipeError, ConnectionResetError, socket.timeout, ssl.SSLError)):
            return
        log_event("Request error from %s: %s" % (client_address[0] if client_address else "?", exc), "warn")


LIBRARY_DIR = os.environ.get("INSTMON_LIBRARY_DIR", "/var/lib/asl_dvs/instmon/library")
SUITE_DIR = os.environ.get("INSTMON_CONFIG_DIR", "/etc/asl_dvs")
MONITOR_UNIT = "instmon.service"
TOOL = "dmrgate"
TOOL_LINE = 'SERVICE_NAME = "dmrgate.service"'
LIB_SUBDIRS = {TOOL: os.path.join(LIBRARY_DIR, TOOL)}
ALLOWED_EXT = {TOOL: (".py",)}
HOME_SCAN_PATTERN_MAP = [(TOOL, ["dmrgate*.py"])]
_NAME_GLOB_ALIASES = {}
GH_CATEGORIES = (TOOL,)
COMP = {"name": APP_NAME, "category": TOOL, "install_link": INSTALL_BIN_PATH}
MAX_UPLOAD_BYTES = 5 * 1024 * 1024
GITHUB_FILE_MAX_BYTES = MAX_UPLOAD_BYTES
GITHUB_REPO =os .environ .get ("INSTMON_GITHUB_REPO","kd8pgk/ASL-DVS").strip ("/")
GITHUB_BRANCH =os .environ .get ("INSTMON_GITHUB_BRANCH","main")
GITHUB_RAW_BASE =f"https://raw.githubusercontent.com/{GITHUB_REPO }/{GITHUB_BRANCH }"
GITHUB_API_LIST_URL =(f"https://api.github.com/repos/{GITHUB_REPO }/contents"
f"?ref={urllib .parse .quote (GITHUB_BRANCH ,safe ='')}")
GITHUB_STABLE_URL =GITHUB_RAW_BASE +"/channels/stable.json"
GITHUB_TIMEOUT_SEC =int (os .environ .get ("INSTMON_GITHUB_TIMEOUT_SEC","30"))
GITHUB_RETRIES = max(0, int(os.environ.get("INSTMON_GITHUB_RETRIES", "2")))
GITHUB_MIN_BPS = max(50, int(os.environ.get("INSTMON_GITHUB_MIN_BPS", "300")))
GITHUB_MAX_DOWNLOAD_SLOW_SEC = int(os.environ.get("INSTMON_GITHUB_MAX_DOWNLOAD_SLOW_SEC", "14400"))
GITHUB_SLOW_BPS = int(os.environ.get("INSTMON_GITHUB_SLOW_KBPS", "30")) * 1024
GITHUB_HEAD_STEPS = (4096, 65536)
GITHUB_TIMEOUT_MAX_SEC = 120
GITHUB_MAX_STALLED_FILES = 3
GITHUB_MAX_DOWNLOAD_SEC = int(os.environ.get("INSTMON_GITHUB_MAX_DOWNLOAD_SEC", "1800"))
GITHUB_LIST_MAX_BYTES =1024 *1024
GITHUB_MAX_ENTRIES =1000
GITHUB_MAX_REDIRECTS = 5
GITHUB_REDIRECT_CODES = (301, 302, 303, 307, 308)
PARTIAL_KEEP_SEC = 7 * 24 * 3600
GH_FRESH_SEC =int (os .environ .get ("INSTMON_GH_FRESH_SEC","600"))
_GH_REPO_RE =re .compile (r'^[A-Za-z0-9._-]+/[A-Za-z0-9._-]+$')
_GH_NAME_RE =re .compile (r'^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$')
_GH_SHA1_RE =re .compile (r'^[0-9a-f]{40}$')
_GH_VERSION_CACHE_MAX =200
_CHANNELS =("stable","testing")
_PREF_SECTION = "instmon"
_PREF_PLAIN = {"channel": "channel", "build": "pi02w_build", "skip_manuals": "on"}
XFER_WINDOW_SEC =5.0
XFER_FAILED_KEEP_SEC =120.0
XFER_LINE_MAX =120
XFER_STALL_SEC =20
_SYNTAX_CHECK_SEC = 180
_SYNTAX_CHECK_CODE = (
    "import sys, traceback\n"
    "try:\n"
    "    with open(sys.argv[1], 'rb') as fh:\n"
    "        compile(fh.read(), sys.argv[1], 'exec', dont_inherit=True)\n"
    "except (SyntaxError, ValueError) as exc:\n"
    "    print(''.join(traceback.format_exception_only(type(exc), exc)).strip())\n"
    "    sys.exit(3)\n"
    "except MemoryError:\n"
    "    sys.exit(4)\n")
_FILE_META_CACHE_MAX =2000
INSTMON_CONF = os.path.join(SUITE_DIR, "instmon.conf")
LOCKS_PATH = os.path.join(SUITE_DIR, "instmon_locks.json")
_CHANNEL_PREF_PATH = os.path.join(SUITE_DIR, "instmon_channel.json")
PARTIAL_DIR = os.path.join(STATE_DIR, "partial")
_GH_VERSION_PATH = os.path.join(STATE_DIR, "versions.json")
_pref_lock = threading.Lock()
_locks_mutex = threading.Lock()
_file_meta_cache = collections.OrderedDict()
_file_meta_cache_lock = threading.Lock()
_gh_rate_lock = threading.Lock()
_gh_rate = {"bps": None}
_gh_lock = threading.Lock()
_gh_state = {"gen": 0, "progress_at": None}
_gh_version_cache = {}
_gh_versions_state = {"loaded": False}
_gh_conns = threading.local()
_xfer_lock = threading.Lock()
_xfer = {}
_xfer_local = threading.local()


def ensure_dirs ():
    for path in LIB_SUBDIRS .values ():
        os .makedirs (path ,exist_ok =True )


def safe_join (base_dir ,filename ):
    base_real =os .path .realpath (base_dir )
    candidate =os .path .realpath (os .path .join (base_dir ,os .path .basename (filename )))
    if candidate ==base_real or not candidate .startswith (base_real +os .sep ):
        return None 
    return candidate 


def _file_sha256_uncached (path ):
    if not os .path .isfile (path ):
        return None 
    h =hashlib .sha256 ()
    with open (path ,"rb")as f :
        for chunk in iter (lambda :f .read (65536 ),b""):
            h .update (chunk )
    return h .hexdigest ()


def compare_before_write (dest_path ,data_bytes ):
    dest_dir =os .path .dirname (dest_path )
    if dest_dir :
        os .makedirs (dest_dir ,exist_ok =True )
    if os .path .isfile (dest_path ):
        with open (dest_path ,"rb")as f :
            existing =f .read ()
        if existing ==data_bytes :
            return False ,"unchanged (skipped write)"
    base =os .path .basename (dest_path )
    fd ,tmp_path =tempfile .mkstemp (prefix =base +".",suffix =".tmp",dir =dest_dir or ".")
    try :
        os .fchmod (fd ,0o600 )
        with os .fdopen (fd ,"wb")as f :
            f .write (data_bytes )
        os .replace (tmp_path ,dest_path )
    except BaseException :
        try :
            os .unlink (tmp_path )
        except OSError :
            pass 
        raise 
    return True ,"written"


def _pref_encode(key, obj):
    if key in _PREF_PLAIN:
        val = obj.get(_PREF_PLAIN[key]) if isinstance(obj, dict) else None
        if isinstance(val, bool):
            return "true" if val else "false"
        return str(val if val is not None else "")
    return json.dumps(obj, sort_keys=True)


def _pref_decode(key, text):
    if key in _PREF_PLAIN:
        field = _PREF_PLAIN[key]
        if field == "on":
            return {field: text.strip().lower() in ("true", "on", "yes", "1")}
        return {field: text.strip()}
    return json.loads(text)


def _pref_load(key, old_path):
    try:
        conf_mtime = os.stat(INSTMON_CONF).st_mtime_ns
        cp = configparser.ConfigParser(interpolation=None)
        cp.read(INSTMON_CONF, encoding="utf-8")
        raw = cp.get(_PREF_SECTION, key, fallback=None)
    except (OSError, configparser.Error):
        conf_mtime, raw = -1, None
    try:
        old_newer = os.stat(old_path).st_mtime_ns > conf_mtime
    except OSError:
        old_newer = False
    if raw is not None and not old_newer:
        try:
            return _pref_decode(key, raw)
        except ValueError:
            pass
    with open(old_path, encoding="utf-8") as fh:
        return json.load(fh)


def _pref_save(key, old_path, obj):
    with _pref_lock:
        compare_before_write(old_path, json.dumps(obj, indent=2).encode("utf-8"))
        try:
            with open(INSTMON_CONF, encoding="utf-8") as fh:
                text = fh.read()
        except OSError:
            text = ""
        atomic_write(INSTMON_CONF, ini_update(text, _PREF_SECTION, {key: _pref_encode(key, obj)}), mode=0o644, new_mode=0o644)


def _locks_read():
    try:
        data = _pref_load("locks", LOCKS_PATH)
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    out = {}
    for cat, names in data.items():
        if cat in LIB_SUBDIRS and isinstance(names, list):
            out[cat] = {n for n in names if isinstance(n, str)}
    return out


def lib_locked(category, name):
    return bool(category) and bool(name) and os.path.basename(name) in _locks_read().get(category, set())


def lib_lock_set(category, name, locked, confirm=False):
    if category not in LIB_SUBDIRS:
        return 400, {"error": f"Unknown category '{category}'"}
    target = safe_join(LIB_SUBDIRS[category], name or "")
    if target is None or not os.path.isfile(target):
        return 404, {"error": f"Library file not found: {name}"}
    name = os.path.basename(target)
    if not locked and not confirm:
        return 400, {"error": f"Unlocking {name} needs confirmation."}
    with _locks_mutex:
        locks = _locks_read()
        names = locks.setdefault(category, set())
        if locked:
            names.add(name)
        else:
            names.discard(name)
        ensure_dirs()
        payload = {c: sorted(v) for c, v in sorted(locks.items()) if v}
        _pref_save("locks", LOCKS_PATH, payload)
    if locked:
        log_event(f"Locked {name} in the {category} library: it can't be deleted or overwritten", "ok")
        return 200, {"message": f"{name} is locked: it can't be deleted or overwritten until you unlock it.", "level": "ok"}
    log_event(f"Unlocked {name} in the {category} library", "warn")
    return 200, {"message": f"{name} is unlocked: it can be deleted or overwritten again.", "level": "warn"}


def _locked_msg(name):
    return f"{name} is locked in the library -- uncheck Lock on its row first (it asks to confirm)."


def _stage_library_file(category, filename, filedata, force=False, source="upload"):
    if category not in LIB_SUBDIRS:
        return 400, {"error": f"Unknown category '{category}'"}
    if not filename or filedata is None:
        return 400, {"error": "No file provided"}
    filename = os.path.basename(filename)
    ext = os.path.splitext(filename)[1].lower()
    if ext not in ALLOWED_EXT[category]:
        return 400, {"error": f"'{ext}' not allowed for category '{category}' (expected {ALLOWED_EXT[category]})"}

    expected_patterns = dict(HOME_SCAN_PATTERN_MAP).get(category, [])
    name_matches = any(fnmatch.fnmatch(filename.lower(), g.lower()) for g in expected_patterns)
    if expected_patterns and not name_matches and not force:
        return 400, {
            "error": f"'{filename}' doesn't look like a {category} file -- expected a name matching {' / '.join(expected_patterns)}.",
            "mismatch": True,
            "expected": expected_patterns,
        }
    if expected_patterns and not name_matches and force:
        log_event(f"{'Imported' if source == 'usb' else 'Uploaded'} {filename} to {category} library despite naming mismatch (forced)", "warn")

    ensure_dirs()
    dest = safe_join(LIB_SUBDIRS[category], filename)
    if dest is None:
        return 400, {"error": "Invalid filename"}
    if os.path.isfile(dest) and lib_locked(category, filename) and file_sha256(dest) != hashlib.sha256(filedata).hexdigest():
        log_event(f"Refused to overwrite locked {filename} in the {category} library", "warn")
        return 409, {"error": _locked_msg(filename)}
    wrote, reason = compare_before_write(dest, filedata)
    verb = {"usb": "Imported from USB:", "restore": "Restored from backup:"}.get(source, "Uploaded")
    log_event(f"{verb} {filename} to {category} library ({reason})", "ok")
    message = f"Staged {filename} in the {category} library." if wrote else f"{filename} already staged (unchanged)."
    return 200, {"name": filename, "wrote": wrote, "reason": reason, "message": message, "level": "ok" if wrote else "info"}


def _scan_file_header_uncached (path ):

    if not os .path .isfile (path ):
        return None ,False ,False 
    try :
        with open (path ,"r",encoding ="utf-8",errors ="replace")as f :
            content =f .read ()
    except OSError :
        return None ,False ,False 
    return _scan_header_text (content )


def _scan_header_text (content ):
    m =re .search (r'^\s*VERSION\s*=\s*"([^"]+)"',content ,re .MULTILINE )
    version =m .group (1 )if m else None 
    self_install =('add_argument("--install"'in content )and ("def install_service"in content )
    self_uninstall =('add_argument("--uninstall"'in content )and ("def uninstall_service"in content )

    if version is None :
        m =re .search (r'^\s*SCRIPT_VERSION\s*=\s*"([^"]+)"',content ,re .MULTILINE )
        version =m .group (1 )if m else None 
    if version is None :
        m =re .search (r'^\s*APP_VERSION\s*=\s*"([^"]+)"',content ,re .MULTILINE )
        version =m .group (1 )if m else None 
    if version is None :
        m =re .search (r'^\s*#\s*Version\s*:\s*([0-9]+(?:\.[0-9]+)*)',content ,re .MULTILINE |re .IGNORECASE )
        version =m .group (1 )if m else None 
    if version is None :
        head ="\n".join (content .split ("\n",10 )[:10 ])
        m =re .search (r'^#\s*[A-Za-z0-9._-]+\.(?:sh|py)\s+v([0-9]+(?:\.[0-9]+)*)\b',head ,re .MULTILINE )
        version =m .group (1 )if m else None 
    if not self_install :
        self_install =("--install)"in content )and ("do_install"in content )
    if not self_uninstall :
        self_uninstall =("--uninstall)"in content )and ("do_uninstall"in content )

    return version ,self_install ,self_uninstall 


def _file_meta (path ):

    try :
        st =os .stat (path )
    except OSError :
        return None ,None ,False ,False 
    stamp =(st .st_mtime ,st .st_size )
    with _file_meta_cache_lock :
        cached =_file_meta_cache .get (path )
        if cached and cached [0 ]==stamp :
            _file_meta_cache .move_to_end (path )
            return cached [1 ],cached [2 ],cached [3 ],cached [4 ]
    sha =_file_sha256_uncached (path )
    ver ,self_install ,self_uninstall =_scan_file_header_uncached (path )
    with _file_meta_cache_lock :
        _file_meta_cache [path ]=(stamp ,sha ,ver ,self_install ,self_uninstall )
        _file_meta_cache .move_to_end (path )
        while len (_file_meta_cache )>_FILE_META_CACHE_MAX :
            _file_meta_cache .popitem (last =False )
    return sha ,ver ,self_install ,self_uninstall 


def file_sha256 (path ):
    sha ,_ver ,_self_install ,_self_uninstall =_file_meta (path )
    return sha 


def read_installed_version (path ):
    _sha ,ver ,_self_install ,_self_uninstall =_file_meta (path )
    return ver 


def script_has_self_install (path ):

    _sha ,_ver ,self_install ,_self_uninstall =_file_meta (path )
    return self_install 


def check_python_syntax(path):
    try:
        r = subprocess.run([sys.executable, "-I", "-W", "ignore", "-c", _SYNTAX_CHECK_CODE, path],
                           capture_output=True, text=True, errors="replace", timeout=_SYNTAX_CHECK_SEC)
    except subprocess.TimeoutExpired:
        return f"Could not check syntax: no result after {_SYNTAX_CHECK_SEC} seconds. Quiet the system and try again."
    except OSError as exc:
        return f"Could not check syntax: {exc}"
    if r.returncode == 0:
        return None
    if r.returncode == 3:
        return r.stdout.strip() or "syntax error"
    if r.returncode in (4, -9):
        return "Could not check syntax: this node ran out of free memory. Quiet the system and try again."
    return "Could not check syntax: " + ((r.stderr or "").strip().splitlines() or [f"exit code {r.returncode}"])[-1]


def human_size (num_bytes ):
    for unit in ("B","KB","MB","GB"):
        if num_bytes <1024 :
            return f"{num_bytes :.0f} {unit }"if unit =="B"else f"{num_bytes :.1f} {unit }"
        num_bytes /=1024 
    return f"{num_bytes :.1f} TB"


def _version_sort_key (ver ):
    if not ver or ver =="?":
        return (-1 ,)
    if ver and ver [0 ]in ("v","V"):
        ver =ver [1 :]
    parts =[]
    for p in ver .split ("."):
        m =re .match (r"\d+",p )
        parts .append (int (m .group ())if m else 0 )
    return tuple (parts )


def _gh_rate_note(nbytes, secs):
    if nbytes < 8192 or secs <= 0:
        return
    bps = nbytes / secs
    with _gh_rate_lock:
        old = _gh_rate["bps"]
        _gh_rate["bps"] = bps if old is None else old * 0.5 + bps * 0.5


def gh_link_slow():
    forced = os.environ.get("INSTMON_SLOW_LINK", "").strip().lower()
    if forced in ("1", "on", "yes", "true"):
        return True
    if forced in ("0", "off", "no", "false"):
        return False
    with _gh_rate_lock:
        bps = _gh_rate["bps"]
    return bps is not None and bps < GITHUB_SLOW_BPS


def gh_link_note():
    with _gh_rate_lock:
        bps = _gh_rate["bps"]
    return "" if bps is None else f"{bps / 1024:.1f} KB/s"


class GhRejected (Exception ):
    pass


def _gh_kind_for_name (name ):
    lname =name .lower ()
    for category ,globs in HOME_SCAN_PATTERN_MAP :
        for g in globs :
            if fnmatch .fnmatch (lname ,g .lower ()):
                return category ,_NAME_GLOB_ALIASES .get (g ,g ).lower ()
    return None ,None 


def _git_blob_id (data ):
    return hashlib .sha1 (b"blob %d\x00"%len (data )+data ).hexdigest ()


def _gh_local_blob_id (path ):
    try :
        with open (path ,"rb")as f :
            return _git_blob_id (f .read ())
    except OSError :
        return None 


def channel_get ():
    try :
        val =_pref_load ("channel",_CHANNEL_PREF_PATH ).get ("channel")
    except (OSError ,ValueError ,AttributeError ):
        return "stable"
    return val if val in _CHANNELS else "stable"


def _gh_entry_url (entry ):
    return entry .get ("url")or _gh_file_url (entry ["name"])


def _gh_stable_cands ():
    try :
        raw =_gh_fetch_impl (GITHUB_STABLE_URL ,GITHUB_LIST_MAX_BYTES )
    except GhRejected as exc :
        if "404"in str (exc ):
            raise GhRejected ("this repo has no stable list (channels/stable.json) yet -- switch to Testing to update")
        raise 
    try :
        data =json .loads (raw .decode ("utf-8"))
    except (UnicodeDecodeError ,json .JSONDecodeError )as exc :
        raise GhRejected (f"the stable list could not be read ({exc })")
    tools =data .get ("tools")if isinstance (data ,dict )else None 
    if not isinstance (tools ,dict ):
        raise GhRejected ("the stable list has no tools section")
    out =[]
    skipped =0 
    for stem ,t in sorted (tools .items ()):
        if not isinstance (t ,dict ):
            continue 
        name ,blob ,commit =t .get ("file"),t .get ("blob"),t .get ("commit")
        category ,glob =_gh_kind_for_name (name )if isinstance (name ,str )else (None ,None )
        reason =None 
        if category is None or category not in GH_CATEGORIES :
            continue 
        if not _GH_NAME_RE .match (name ):
            reason ="file name has characters instmon refuses"
        elif os .path .splitext (name )[1 ].lower ()not in ALLOWED_EXT .get (category ,()):
            reason =f"not allowed in the {category } library"
        elif not isinstance (blob ,str )or not _GH_SHA1_RE .match (blob ):
            reason ="no file id"
        elif not isinstance (commit ,str )or not _GH_SHA1_RE .match (commit ):
            reason ="no commit id"
        if reason :
            skipped +=1 
            log_event (f"Stable list: skipped {name }: {reason }","warn")
            continue 
        out .append ({"name":name ,"category":category ,"glob":glob ,"blob":blob ,"size":None ,
        "url":f"https://raw.githubusercontent.com/{GITHUB_REPO }/{commit }/{urllib .parse .quote (name )}"})
    return out ,skipped 


class _GhRetry(Exception):
    pass


class _GhBadGzip(Exception):
    pass


def _gh_gunzip(data, max_bytes, shown):
    d = zlib.decompressobj(16 + zlib.MAX_WBITS)
    try:
        out = d.decompress(data, max_bytes + 1)
    except zlib.error as exc:
        raise _GhBadGzip(f"{shown} arrived damaged ({exc})")
    if len(out) > max_bytes or d.unconsumed_tail:
        raise GhRejected(f"{shown} is larger than the {max_bytes // 1024} KB limit")
    if not d.eof:
        raise _GhBadGzip(f"{shown} arrived incomplete")
    return out


def _gh_conn_pool():
    pool = getattr(_gh_conns, "pool", None)
    if pool is None:
        pool = _gh_conns.pool = {}
    return pool


class _GhReply:
    def __init__(self, host, conn, resp, url):
        self._host = host
        self._conn = conn
        self._resp = resp
        self._url = url
        self._closed = False
        self.status = resp.status
        self.headers = resp.headers

    def read(self, n=-1):
        return self._resp.read(n)

    def getcode(self):
        return self.status

    def geturl(self):
        return self._url

    def close(self):
        if self._closed:
            return
        self._closed = True
        if self._resp.isclosed() and not self._resp.will_close:
            _gh_conn_pool()[self._host] = self._conn
        else:
            self._conn.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
        return False


def _gh_open(url, headers, ctx, timeout):
    for _hop in range(GITHUB_MAX_REDIRECTS + 1):
        parts = urllib.parse.urlsplit(url)
        host = parts.netloc
        path = (parts.path or "/") + (("?" + parts.query) if parts.query else "")
        conn = _gh_conn_pool().pop(host, None)
        if conn is None:
            conn = http.client.HTTPSConnection(host, timeout=timeout, context=ctx)
        else:
            conn.timeout = timeout
            if conn.sock is not None:
                conn.sock.settimeout(timeout)
        try:
            conn.request("GET", path, headers=headers)
            resp = conn.getresponse()
        except BaseException:
            conn.close()
            raise
        if resp.status in GITHUB_REDIRECT_CODES:
            location = resp.headers.get("Location")
            resp.read()
            if resp.isclosed() and not resp.will_close:
                _gh_conn_pool()[host] = conn
            else:
                conn.close()
            if not location:
                raise urllib.error.HTTPError(url, resp.status, "redirect without a location", resp.headers, None)
            url = urllib.parse.urljoin(url, location)
            continue
        if resp.status >= 400:
            conn.close()
            raise urllib.error.HTTPError(url, resp.status, resp.reason, resp.headers, None)
        return _GhReply(host, conn, resp, url)
    raise urllib.error.URLError("GitHub redirected too many times")


def _gh_part_key(url):
    base = os.path.join(PARTIAL_DIR, hashlib.sha1(url.encode("utf-8")).hexdigest())
    return base + ".part", base + ".json"


def _gh_part_drop(url):
    for path in _gh_part_key(url):
        try:
            os.unlink(path)
        except OSError:
            pass


def _gh_part_meta(url, coding, etag):
    _part, meta_path = _gh_part_key(url)
    try:
        os.makedirs(PARTIAL_DIR, exist_ok=True)
        tmp = meta_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump({"coding": coding, "etag": etag or ""}, fh)
        os.replace(tmp, meta_path)
    except OSError:
        _gh_part_drop(url)


def _gh_part_load(url):
    part, meta_path = _gh_part_key(url)
    try:
        with open(meta_path, encoding="utf-8") as fh:
            meta = json.load(fh)
        with open(part, "rb") as fh:
            data = fh.read()
    except (OSError, ValueError):
        return None, None
    if not isinstance(meta, dict) or not data:
        return None, None
    return data, meta


def _gh_part_append(url, chunk):
    part, _meta = _gh_part_key(url)
    try:
        with open(part, "ab") as fh:
            fh.write(chunk)
    except OSError:
        _gh_part_drop(url)


def _gh_part_prune():
    try:
        names = os.listdir(PARTIAL_DIR)
    except OSError:
        return
    now = time.time()
    for name in names:
        path = os.path.join(PARTIAL_DIR, name)
        try:
            if now - os.path.getmtime(path) > PARTIAL_KEEP_SEC:
                os.unlink(path)
        except OSError:
            pass


def _gh_fetch_once(url, headers, ctx, deadline, shown, max_bytes, chunks, total, enc=None):
    if enc is None:
        enc = {}
    head = enc.get("head")
    started = time.monotonic()
    with _gh_open(url, headers, ctx, enc.get("timeout", GITHUB_TIMEOUT_SEC)) as resp:
        if not resp.geturl().lower().startswith("https://"):
            raise GhRejected("GitHub redirected the download off HTTPS")
        coding = (resp.headers.get("Content-Encoding") or "").strip().lower()
        if coding not in ("", "identity", "gzip"):
            raise GhRejected(f"GitHub answered {shown} with an unsupported encoding ({coding})")
        coding = "gzip" if coding == "gzip" else ""
        if total and resp.getcode() != 206:
            chunks.clear()
            total = 0
            if not head:
                _gh_part_drop(url)
        if total and enc.get("coding") != coding:
            chunks.clear()
            if not head:
                _gh_part_drop(url)
            enc.clear()
            if head:
                enc["head"] = head
            raise _GhRetry(f"GitHub changed how it sends {shown}; starting that file again")
        enc["coding"] = coding
        if not head:
            enc["etag"] = resp.headers.get("ETag") or enc.get("etag") or ""
            _gh_part_meta(url, coding, enc["etag"])
        length = resp.headers.get("Content-Length")
        expect = int(length) if length and length.isdigit() else None
        xfer_total = total + expect if expect is not None and not head else 0
        if expect is not None and not head and not coding and total + expect > max_bytes:
            raise GhRejected(f"{shown} is larger than the {max_bytes // 1024} KB limit")
        if expect is not None and not head:
            deadline = max(deadline, started + min(expect / GITHUB_MIN_BPS, GITHUB_MAX_DOWNLOAD_SLOW_SEC))
        got = 0
        while True:
            now = time.monotonic()
            if now > deadline:
                raise GhRejected(f"download of {shown} took longer than {max(1, int((deadline - started) // 60))} minutes "
                                 "-- the connection to GitHub is too slow")
            if got >= 65536 and now - started > 120 and got / (now - started) < GITHUB_MIN_BPS:
                raise GhRejected(f"download of {shown} is moving at under {GITHUB_MIN_BPS} bytes a second "
                                 "-- the connection to GitHub is too slow")
            chunk = resp.read(8192 if head else 65536)
            if not chunk:
                break
            got += len(chunk)
            total += len(chunk)
            if not head and total > max_bytes:
                raise GhRejected(f"{shown} is larger than the {max_bytes // 1024} KB limit")
            if not head:
                _gh_part_append(url, chunk)
                _xfer_bytes(total, xfer_total)
                _gh_progress()
            chunks.append(chunk)
            if head and total >= head:
                break
        if expect is not None and got < expect and not head:
            raise _GhRetry(f"the connection to GitHub dropped during {shown} ({total // 1024} KB received)")
    _gh_rate_note(got, time.monotonic() - started)
    return total


def _gh_fetch_https_core(url, max_bytes, head=None):
    if not url.lower().startswith("https://"):
        raise GhRejected("the GitHub address must start with https://")
    if not _GH_REPO_RE.match(GITHUB_REPO):
        raise GhRejected(f"'{GITHUB_REPO}' is not an owner/repo name")
    shown = url.split("?", 1)[0].rsplit("/", 1)[-1] or url
    ctx = ssl.create_default_context()
    chunks, total, last = [], 0, ""
    enc = {"head": head} if head else {}
    if not head:
        _gh_part_prune()
        data, meta = _gh_part_load(url)
        if data:
            chunks.append(data)
            total = len(data)
            enc["coding"] = meta.get("coding") or ""
            enc["etag"] = meta.get("etag") or ""
            enc["resumed"] = True
        else:
            _gh_part_drop(url)
    tries = GITHUB_RETRIES + 1
    for attempt in range(tries):
        if attempt:
            time.sleep(2 * attempt)
        deadline = time.monotonic() + GITHUB_MAX_DOWNLOAD_SEC
        headers = {
            "User-Agent": f"instmon/{VERSION}",
            "Accept": "application/vnd.github+json" if "api.github.com" in url else "*/*",
            "Cache-Control": "no-cache",
            "Accept-Encoding": "identity" if head else "gzip",
        }
        enc["timeout"] = min(GITHUB_TIMEOUT_SEC * (attempt + 1), max(GITHUB_TIMEOUT_SEC, GITHUB_TIMEOUT_MAX_SEC))
        if head:
            headers["Range"] = f"bytes={total}-{head - 1}"
        elif total:
            headers["Range"] = f"bytes={total}-"
            enc["resumed"] = True
            if enc.get("etag"):
                headers["If-Range"] = enc["etag"]
        try:
            _gh_fetch_once(url, headers, ctx, deadline, shown, max_bytes, chunks, total, enc)
            data = b"".join(chunks)
            if head:
                return data[:head]
            _gh_part_drop(url)
            if enc.get("coding") == "gzip":
                data = _gh_gunzip(data, max_bytes, shown)
            return data
        except GhRejected:
            if not head:
                _gh_part_drop(url)
            raise
        except _GhBadGzip as exc:
            if not enc.get("resumed"):
                _gh_part_drop(url)
                raise GhRejected(str(exc))
            chunks.clear()
            enc.clear()
            if not head:
                _gh_part_drop(url)
            last = f"{exc}; starting that file again"
        except _GhRetry as exc:
            last = str(exc)
        except urllib.error.HTTPError as exc:
            if exc.code == 416 and total:
                chunks.clear()
                enc.clear()
                if head:
                    enc["head"] = head
                if not head:
                    _gh_part_drop(url)
                last = f"GitHub refused to resume {shown}"
            elif exc.code == 404:
                if not head:
                    _gh_part_drop(url)
                raise GhRejected(f"{shown} was not found on GitHub (HTTP 404) -- check the repo name and branch")
            elif exc.code in (403, 429):
                if not head:
                    _gh_part_drop(url)
                raise GhRejected("GitHub's hourly limit for this node was reached -- try again later "
                                 f"(HTTP {exc.code})")
            elif exc.code >= 500:
                last = f"GitHub answered HTTP {exc.code} for {shown}"
            else:
                if not head:
                    _gh_part_drop(url)
                raise GhRejected(f"GitHub answered HTTP {exc.code} for {shown}")
        except urllib.error.URLError as exc:
            reason = getattr(exc, "reason", exc)
            if isinstance(reason, ssl.SSLCertVerificationError):
                raise GhRejected(f"GitHub's certificate could not be verified ({reason})")
            if isinstance(reason, (socket.timeout, TimeoutError)):
                last = f"GitHub did not answer within {enc['timeout']}s"
            else:
                last = f"cannot reach GitHub -- is this node online? ({reason})"
        except (socket.timeout, TimeoutError):
            last = f"GitHub stopped sending {shown} -- nothing arrived for {enc['timeout']}s"
        except (OSError, http.client.HTTPException) as exc:
            last = f"the connection to GitHub dropped during {shown} ({exc})"
        except ValueError as exc:
            if not head:
                _gh_part_drop(url)
            raise GhRejected(f"download of {shown} failed: {exc}")
        total = sum(len(c) for c in chunks)
        if not total:
            chunks.clear()
            if not head:
                _gh_part_drop(url)
    raise GhRejected(f"{last} (tried {tries} times)")


def _gh_fetch_https(url, max_bytes, head=None):
    key = None if head else getattr(_xfer_local, "category", None)
    if not key:
        return _gh_fetch_https_core(url, max_bytes, head)
    _xfer_begin(key, getattr(_xfer_local, "name", ""), "downloading")
    try:
        data = _gh_fetch_https_core(url, max_bytes, head)
    except BaseException as exc:
        _xfer_finish(key, False, str(exc))
        raise
    _xfer_finish(key, True)
    return data


def _gh_file_url (name ):
    return GITHUB_RAW_BASE +"/"+urllib .parse .quote (name )


def _gh_parse_listing (raw ):
    try :
        data =json .loads (raw .decode ("utf-8"))
    except (UnicodeDecodeError ,json .JSONDecodeError )as exc :
        raise GhRejected (f"GitHub's file list could not be read ({exc })")
    if not isinstance (data ,list ):
        raise GhRejected ("GitHub did not return a file list -- check the repo name and branch")
    if len (data )>GITHUB_MAX_ENTRIES :
        raise GhRejected (f"the repo lists more than {GITHUB_MAX_ENTRIES } files")
    out =[]
    skipped =0 
    for item in data :
        if not isinstance (item ,dict )or item .get ("type")!="file":
            continue 
        name =item .get ("name")
        if not isinstance (name ,str ):
            continue 
        category ,glob =_gh_kind_for_name (name )
        if category is None or category not in GH_CATEGORIES :
            continue 
        reason =None 
        ext =os .path .splitext (name )[1 ].lower ()
        blob =item .get ("sha")
        size =item .get ("size")
        if not _GH_NAME_RE .match (name ):
            reason ="file name has characters instmon refuses"
        elif ext not in ALLOWED_EXT .get (category ,()):
            reason =f"'{ext }' files are not allowed in the {category } library"
        elif not isinstance (blob ,str )or not _GH_SHA1_RE .match (blob ):
            reason ="GitHub gave no file id"
        elif not isinstance (size ,int )or size <=0 :
            reason ="empty file"
        elif size >GITHUB_FILE_MAX_BYTES :
            reason =f"larger than the {GITHUB_FILE_MAX_BYTES //1024 } KB limit"
        if reason :
            skipped +=1 
            log_event (f"GitHub: skipped {name }: {reason }","warn")
            continue 
        out .append ({"name":name ,"category":category ,"glob":glob ,"blob":blob ,"size":size })
    return out ,skipped 


def _gh_variant(version):
    m = re.search(r"-([A-Za-z0-9]+)\s*$", version or "")
    return m.group(1).lower() if m else ""


def _gh_local_files (category ,glob ):
    out =[]
    d =LIB_SUBDIRS [category ]
    try :
        names =os .listdir (d )
    except OSError :
        return out 
    for n in names :
        full =os .path .join (d ,n )
        if not os .path .isfile (full ):
            continue 
        if _gh_kind_for_name (n )!=(category ,glob ):
            continue 
        ver =read_installed_version (full )
        out .append ((n ,ver ,_version_sort_key (ver ),full ))
    return out 


def _gh_versions_load():
    if _gh_versions_state["loaded"]:
        return
    _gh_versions_state["loaded"] = True
    try:
        with open(_GH_VERSION_PATH, encoding="utf-8") as fh:
            saved = json.load(fh)
    except (OSError, ValueError):
        return
    if isinstance(saved, dict):
        for blob, ver in list(saved.items())[-_GH_VERSION_CACHE_MAX:]:
            if isinstance(blob, str) and (ver is None or isinstance(ver, str)):
                _gh_version_cache.setdefault(blob, ver)


def _gh_version_store(blob, ver):
    if len(_gh_version_cache) >= _GH_VERSION_CACHE_MAX:
        _gh_version_cache.clear()
    _gh_version_cache[blob] = ver
    try:
        os.makedirs(os.path.dirname(_GH_VERSION_PATH), exist_ok=True)
        atomic_write(_GH_VERSION_PATH, json.dumps(dict(_gh_version_cache)), new_mode=0o644)
    except OSError:
        pass


def _gh_version_of (cand ,local ):
    for _n ,ver ,_key ,full in local :
        if ver and _gh_local_blob_id (full )==cand ["blob"]:
            return ver 
    _gh_versions_load ()
    if cand ["blob"]in _gh_version_cache :
        cached =_gh_version_cache [cand ["blob"]]
        if cached is None :
            raise GhRejected ("no version line in the first 64 KB of the file")
        return cached 
    ver =None 
    for step in GITHUB_HEAD_STEPS :
        data =_gh_fetch_impl (_gh_entry_url (cand ),GITHUB_FILE_MAX_BYTES ,head =step )
        whole =len (data )<step 
        if whole and _git_blob_id (data )!=cand ["blob"]:
            raise GhRejected ("the download did not match GitHub's file list (changed mid-check?)")
        try :
            text =data .decode ("utf-8")if whole else data .decode ("utf-8","ignore")
        except UnicodeDecodeError :
            raise GhRejected ("not UTF-8 text")
        ver ,_si ,_su =_scan_header_text (text )
        if ver or whole :
            break 
    _gh_version_store (cand ["blob"],ver or None )
    if not ver :
        raise GhRejected ("no version line in the first 64 KB of the file")
    return ver 


def _gh_version_known (cand ,local ):
    if cand ["blob"]in _gh_version_cache :
        return True 
    return any (ver and _gh_local_blob_id (full )==cand ["blob"]for _n ,ver ,_key ,full in local )


def _xfer_begin (cat ,name ,phase ,now =None ):
    now =time .monotonic ()if now is None else now
    with _xfer_lock :
        _xfer [cat ]={"started":now ,"moved":now ,"name":name ,"phase":phase ,"done":0 ,"total":0 ,"samples":[],"line":"","error":"","ended":None }


def _xfer_bytes (done ,total ,now =None ):
    cat =getattr (_xfer_local ,"category",None )
    if not cat :
        return
    now =time .monotonic ()if now is None else now
    with _xfer_lock :
        rec =_xfer .get (cat )
        if rec is None or rec ["phase"]!="downloading":
            return
        if done !=rec ["done"]:
            rec ["moved"]=now
        rec ["done"]=done
        if total :
            rec ["total"]=total
        rec ["samples"].append ((now ,done ))
        while len (rec ["samples"])>2 and rec ["samples"][1 ][0 ]<now -XFER_WINDOW_SEC :
            rec ["samples"].pop (0 )


def _xfer_finish (cat ,ok ,error ="",now =None ):
    now =time .monotonic ()if now is None else now
    with _xfer_lock :
        rec =_xfer .get (cat )
        if rec is None or rec ["phase"]=="failed":
            return
        if ok :
            del _xfer [cat ]
            return
        rec ["phase"]="failed"
        rec ["error"]=error [:XFER_LINE_MAX ]
        rec ["ended"]=now


def _xfer_speed (rec ,now ):
    s =rec ["samples"]
    if len (s )<2 or now -s [-1 ][0 ]>3.0 :
        return 0.0
    dt =s [-1 ][0 ]-s [0 ][0 ]
    db =s [-1 ][1 ]-s [0 ][1 ]
    if dt <=0.5 or db <0 :
        return 0.0
    return db /dt


def _xfer_snapshot (now =None ):
    now =time .monotonic ()if now is None else now
    out ={}
    with _xfer_lock :
        for cat ,rec in list (_xfer .items ()):
            if rec ["ended"]is not None and now -rec ["ended"]>XFER_FAILED_KEEP_SEC :
                del _xfer [cat ]
                continue
            span =rec ["samples"][-1 ][0 ]-rec ["samples"][0 ][0 ]if len (rec ["samples"])>=2 else 0.0 
            out [cat ]={"name":rec ["name"],"phase":rec ["phase"],"done":rec ["done"],"total":rec ["total"],
            "speed":_xfer_speed (rec ,now ),"steady":span >=3.0 ,"line":rec ["line"],"error":rec ["error"],
            "elapsed":max (0 ,int (now -rec ["started"])),"idle":max (0 ,int (now -rec ["moved"]))}
    return out


@contextlib .contextmanager
def _xfer_for (cat ,name =""):
    prev =(getattr (_xfer_local ,"category",None ),getattr (_xfer_local ,"name",None ))
    _xfer_local .category ,_xfer_local .name =cat ,name
    try :
        yield
    finally :
        _xfer_local .category ,_xfer_local .name =prev


def _gh_compare (entry ):
    variant =_gh_variant (entry .get ("version"))
    local =[l for l in _gh_local_files (entry ["category"],entry ["glob"])if _gh_variant (l [1 ])==variant ]
    entry ["local_name"]=None 
    entry ["local_version"]=None 
    for n ,ver ,_key ,full in local :
        if _gh_local_blob_id (full )==entry ["blob"]:
            entry ["status"]="up_to_date"
            entry ["local_name"]=n 
            entry ["local_version"]=ver 
            entry ["message"]=f"already in the library as {n }"
            return entry 
    if not local :
        entry ["status"]="missing"
        entry ["message"]="no copy of this file in the library yet"
        return entry 
    newest =max (local ,key =lambda t :t [2 ])
    entry ["local_name"]=newest [0 ]
    entry ["local_version"]=newest [1 ]
    rkey =_version_sort_key (entry ["version"])
    if rkey >newest [2 ]:
        entry ["status"]="update"
        entry ["message"]=f"library newest is v{newest [1 ]or '?'}"
    elif rkey <newest [2 ]:
        entry ["status"]="newer_local"
        entry ["message"]=f"library has v{newest [1 ]} -- GitHub is older, not offered"
    else :
        entry ["status"]="conflict"
        entry ["message"]=(f"library {newest [0 ]} has the same version but different content -- "
        "not updated (never reuse a version number)")
    return entry 


def _gh_collect_full (gen =None ):
    def progress (msg ):
        if gen is not None and _gh_state ["gen"]==gen :
            log_event (msg ,"info")
    if channel_get ()=="stable":
        cands ,skipped =_gh_stable_cands ()
        progress (f"GitHub: the stable list has {len (cands )} file(s)")
    else :
        raw =_gh_fetch_impl (GITHUB_API_LIST_URL ,GITHUB_LIST_MAX_BYTES )
        cands ,skipped =_gh_parse_listing (raw )
        progress (f"GitHub: main lists {len (cands )} file(s)")
    listed =[dict (c )for c in cands ]
    newest ={}
    stalled =0 
    _gh_progress ()
    for n ,cand in enumerate (cands ,1 ):
        local =_gh_local_files (cand ["category"],cand ["glob"])
        if gen is not None and not _gh_version_known (cand ,local ):
            progress (f"GitHub: reading {cand ['name']} ({n } of {len (cands )})")
        try :
            ver =_gh_version_of (cand ,local )
        except GhRejected as exc :
            if _gh_is_network_error (exc ):
                if not _gh_is_stall (exc )or stalled +1 >=GITHUB_MAX_STALLED_FILES :
                    raise 
                stalled +=1 
                skipped +=1 
                log_event (f"GitHub: {cand ['name']} did not arrive ({exc }) -- left for the next check","warn")
                continue 
            skipped +=1 
            log_event (f"GitHub: skipped {cand ['name']}: {exc }","warn")
            continue 
        stalled =0 
        _gh_progress ()
        cand ["version"]=ver 
        kind =(cand ["category"],cand ["glob"],_gh_variant (ver ))
        if kind not in newest or _version_sort_key (ver )>_version_sort_key (newest [kind ]["version"]):
            newest [kind ]=cand 
    entries =[_gh_compare (e )for e in sorted (newest .values (),key =lambda e :(e ["category"],e ["name"]))]
    return entries ,skipped ,listed 


def _gh_progress():
    with _gh_lock:
        _gh_state["progress_at"] = time.monotonic()


def _gh_is_stall(exc):
    text = str(exc)
    return any(s in text for s in ("did not answer", "stopped sending", "connection to GitHub dropped", "too slow"))


def _gh_is_network_error(exc):
    text = str(exc)
    return any(s in text for s in ("reach GitHub", "hourly limit", "did not answer",
                                   "stopped sending", "connection to GitHub", "refused to resume"))


def stage_installed_copy_if_missing (comp ):

    target =resolve_installed_target (comp )
    target_hash =file_sha256 (target )
    if target_hash is None :
        return False ,None ,"",f"could not hash the installed {comp ['name']} file at {target }"

    lib_dir =LIB_SUBDIRS [comp ["category"]]
    ensure_dirs ()
    try :
        existing_names =os .listdir (lib_dir )
    except OSError as exc :
        return False ,None ,"",f"could not read the {comp ['category']} library dir: {exc }"

    for existing_name in existing_names :
        full =os .path .join (lib_dir ,existing_name )
        if os .path .isfile (full )and file_sha256 (full )==target_hash :
            return False ,existing_name ,f"already present in the library as {existing_name }",None 

    base_name =os .path .basename (target )
    candidate =base_name 
    n =2 
    while os .path .exists (os .path .join (lib_dir ,candidate )):
        stem ,ext =os .path .splitext (base_name )
        candidate =f"{stem }_{n }{ext }"
        n +=1 

    try :
        shutil .copy2 (target ,os .path .join (lib_dir ,candidate ))
    except OSError as exc :
        return False ,None ,"",f"could not stage a library copy before uninstall: {exc }"

    log_event (f"Staged installed {comp ['name']} file into the library as {candidate } before uninstall","info")
    return True ,candidate ,f"staged a library copy as {candidate }",None 


_gh_fetch_impl = _gh_fetch_https


def resolve_installed_target(comp):
    return os.path.realpath(comp["install_link"])


UPDATE_LOCK = threading.Lock()
UPDATE = {"busy": "", "said": "", "tone": "", "checked": 0, "fresh": 0.0, "found": None, "channel": ""}
SWAP_UNIT = "dmrgate-update"
SWAP_PATH = os.path.join(STATE_DIR, "update.json")
SWAP_START_SEC = 60
SWAP_STEADY_SEC = 15
NO_FILE = "That file is not in the list any more."


def monitor_here():
    return os.path.isfile(os.path.join(UNIT_DIR, MONITOR_UNIT))


def update_say(text, tone="", **more):
    with UPDATE_LOCK:
        UPDATE.update(more, said=text, tone=tone)
    log_event("Updates: %s" % text, {"bad": "err", "": "info"}.get(tone, tone))


def update_check():
    channel = channel_get()
    entries = _gh_collect_full(0)[0]
    found = max(entries, key=lambda e: _version_sort_key(e["version"])) if entries else None
    with UPDATE_LOCK:
        UPDATE.update(found=found, checked=int(time.time()), fresh=time.monotonic(), channel=channel)
    return found


def update_none():
    if channel_get() == "stable":
        return "No stable version on GitHub yet. The Testing channel has the newest one."
    return "No version of this page was found on GitHub."


def file_checked(name, data, entry=None):
    if entry and _git_blob_id(data) != entry["blob"]:
        raise GhRejected("the download does not match the file GitHub listed. Press Check GitHub again")
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        raise GhRejected("it is not a text file") from None
    version, installs, _removes = _scan_header_text(text)
    if not re.match(r"#!.*\bpython3?\b", text) or not installs or TOOL_LINE not in text:
        raise GhRejected("it is not a version of %s" % APP_NAME)
    if not version or (entry and version != entry["version"]):
        raise GhRejected("it says it is version %s" % (version or "?"))
    fd, tmp = tempfile.mkstemp(prefix="dmrgate_", suffix=".py")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        bad = check_python_syntax(tmp)
    finally:
        os.unlink(tmp)
    if bad:
        at = re.search(r"line (\d+)", bad)
        raise GhRejected("%s%s" % ("line %s: " % at[1] if at else "", bad.strip().splitlines()[-1].strip()))
    return version


def update_get():
    with UPDATE_LOCK:
        entry = UPDATE["found"] if UPDATE["channel"] == channel_get() and time.monotonic() - UPDATE["fresh"] < GH_FRESH_SEC else None
    entry = entry or update_check()
    if not entry:
        return update_none(), "warn"
    entry = _gh_compare(dict(entry))
    name, version = entry["name"], entry["version"]
    if entry["status"] == "up_to_date":
        return "Version %s is in the library already.%s" % (version, "" if version == VERSION else " Press Install on it to use it."), "ok"
    if entry["status"] == "newer_local":
        return "The library has version %s, newer than GitHub's %s. Nothing was replaced." % (entry["local_version"], version), "warn"
    folder = LIB_SUBDIRS[TOOL]
    dest = safe_join(folder, name)
    if dest and os.path.isfile(dest) and lib_locked(TOOL, name):
        raise GhRejected("%s is locked" % name)
    with _xfer_for(TOOL, name):
        data = _gh_fetch_impl(_gh_entry_url(entry), GITHUB_FILE_MAX_BYTES)
    file_checked(name, data, entry)
    ensure_dirs()
    compare_before_write(dest, data)
    using, stay = file_sha256(resolve_installed_target(COMP)), roll_keep()
    gone = [old for old, ver, _key, full in _gh_local_files(TOOL, entry["glob"])
            if old != name and old not in stay and _gh_variant(ver) == _gh_variant(version) and not lib_locked(TOOL, old) and file_sha256(full) != using]
    for old in gone:
        os.unlink(os.path.join(folder, old))
    with UPDATE_LOCK:
        UPDATE["found"] = _gh_compare(dict(entry))
    return "Downloaded version %s. Press Install on it to use it.%s" % (version, " Deleted the old copy %s." % ", ".join(gone) if gone else ""), "ok"


def update_look():
    found = update_check()
    if not found:
        return update_none(), "warn"
    return ("Version %s is the newest on GitHub." % found["version"]), "ok"


def update_run(work):
    try:
        said, tone = work()
    except GhRejected as exc:
        said, tone = "Not updated: %s." % str(exc).rstrip("."), "bad"
    except Exception as exc:
        said, tone = "Not updated: %s: %s" % (type(exc).__name__, exc), "bad"
    update_say(said, tone, busy="", **({"fresh": float("-inf")} if tone == "bad" else {}))


def update_start(what):
    with UPDATE_LOCK:
        if UPDATE["busy"]:
            return 409, "GitHub is being read already."
        UPDATE.update(busy=what, said="", tone="")
    log_event("Updates: %s, %s channel" % ("checking GitHub" if what == "check" else "update asked for", channel_get()))
    threading.Thread(target=update_run, args=(update_look if what == "check" else update_get,), daemon=True).start()
    return 200, "Checking GitHub."


def update_channel(choice):
    if choice not in _CHANNELS:
        return 400, "Pick Stable or Testing."
    if monitor_here():
        return 409, "Install Monitor is on this Pi. Change the channel there."
    with UPDATE_LOCK:
        if UPDATE["busy"]:
            return 409, "GitHub is being read already."
    os.makedirs(SUITE_DIR, exist_ok=True)
    _pref_save("channel", _CHANNEL_PREF_PATH, {"channel": choice})
    with UPDATE_LOCK:
        UPDATE.update(found=None, said="", tone="", checked=0, fresh=0.0)
    log_event("Updates: the channel is %s now" % choice.capitalize())
    return 200, "Channel: %s. Press Check GitHub." % choice.capitalize()


def lib_path(name):
    path = safe_join(LIB_SUBDIRS[TOOL], name) if isinstance(name, str) and name and "\0" not in name else None
    return path if path and path.endswith(".py") and os.path.isfile(path) else None


def lib_files():
    try:
        names = [name for name in os.listdir(LIB_SUBDIRS[TOOL]) if lib_path(name)]
    except OSError:
        return []
    using = file_sha256(resolve_installed_target(COMP))
    locked, back = _locks_read().get(TOOL, set()), {(row["name"], row["sha"]): row for row in roll_rows()}
    now = _version_sort_key(VERSION)
    out = []
    for name in names:
        path = os.path.join(LIB_SUBDIRS[TOOL], name)
        sha, version, _installs, _removes = _file_meta(path)
        try:
            st = os.stat(path)
        except OSError:
            continue
        row = back.get((name, sha)) if sha != using else None
        out.append({"name": name, "version": version or "?", "size": human_size(st.st_size), "at": int(st.st_mtime),
                    "installed": sha is not None and sha == using, "locked": name in locked,
                    "back": {"at": row["left"], "conf": os.path.isfile(roll_file(row["conf"])), "newer": _version_sort_key(version) > now} if row else None,
                    "old": _version_sort_key(version) < _version_sort_key("0.9.0")})
    return sorted(out, key=lambda row: (_version_sort_key(row["version"]), row["at"]), reverse=True)


ROLL_DIR = os.path.join(STATE_DIR, "rollback")
ROLL_PATH = os.path.join(ROLL_DIR, "versions.json")
ROLL_KEPT = 3


def roll_file(name):
    return os.path.join(ROLL_DIR, os.path.basename(name) or "none")


def roll_read():
    try:
        with open(ROLL_PATH, encoding="utf-8") as fh:
            raw = json.load(fh)
    except (OSError, ValueError):
        return {}
    return raw if isinstance(raw, dict) else {}


def roll_rows():
    blank, rows = {"name": "", "sha": "", "version": "", "left": 0, "conf": "", "programs": {}, "sources": []}, roll_read().get("rows")
    return [{key: row[key] if type(row.get(key)) is type(was) else was for key, was in blank.items()}
            for row in (rows if isinstance(rows, list) else []) if isinstance(row, dict)]


def roll_keep():
    keep = roll_read().get("keep")
    return [name for name in keep if isinstance(name, str)] if isinstance(keep, list) else []


def roll_save(rows):
    locked, out, spare = _locks_read().get(TOOL, set()), rows[:1], ROLL_KEPT
    for row in rows[1:]:
        if lib_path(row["name"]) and (row["name"] in locked or spare > 0):
            out.append(row)
            spare -= row["name"] not in locked
    keep = [row["name"] for row in out]
    older = [row["name"] for row in lib_files() if row["name"] not in keep and not (row["locked"] or row["old"] or row["installed"])
             and _version_sort_key(row["version"]) < _version_sort_key(VERSION)]
    os.makedirs(ROLL_DIR, mode=0o700, exist_ok=True)
    atomic_write(ROLL_PATH, json.dumps({"rows": out, "keep": keep + older[:spare]}, sort_keys=True), mode=0o600)
    used = {os.path.basename(ROLL_PATH)} | {row["conf"] for row in out} | {kept["sha"] for row in out for kept in row["programs"].values()}
    for name in set(os.listdir(ROLL_DIR)) - used:
        os.remove(os.path.join(ROLL_DIR, name))


def roll_state():
    os.makedirs(ROLL_DIR, mode=0o700, exist_ok=True)
    with open(CONF_PATH, encoding="utf-8") as fh:
        text = fh.read()
    conf, job, programs = "settings-%s.json" % hashlib.sha256(text.encode()).hexdigest()[:16], job_load(), {}
    atomic_write(roll_file(conf), text, mode=0o600)
    for key in PROGRAMS:
        path, made = program_path(key), job["commits"].get(key)
        if made and os.path.isfile(path):
            sha = _file_sha256_uncached(path)
            if _file_sha256_uncached(roll_file(sha)) != sha:
                shutil.copyfile(path, roll_file(sha) + ".new")
                os.replace(roll_file(sha) + ".new", roll_file(sha))
            programs[key] = {"made": made, "said": job["versions"].get(key, ""), "sha": sha}
    return {"left": int(time.time()), "conf": conf, "programs": programs}


def roll_here(rows):
    target = resolve_installed_target(COMP)
    sha = file_sha256(target)
    if sha is None:
        raise OSError("this page is not installed")
    if rows and rows[0]["sha"] == sha:
        return rows
    _saved, name, _note, bad = stage_installed_copy_if_missing(COMP)
    if bad:
        raise OSError(bad)
    old = next((row for row in rows if row["sha"] == sha), {"conf": "", "programs": {}})
    return [{"name": name, "sha": sha, "version": VERSION, "left": 0, "conf": old["conf"], "programs": old["programs"], "sources": own_sources()},
            *[row for row in rows if row["sha"] != sha and row["name"] != name]]


def roll_leave():
    rows = roll_here(roll_rows())
    rows[0].update(roll_state())
    roll_save(rows)
    return rows


def roll_note():
    if file_sha256(resolve_installed_target(COMP)) is None:
        return
    try:
        was = roll_rows()
        rows = roll_here(was)
        if rows is was and not was[0]["left"]:
            return
        if rows is not was and was and not was[0]["left"]:
            was[0].update(roll_state())
        rows[0]["left"] = 0
        roll_save(rows)
    except (OSError, ValueError) as exc:
        log_event("The versions for a roll back could not be kept: %s" % exc, "warn")


def roll_start():
    if not swap_now()["running"]:
        roll_note()
        return

    def later():
        while swap_now()["running"]:
            time.sleep(1)
        roll_note()
    threading.Thread(target=later, daemon=True, name="rollback").start()


def roll_put(row, conf, say):
    job = job_load()
    for key, kept in row["programs"].items():
        if key not in PROGRAMS or not os.path.isfile(program_path(key)) or job["commits"].get(key) == kept["made"]:
            continue
        name = PROGRAMS[key]["name"]
        if _file_sha256_uncached(roll_file(kept["sha"])) == kept["sha"]:
            put_program(roll_file(kept["sha"]), program_path(key), os.geteuid())
            job["commits"][key], job["versions"][key] = kept["made"], kept["said"]
            say("Put back %s." % name)
        else:
            job["commits"][key] = "damaged"
            say("The kept copy of %s is damaged. It is built again." % name)
        job_save(job)
    if conf:
        with open(roll_file(row["conf"]), encoding="utf-8") as fh:
            atomic_write(CONF_PATH, fh.read(), mode=0o600)
        say("Put back the settings of version %s." % row["version"])


def roll_undo(rows, back, say):
    try:
        if rows:
            roll_put(rows[0], back == "then", say)
    except (OSError, ValueError) as exc:
        say("What this version used could not be put back: %s" % exc)


def roll_job(say):
    if not programs_ready():
        return ""
    old = job_load()
    new = dict(_job_blank(), action="update", running=True, started=time.time(), commits=old["commits"], versions=old["versions"])
    job_save(new)
    bad = job_spawn("update", tool=resolve_installed_target(COMP))
    if bad:
        job_save(dict(new, running=False, message=bad))
        say(bad)
        return " Its programs could not be started. Press Build again on the Install card, on the Edit tab."
    return " The hotspot restarts with the programs of that version."


def swap_blank():
    return {"running": False, "pid": 0, "started": 0, "ended": 0, "ok": False, "name": "", "version": "", "back": "", "message": ""}


def swap_now():
    swap = swap_blank()
    try:
        with open(SWAP_PATH, encoding="utf-8") as fh:
            raw = json.load(fh)
    except (OSError, ValueError):
        return swap
    if isinstance(raw, dict):
        swap.update({key: raw[key] for key, blank in swap.items() if type(raw.get(key)) is type(blank)})
    if swap["running"] and not _pid_is_job(swap["pid"], b"--swap") and (swap["pid"] or time.time() - swap["started"] > 20):
        swap.update(running=False, ok=False, message="The install stopped before it finished.")
    return swap


def swap_save(swap):
    os.makedirs(STATE_DIR, mode=0o711, exist_ok=True)
    atomic_write(SWAP_PATH, json.dumps(swap, sort_keys=True), mode=0o600)


def update_install(name, back=""):
    path = lib_path(name)
    if not path:
        return 404, NO_FILE
    row = next((row for row in lib_files() if row["name"] == name and row["back"]), None) if back else None
    if back and not row:
        return 409, "%s is not one of the versions you can roll back to." % name
    if back == "then" and not row["back"]["conf"]:
        return 409, "The settings from then are not here any more."
    if job_now()["running"]:
        return 409, "The hotspot programs are being built. Install this when that is done."
    with UPDATE_LOCK:
        if UPDATE["busy"]:
            return 409, "GitHub is being read already."
    with open(path, "rb") as fh:
        data = fh.read()
    try:
        version = file_checked(name, data)
    except GhRejected as exc:
        return 409, "%s was not installed: %s." % (name, str(exc).rstrip("."))
    with _JOB_START:
        if swap_now()["running"]:
            return 409, "An install is running."
        new = dict(swap_blank(), running=True, started=int(time.time()), name=name, version=version, back=back)
        atomic_write(step_log("update"), "", mode=0o600)
        swap_save(new)
        bad = unit_spawn(SWAP_UNIT, "--swap", path)
        if bad:
            swap_save(dict(new, running=False, message=bad))
            return 500, bad
    with UPDATE_LOCK:
        UPDATE.update(said="", tone="")
    log_event("Updates: %s %s" % ("rolling back to" if back else "installing", name))
    return 200, ("Going back to version %s. This page restarts." if back else "Installing version %s. This page restarts.") % version


def service_pid():
    done = _systemctl("show", "-p", "ActiveState,MainPID", SERVICE_NAME)
    facts = dict(line.split("=", 1) for line in done.stdout.splitlines() if "=" in line)
    return facts.get("MainPID", "0") if facts.get("ActiveState") == "active" else "0"


def page_answers():
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open("http://127.0.0.1:%d/api/health" % PORT, timeout=5) as r:
            return r.status == 200
    except (OSError, ValueError):
        return False


def page_steady():
    end = time.monotonic() + SWAP_START_SEC
    while not (service_pid() != "0" and page_answers()):
        if time.monotonic() > end:
            return "the page did not come up"
        time.sleep(1)
    pid, end = service_pid(), time.monotonic() + SWAP_STEADY_SEC
    while time.monotonic() < end:
        time.sleep(1)
        if service_pid() != pid:
            return "the page stopped again"
    return "" if page_answers() else "the page stopped answering"


def swap_in(path, say):
    say("$ python3 %s --install" % path)
    code = stream_job(["/usr/bin/python3", path, "--install"], say, lambda _text, _pct: None, timeout=600)
    return "its installer ended with error %d" % code if code else page_steady()


def swap_job(path):
    swap = dict(swap_now(), running=True, pid=os.getpid())
    swap_save(swap)

    def say(text):
        with open(step_log("update"), "a", encoding="utf-8") as fh:
            fh.write(text + "\n")
        log_event(text)

    def finish(ok, message):
        say(message)
        swap_save(dict(swap, running=False, ok=ok, ended=int(time.time()), message=message))
        return 0 if ok else 1
    _saved, old, note, bad = stage_installed_copy_if_missing(COMP)
    if bad:
        return finish(False, "Nothing was installed: %s." % bad)
    say("The version in use is kept in the library: %s." % note)
    rows = []
    try:
        rows = roll_leave()
        if swap["back"]:
            roll_put(next(row for row in rows[1:] if row["name"] == swap["name"]), swap["back"] == "then", say)
    except (OSError, ValueError, StopIteration) as exc:
        if swap["back"]:
            roll_undo(rows, swap["back"], say)
            return finish(False, "Nothing was changed: %s." % (exc or "that version is not kept any more"))
        say("What this version used could not be kept: %s" % exc)
    bad = swap_in(path, say)
    if not bad and swap["back"]:
        return finish(True, "Version %s is back.%s" % (swap["version"], roll_job(say)))
    if not bad:
        return finish(True, "Version %s is installed and running." % swap["version"])
    say("Version %s did not work: %s. Putting the old version back." % (swap["version"], bad))
    if swap["back"]:
        roll_undo(rows, swap["back"], say)
    worse = swap_in(os.path.join(LIB_SUBDIRS[TOOL], old), say)
    if worse:
        return finish(False, "Version %s did not work, and the old version did not come back either: %s." % (swap["version"], worse))
    return finish(False, "Version %s did not work: %s. The old version is back." % (swap["version"], bad))


def update_view():
    with UPDATE_LOCK:
        now = dict(UPDATE)
    channel = channel_get()
    files, found = lib_files(), None
    if now["found"] and now["channel"] == channel:
        entry = _gh_compare(dict(now["found"]))
        mine = next((row for row in files if row["name"] == entry["local_name"]), None)
        text, tone = {"update": ("Update available", "warn"), "missing": ("Not in the library", "warn"),
                      "newer_local": ("The library is newer", ""), "conflict": ("Same version, different file", "warn"),
                      "up_to_date": ("Installed", "ok") if mine and mine["installed"] else ("In the library, not installed", "warn")}[entry["status"]]
        found = {"version": entry["version"], "text": text, "tone": tone}
    bar = _xfer_snapshot().get(TOOL)
    return {"channel": channel, "follows": monitor_here(), "busy": now["busy"], "said": now["said"], "tone": now["tone"], "checked": now["checked"],
            "found": found, "bar": bar if bar and bar["phase"] == "downloading" else None, "files": files,
            "swap": dict(swap_now(), log=step_stamp("update"))}


def update_do(body):
    action, name = body.get("action"), body.get("name")
    if action in ("check", "update"):
        return update_start(action)
    if action == "channel":
        return update_channel(body.get("channel"))
    if action == "install":
        return update_install(name)
    if action == "rollback":
        return update_install(name, "then" if body.get("settings") == "then" else "keep")
    if action not in ("delete", "lock") or not lib_path(name):
        return (404, NO_FILE) if action in ("delete", "lock") else (400, "Unknown action.")
    if action == "lock":
        code, said = lib_lock_set(TOOL, name, body.get("locked") is True, body.get("confirm") is True)
        return code, said.get("message") or said["error"]
    if lib_locked(TOOL, name):
        return 409, "%s is locked." % name
    os.remove(lib_path(name))
    log_event("Updates: deleted %s from the library" % name, "warn")
    return 200, "Deleted %s." % name


def lib_view(name):
    path = lib_path(name)
    if not path:
        raise SettingsError(NO_FILE)
    with open(path, encoding="utf-8", errors="replace", newline="") as fh:
        text = fh.read()
    return {"ok": True, "name": os.path.basename(path), "path": path, "exists": True, "text": text, "mark": line_mark(text), "changed": 0}


def lib_save(name, data, mark):
    if not mark:
        code, said = _stage_library_file(TOOL, name, data)
        return code, dict(said, ok=code == 200, message=said.get("message") or said["error"])
    old = lib_view(name)
    if mark != old["mark"]:
        raise SettingsError("This file changed after you opened it. Copy your changes, then press Reload.")
    if lib_locked(TOOL, name):
        raise SettingsError("%s is locked. Take the lock off first." % name)
    try:
        file_checked(name, data)
    except GhRejected as exc:
        why = str(exc).rstrip(".")
        raise SettingsError("Not saved: %s." % why if not why.startswith("line ") else "L%s. Nothing was saved." % why[1:]) from None
    compare_before_write(old["path"], data)
    log_event("Updates: %s was changed by hand" % name)
    return 200, {"ok": True, "message": "Saved %s. Press Install on it to use it." % name}


GET_ROUTES = {"/": ("open", "get_page"), "/index.html": ("open", "get_page"),
              "/api/health": ("open", "get_health"), "/api/ping": ("open", "get_health"),
              "/api/whoami": ("open", "get_whoami"), "/api/status": ("auth", "get_status"),
              "/api/settings": ("auth", "get_settings"), "/api/system": ("auth", "get_system"),
              "/api/log": ("auth", "get_log"), "/api/install/log": ("auth", "get_install_log"),
              "/api/install/plan": ("auth", "get_install_plan"), "/api/heard": ("auth", "get_heard"),
              "/api/ids": ("auth", "get_ids"), "/api/rooms": ("auth", "get_rooms"), "/api/files": ("auth", "get_files"), "/api/file": ("auth", "get_file"),
              "/api/library/file": ("auth", "get_library_file"), "/api/library/download": ("auth", "get_library_download")}
POST_ROUTES = {"/api/login": ("open", "post_login"), "/api/logout": ("open", "post_logout"),
               "/api/settings": ("auth", "post_settings"), "/api/net": ("auth", "post_net"), "/api/favs": ("auth", "post_favs"),
               "/api/favorites-file": ("auth", "post_favorites_file"), "/api/tune": ("auth", "post_tune"), "/api/start": ("auth", "post_start"), "/api/install": ("auth", "post_install"),
               "/api/service": ("auth", "post_service"), "/api/power": ("auth", "post_power"), "/api/others": ("auth", "post_others"),
               "/api/sdtest": ("auth", "post_sdtest"), "/api/voicetest": ("auth", "post_voicetest"), "/api/echocall": ("auth", "post_echocall"), "/api/file": ("auth", "post_file"), "/api/update": ("auth", "post_update"),
               "/api/ids": ("auth", "post_ids")}
UPLOAD_PATH = "/api/library/upload"


IDS_URL = os.environ.get("DMRGATE_IDS_URL", "https://radioid.net/static/user.csv")
IDS_PATH = os.path.join(STATE_DIR, "radioid.txt")
IDS_MAX_BYTES = 64 * 1024 * 1024
IDS_LEAST = 50000
IDS_COLUMNS = ("RADIO_ID", "CALLSIGN", "FIRST_NAME", "CITY", "STATE", "COUNTRY")
IDS_AGE = (20 * 3600, 36 * 3600)
IDS_NIGHT = range(2, 6)
IDS_RETRY_SEC = 3600
IDS_QUIET_SEC = 300
IDS_CALL = re.compile(r"[A-Z0-9/-]{3,10}")
HOSTS_URL = os.environ.get("DMRGATE_HOSTS_URL", "https://www.pistar.uk/downloads/DMR_Hosts.txt")
HOSTS_PATH = os.path.join(STATE_DIR, "DMR_Hosts.txt")
HOSTS_MAX_BYTES = 1024 * 1024
HOSTS_LEAST = 50
HOST_LAND = re.compile(r"^[A-Z]{2} (?:(?:IT|UK) )?(?=\S)")
HOST_TAIL = re.compile(r"(?i)DMO|DUP|RPT|DUPLEX|SIMPLEX|MASTER|HOTSPOT|(?:DMO|DUP)?\d+")
HOST_KINDS = (("BM_", BM_NAME), ("TGIF_", "TGIF"), ("FreeDMR_", "FreeDMR"), ("FreeSTAR_", "FreeSTAR"), ("FD_ADN_", "ADN"), ("FD_AmComm_", "AmComm"),
              ("FD_US_Hamunited_", "Ham United"), ("HB_US_Quadnet_", "QuadNet"), ("DMR+_IPSC2-", "DMR+"), ("FD_", ""), ("HB_", ""))
OWN_ID_PATH = os.path.join(STATE_DIR, "own_id.txt")
ROOMS_SHOWN = 30
ROOM_ROW = re.compile(r"([0-9]{5});([ -:<-~]{4,16});([ -:<-~]*);([A-Za-z0-9.-]{1,120});([0-9]{1,5});")
NXIDS_URL = os.environ.get("DMRGATE_NXIDS_URL", "https://www.pistar.uk/downloads/NXDN.csv")
NXIDS_PATH = os.path.join(STATE_DIR, "NXDN.csv")
NXIDS_MAX_BYTES = 8 * 1024 * 1024
NXIDS_LEAST = 1000
NX_ROW = re.compile(r"([1-9][0-9]{0,4}),([A-Za-z0-9]{3,10}),")
NX_LAST = 65519
NAME_ENDS = (("nxend", "[A-Z0-9]{0,3}", "The NXDN name ending is up to 3 letters or numbers.", "NXDN", 10),
             ("m17end", "([A-Z]{2})?", "The M17 call sign ending is two letters. Leave the box empty for none.", "M17", 9))
NX_OWN_PATH = os.path.join(STATE_DIR, "nxdn_ids.csv")
NO_ROOMS = "The room list is not on this Pi yet. Press Update on the User IDs and servers card, on the Edit tab."
IDS_LOCK = threading.Lock()
IDS = {"busy": False, "said": "", "tone": "", "tried": float("-inf")}


def ids_pack(data):
    rows = csv.reader(io.TextIOWrapper(io.BytesIO(data), encoding="utf-8", errors="replace", newline=""))
    lines, last = [], 0
    try:
        head = [name.strip().upper() for name in next(rows, [])]
        at = [head.index(name) for name in IDS_COLUMNS]
        for n, row in enumerate(rows):
            if n % 2000 == 1999:
                time.sleep(0.002)
            if len(row) != len(head):
                continue
            number, call, first, city, state, country = (" ".join(row[i].split()) for i in at)
            call = call.upper()
            if not re.fullmatch(r"[1-9][0-9]{0,7}", number) or not IDS_CALL.fullmatch(call):
                continue
            where = ", ".join([part for part in (city, state) if part][:2]) or country
            lines.append((int(number), ("%s\t%s\t%s\t%s\n" % (number, call, first[:40], where[:60])).encode()))
    except (ValueError, csv.Error):
        lines = []
    if len(lines) < IDS_LEAST:
        raise GhRejected("what arrived is not the list of user IDs")
    lines.sort(key=lambda line: line[0])
    out = [b"0\t%d\t\t\n"]
    for number, line in lines:
        if number != last:
            out.append(line)
            last = number
    out[0] %= len(out) - 1
    return b"".join(out)


@functools.lru_cache(maxsize=1024)
def _ids_find(number, _stamp):
    with open(IDS_PATH, "rb") as fh:
        low, high = 0, os.fstat(fh.fileno()).st_size
        while low < high:
            middle = (low + high) // 2
            if middle:
                fh.seek(middle - 1)
                fh.readline()
            else:
                fh.seek(0)
            line = fh.readline()
            have = int(line.split(b"\t", 1)[0]) if line else number + 1
            if have == number:
                return tuple(line.decode("utf-8", "replace").rstrip("\n").split("\t")[1:4])
            if have < number:
                low = fh.tell()
            else:
                high = middle
    return None


def ids_find(number):
    try:
        info = os.stat(IDS_PATH)
        return _ids_find(int(number), (info.st_mtime_ns, info.st_size))
    except (OSError, ValueError):
        return None


def ids_who(text):
    if not re.fullmatch(r"[0-9]{6,9}", text):
        return None
    return ids_find(text) or (ids_find(text[:7]) if len(text) == 9 else None)


def ids_name(call):
    found = ids_who(call["from"])
    if found:
        call.update({"id": call["from"], "from": found[0], "name": found[1], "where": found[2]})


def host_groups(labels):
    words = [re.sub(r"-(DM|DU)", r" \1", HOST_LAND.sub("", label)).split() for label in labels]
    alike = collections.defaultdict(list)
    for row in words:
        alike[row[0].lower()].append(row)
    out = []
    for row in words:
        mates = alike[row[0].lower()]
        same = [col[0] for col in takewhile(lambda col: len(set(col)) == 1, zip(*mates))] or row[:1]
        while len(same) > 1 and HOST_TAIL.fullmatch(same[-1]):
            same.pop()
        name = re.sub(r"[|\[\]#;=]", "", " ".join(same))[:24].strip()
        out.append(next((known for known in MAIN_NETS if known.lower() in (name.lower(), row[0].lower())), name or "Others"))
    return out


def hosts_read(text):
    rows = OrderedDict()
    for line in text.splitlines():
        part = line.split()
        head, net = next(((head, net) for head, net in HOST_KINDS if line.startswith(head)), ("", ""))
        if not head or len(part) != 5:
            continue
        try:
            address = _norm_net({"name": "x", "address": ("%s:%s" % (part[2], part[4])).lower(), "password": "-", "url": ""})["address"]
        except ValueError:
            continue
        own = net in (BM_NAME, "TGIF") or not 4 <= len(part[3]) <= 64 or not part[3].isascii() or not part[3].isprintable()
        rows.setdefault(address, [address, net, part[0][len(head):].replace("_", " ").strip()[:60] or address, "" if own else part[3]])
    small = [row for row in rows.values() if not row[1]]
    for row, name in zip(small, host_groups([row[2] for row in small])):
        row[1] = name
    return list(rows.values())


@functools.lru_cache(maxsize=1)
def _hosts_file(_stamp):
    with open(HOSTS_PATH, encoding="utf-8", errors="replace") as fh:
        return hosts_read(fh.read(HOSTS_MAX_BYTES))


def file_stamp(path):
    try:
        info = os.stat(path)
    except OSError:
        return ""
    return "%d-%d" % (info.st_mtime_ns, info.st_size)


def hosts_mark():
    return file_stamp(HOSTS_PATH)


def hosts_now():
    mark = hosts_mark()
    try:
        return _hosts_file(mark) if mark else []
    except OSError:
        return []


def hosts_get():
    data = _gh_fetch_impl(HOSTS_URL, HOSTS_MAX_BYTES)
    if len(hosts_read(data.decode("utf-8", "replace"))) < HOSTS_LEAST:
        raise GhRejected("what arrived is not the list of servers")
    os.makedirs(STATE_DIR, exist_ok=True)
    atomic_write(HOSTS_PATH, data, mode=0o644, new_mode=0o644)
    return "%d servers" % len(hosts_now())


def ysf_rooms(text):
    rows = OrderedDict()
    for line in text.splitlines():
        found = ROOM_ROW.match(line)
        if found and 0 < int(found.group(5)) < 65536 and int(found.group(1)) != int(OFF_TG):
            number, name, about, host, port = found.groups()
            name = name.strip()
            rows.setdefault(str(int(number)), (number, name, about.strip(), host.lower(), int(port), name[:2].lower() if name[2:3] == "-" else ""))
    return rows


def json_rooms(text):
    rows = OrderedDict()
    try:
        found = json.loads(text)["reflectors"]
    except (ValueError, KeyError, TypeError, RecursionError):
        return rows
    for row in found if isinstance(found, list) else ():
        if not isinstance(row, dict) or type(row.get("designator")) is not int or type(row.get("port")) is not int:
            continue
        number, port, by = row["designator"], row["port"], fold_text(row.get("sponsor"))
        land = _text(row.get("country"), 2).lower()
        try:
            host = str(ipaddress.IPv4Address(row.get("ipv4")))
        except ValueError:
            continue
        if 0 < number <= 65535 and 0 < port < 65536 and str(number) != OFF_TG:
            name = fold_text(row.get("name"))
            rows.setdefault(str(number), (str(number), name or by or "Room %d" % number, ", ".join(filter(None, (name and by, land.upper()))), host, port, land))
    return rows


def fold_text(value):
    text = unicodedata.normalize("NFKD", _text(value, 60)).encode("ascii", "ignore").decode()
    return " ".join(re.sub(r"[^ -~]|[|\[\]#;=\"]", " ", text).split())


def named_rooms(bridge, text):
    rows = OrderedDict()
    for line in text.splitlines():
        found = bridge.words.row.match(line)
        if found and 0 < int(found.group(3) or 1) < 65536:
            name, host, port = found.groups()
            rows.setdefault(name, (room_num(bridge, name + " A"), name, host.lower(), host.lower(), int(port or 0), ""))
    return rows


ROOM_READERS = {YSF.name: ysf_rooms, NXDN.name: json_rooms, P25.name: json_rooms, **{bridge.name: functools.partial(named_rooms, bridge) for bridge in BRIDGES if bridge.words}}


@functools.lru_cache(maxsize=len(BRIDGES))
def _rooms_file(name, _stamp):
    with open(bridge_named(name).path, encoding="utf-8", errors="replace") as fh:
        return ROOM_READERS[name](fh.read(HOSTS_MAX_BYTES))


def rooms_now(bridge):
    mark = file_stamp(bridge.path)
    try:
        return _rooms_file(bridge.name, mark) if mark else {}
    except OSError:
        return {}


def named_all(bridge):
    own = {row["call"]: (str(ROOM_FIRST + (STAR_OWN + row["at"]) * 26), row["call"], "your repeater", row["host"], 0, "") for row in repeaters()} if bridge is DSTAR else {}
    return {**rooms_now(bridge), **own}


def room_find(bridge, tg):
    if not bridge.words or tg == ROOM_ECHO[0]:
        return ROOM_ECHO if bridge.words else rooms_now(bridge).get(tg)
    name = room_text(bridge, tg)
    row = named_all(bridge).get(name[:-2])
    return row and (tg, name, *row[2:])


def rooms_get(bridge):
    parts = [_gh_fetch_impl(url, HOSTS_MAX_BYTES) for url in bridge.url.split()]
    if any(len(ROOM_READERS[bridge.name](data.decode("utf-8", "replace"))) < bridge.least for data in parts):
        raise GhRejected("what arrived is not the list of %s rooms" % bridge.mode)
    os.makedirs(STATE_DIR, exist_ok=True)
    atomic_write(bridge.path, b"\n".join(parts), mode=0o644, new_mode=0o644)
    return "%s %s rooms" % (format(len(rooms_now(bridge)), ","), bridge.mode)


def named_view(bridge, words):
    letter = words.pop().upper() if len(words) > 1 and re.fullmatch("[a-z]", words[-1]) else ""
    hits = [row for row in (ROOM_ECHO, *named_all(bridge).values()) if words and all(word in " ".join(row[1:3]).lower() for word in words)]
    hits.sort(key=lambda row: words[0] not in (row[1].lower(), row[1][4:].lower()))
    rows = [row if row is ROOM_ECHO or not letter else (room_num(bridge, row[1] + " " + letter), row[1] + " " + letter, *row[2:]) for row in hits]
    return {"ok": True, "total": len(rooms_now(bridge)), "found": len(hits), "letters": not letter and hits != [ROOM_ECHO], "rooms": [list(row[:3]) for row in rows[:ROOMS_SHOWN]]}


def rooms_view(asked, bridge):
    words = _text(asked, 40).lower().split()
    if bridge.words:
        return named_view(bridge, words)
    fits = lambda row, word: row[5] == word if re.fullmatch("[a-z]{2}", word) else word in " ".join(row[:3]).lower()
    hits = [row for row in rooms_now(bridge).values() if words and all(fits(row, word) for word in words)]
    hits.sort(key=lambda row: [str(int(row[0]))] != words)
    return {"ok": True, "total": len(rooms_now(bridge)), "found": len(hits), "rooms": [[str(int(row[0])), row[1], row[2]] for row in hits[:ROOMS_SHOWN]]}


def rooms_json(settings, bridge):
    if bridge is DSTAR:
        return json.dumps({"reflectors": [{"name": row[1], "reflector_type": row[1][:3], "ipv4": row[3]} for row in rooms_now(bridge).values()] +
                           [{"name": row["call"], "reflector_type": row["link"], "ipv4": None, "host": row["host"]} for row in settings["repeaters"] if row["host"]]}) + "\n"
    if bridge is M17:
        return "".join("%s %s %d\n" % (row[1], row[3], row[4]) for row in rooms_now(bridge).values())
    mine = [row for row in settings["favs"] + settings["tunes"] if row["net"] == bridge.name]
    nums = {row.get("num") or row.get("tg") for row in mine} - {OFF_TG}
    rows = [room_find(bridge, num) for num in sorted(filter(str.isdigit, nums), key=int)]
    if bridge is not YSF:
        return json.dumps({"reflectors": [{"designator": int(row[0]), "name": row[1], "port": row[4], "ipv4": row[3], "ipv6": None} for row in filter(None, rows)]}, indent=1) + "\n"
    return json.dumps({"reflectors": [{"designator": number, "country": name[:2], "name": name[3:], "use_xx_prefix": False, "user_count": "000",
                                       "description": about or name, "port": port, "ipv4": host, "ipv6": None}
                                      for number, name, about, host, port, _land in filter(None, rows)]}, indent=1) + "\n"


def rooms_about(settings, bridge):
    if not bridge:
        return None
    return {"mode": bridge.mode, "what": bridge.what, "digits": bridge.digits, "count": len(rooms_now(bridge)), "list": bridge.lists[0], "sample": bridge.sample, "names": bool(bridge.words), "own": nx_own(settings["radio"]) if bridge is NXDN else None, "repeaters": settings["repeaters"] if bridge is DSTAR else None, "tone": settings["tone"] if bridge is DSTAR else None, "level": settings["levels"].get(bridge.name), "help": settings["helps"].get(bridge.name)}


def room_name(radio, key):
    return radio["call"] + ("-" + radio[key] if radio[key] else "")


def nx_ids(settings):
    return NX_OWN_PATH if settings["radio"]["nxid"] else NXIDS_PATH if os.path.exists(NXIDS_PATH) else "/dev/null"


def nx_write(settings):
    radio, data = settings["radio"], b""
    if not radio["nxid"]:
        drop_files([NX_OWN_PATH])
        return
    with contextlib.suppress(FileNotFoundError), open(NXIDS_PATH, "rb") as fh:
        data = fh.read().rstrip(b"\r\n") + b"\n"
    atomic_write(NX_OWN_PATH, data + ("%s,%s,\n" % (radio["nxid"], radio["call"])).encode(), mode=0o644, skip_same=True)


@functools.lru_cache(maxsize=1)
def _nx_find(call, nxid, _stamp):
    with open(NXIDS_PATH, encoding="utf-8", errors="replace") as fh:
        rows = [found.groups() for found in map(NX_ROW.match, fh) if found]
    return next((int(num) for num, who in reversed(rows) if who.upper() == call), 0), next((who.upper() for num, who in reversed(rows) if num == nxid), "")


def nx_own(radio):
    mark, typed = file_stamp(NXIDS_PATH), int(radio["nxid"] or 0)
    if not radio["call"] or not radio["id"] or not (mark or typed):
        return None
    last = int(radio["id"][-5:])
    try:
        mine, who = _nx_find(radio["call"], radio["nxid"], mark) if mark else (0, "")
    except OSError:
        return None
    return {"id": typed or mine or (last if 0 < last <= NX_LAST else NX_LAST), "listed": bool(mine), "typed": bool(typed), "name": room_name(radio, "nxend"), "taken": who if who != radio["call"] else ""}


def nxids_get():
    data = _gh_fetch_impl(NXIDS_URL, NXIDS_MAX_BYTES)
    count = sum(1 for line in data.decode("utf-8", "replace").splitlines() if NX_ROW.match(line))
    if count < NXIDS_LEAST:
        raise GhRejected("what arrived is not the list of NXDN IDs")
    os.makedirs(STATE_DIR, exist_ok=True)
    atomic_write(NXIDS_PATH, data, mode=0o644, new_mode=0o644)
    if settings_now()["radio"]["nxid"]:
        nx_write(settings_now())
    return "%s NXDN IDs" % format(count, ",")


def ids_get():
    with _xfer_for("ids", "user.csv"):
        data = _gh_fetch_impl(IDS_URL, IDS_MAX_BYTES)
    packed = ids_pack(data)
    os.makedirs(STATE_DIR, exist_ok=True)
    atomic_write(IDS_PATH, packed, mode=0o644, new_mode=0o644)
    return "%s user IDs" % format(int(ids_find(0)[0]), ",")


LISTS = OrderedDict([("hosts", ("pistar.uk", HOSTS_PATH, lambda: hosts_get())), ("rooms", ("pistar.uk", YSF.path, lambda: rooms_get(YSF))),
                     ("nxrooms", ("pistar.uk", NXDN.path, lambda: rooms_get(NXDN))), ("nxids", ("pistar.uk", NXIDS_PATH, lambda: nxids_get())),
                     ("p25rooms", ("pistar.uk", P25.path, lambda: rooms_get(P25))),
                     ("dstarrooms", ("pistar.uk", DSTAR.path, lambda: rooms_get(DSTAR))), ("m17rooms", ("pistar.uk", M17.path, lambda: rooms_get(M17))),
                     ("ids", ("radioid.net", IDS_PATH, lambda: ids_get()))])


def lists_used():
    return [name for name in LISTS if all(bridge_wanted(settings_now(), bridge) for bridge in BRIDGES if name in bridge.lists)]


def lists_here():
    return [name for name, (_site, path, _work) in LISTS.items() if os.path.exists(path)]


def ids_run(names):
    got, bad = [], []
    for site, _path, work in (LISTS[name] for name in names):
        try:
            got.append(work())
        except GhRejected as exc:
            bad.append("%s: %s" % (site, str(exc).split(" -- check the repo")[0].replace("GitHub", site).rstrip(".")))
        except Exception as exc:
            bad.append("%s: %s: %s" % (site, type(exc).__name__, exc))
    said = " ".join(([_spell(got) + " are here."] if got else []) + ["Not updated, %s." % why for why in bad])
    with IDS_LOCK:
        IDS.update(busy=False, said=said, tone="bad" if bad else "ok")
    log_event("User IDs and servers: %s" % said, "err" if bad else "ok")


def ids_start(names=None):
    if names is None:
        names = [name for name in LISTS if name in lists_used() + lists_here()]
    with IDS_LOCK:
        if IDS["busy"]:
            return 409, "The lists are on their way already."
        IDS.update(busy=True, said="", tone="", tried=time.monotonic())
    threading.Thread(target=ids_run, args=(names,), daemon=True, name="ids").start()
    return 200, "Getting the lists from %s." % _spell(list(OrderedDict.fromkeys(LISTS[name][0] for name in names)))


def ids_at():
    at = [0]
    for name in lists_here():
        with contextlib.suppress(OSError):
            at.append(int(os.stat(LISTS[name][1]).st_mtime))
    return min(at[1:] or at)


def ids_due():
    settings, at, now = settings_now(), ids_at(), time.time()
    if not settings["ids_daily"] or not at or IDS["busy"] or time.monotonic() - IDS["tried"] < IDS_RETRY_SEC:
        return False
    old = now - at
    if not (old > IDS_AGE[1] or (old > IDS_AGE[0] and time.localtime(now).tm_hour in IDS_NIGHT)):
        return False
    seen = WATCH.refresh(settings["radio"]["limit"])
    return not seen["now"] and not [call for call in seen["calls"] if now - call["at"] < IDS_QUIET_SEC]


def ids_keep():
    if ids_due():
        log_event("User IDs: daily update")
        ids_start(lists_here())


def ids_view():
    with IDS_LOCK:
        now = dict(IDS)
    at, count, bar, nets = ids_at(), ids_find(0), _xfer_snapshot().get("ids"), collections.Counter(row[1] if row[1] in MAIN_NETS else "Others" for row in hosts_now())
    return {"ok": True, "busy": now["busy"], "said": now["said"], "tone": now["tone"], "at": at, "count": int(count[0]) if count else 0,
            "hosts": sum(nets.values()), "nets": sorted(nets.items(), key=lambda row: (row[0] == "Others", -row[1], row[0])),
            "rooms": [[bridge.mode, len(rooms_now(bridge))] for bridge in BRIDGES if bridge.lists[0] in lists_used() + lists_here()], "daily": settings_now()["ids_daily"], "bar": bar if now["busy"] and bar and bar["phase"] == "downloading" else None}


def ids_do(body):
    action = body.get("action")
    if action == "get":
        return ids_start()
    if action == "want" and body.get("name") in ("hosts", *[bridge.lists[0] for bridge in BRIDGES]):
        names = next((bridge.lists for bridge in BRIDGES if body["name"] in bridge.lists), (body["name"],))
        return 200, "The list is here." if body["name"] in lists_here() else ids_start(names)[1]
    if action == "daily" and isinstance(body.get("on"), bool):
        change_settings(lambda new: new.update(ids_daily=body["on"]))
        return 200, "The lists are renewed once a day, at night." if body["on"] else "The lists stay as they are until you press Update."
    if action != "remove":
        return 400, "Unknown action."
    if IDS["busy"]:
        return 409, "The lists are on their way. Try again when they are here."
    for path in [LISTS[name][1] for name in LISTS if name in ("hosts", "ids") or name not in lists_used()]:
        with contextlib.suppress(FileNotFoundError):
            os.remove(path)
    with IDS_LOCK:
        IDS.update(said="", tone="")
    log_event("User IDs and servers: the lists were removed", "warn")
    return 200, "The lists are removed."


class Handler(BaseHTTPRequestHandler):
    server_version = "dmrgate/" + VERSION
    sys_version = ""
    protocol_version = "HTTP/1.0"
    timeout = 60

    def log_message(self, fmt, *args):
        pass

    def _peer(self):
        return self.client_address[0] if self.client_address else "?"

    def _proxied(self):
        return bool(self.headers is not None and any(h in self.headers for h in _PROXY_HEADERS))

    def _wan(self):
        return self._proxied() or not _is_lan(self._peer())

    def _ip(self):
        ip = _parse_ip(self._peer())
        return str(ip) if ip is not None else self._peer()

    def _secure(self):
        return tls_secure(self.connection, self.headers, self._proxied())

    def _wan_refused(self):
        if settings_now()["server"]["allow_wan"] or not self._wan():
            return False
        self._json(403, {"ok": False, "message": "DMR_1701_Gateway is not open to the internet (allow_wan is off)."})
        return True

    def _tokens(self):
        return sess_tokens_from(self.headers.get("Cookie", ""), _SESSION_COOKIE_NAME)

    def _cookie(self, token, max_age, clear=False):
        secure = self._secure()
        return sess_cookies_set(_SESSION_COOKIE_NAME, token, max_age, secure,
                                clear or (secure and not self._wan()))

    def _authed(self, touch=True):
        tokens = self._tokens()
        for token in tokens or [""]:
            if _check_session(token, touch):
                renew = getattr(_sess_local, "renew", 0)
                if touch and not renew and len(tokens) > 1:
                    renew = _SESS_POLICY["idle"]
                if renew:
                    self._renew = self._cookie(token, renew)
                return True
        return False

    def _head(self, code, ctype, length=None, extra=None):
        self.send_response(code)
        extra = dict(extra or {})
        renew = self.__dict__.pop("_renew", None)
        if renew and "Set-Cookie" not in extra:
            extra["Set-Cookie"] = renew
        self.send_header("Content-Type", ctype)
        if length is not None:
            self.send_header("Content-Length", str(length))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        for k, v in extra.items():
            for item in (v if isinstance(v, list) else [v]):
                self.send_header(k, item)
        self.end_headers()

    def _zipped(self, body, extra):
        if len(body) < ZIP_MIN or "gzip" not in (self.headers.get("Accept-Encoding") or "").lower():
            return body, extra
        z = zlib.compressobj(6, zlib.DEFLATED, 16 + zlib.MAX_WBITS)
        return z.compress(body) + z.flush(), dict(extra or {}, **{"Content-Encoding": "gzip", "Vary": "Accept-Encoding"})

    def _json(self, code, obj, extra=None):
        body, extra = self._zipped(json.dumps(obj, separators=(",", ":")).encode("utf-8"), extra)
        self._head(code, "application/json", len(body), extra)
        self.wfile.write(body)

    def _say(self, code, message):
        self._json(code, {"ok": code == 200, "message": message})

    def _read_json(self):
        try:
            n = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            return None
        if n < 0 or n > MAX_JSON_BYTES:
            return None
        raw = self.rfile.read(n) if n else b""
        if not raw:
            return {}
        try:
            body = json.loads(raw.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return None
        return body if isinstance(body, dict) else None

    def _fail(self, exc):
        log_event("Request %s %s failed: %s: %s" % (self.command, self.path, type(exc).__name__, exc), "err")
        try:
            self._say(500, "DMR_1701_Gateway hit an internal error. The log has details.")
        except OSError:
            pass

    def do_GET(self):
        try:
            self._do_get()
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as exc:
            self._fail(exc)

    def do_POST(self):
        try:
            self._do_post()
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as exc:
            self._fail(exc)

    def _guard(self, need):
        if need == "open" or self._authed():
            return True
        self._say(401, "Log in first.")
        return False

    def _do_get(self):
        if self._wan_refused():
            return
        path = urllib.parse.urlsplit(self.path).path
        need, name = GET_ROUTES.get(path, ("auth", ""))
        if self._guard(need):
            getattr(self, name)() if name else self._say(404, "Not found.")

    def _do_post(self):
        if self._wan_refused():
            return
        path = urllib.parse.urlsplit(self.path).path
        if path == UPLOAD_PATH:
            self.post_library_upload()
            return
        body = self._read_json()
        if self.headers.get("X-Requested-With") != "XMLHttpRequest":
            self._say(403, "Missing X-Requested-With header.")
            return
        if body is None:
            self._say(400, "Bad JSON body.")
            return
        need, name = POST_ROUTES.get(path, ("auth", ""))
        if self._guard(need):
            getattr(self, name)(body) if name else self._say(404, "Not found.")

    def get_page(self):
        nonce = secrets.token_urlsafe(18)
        body, extra = self._zipped(render_page(nonce), {"Content-Security-Policy": _csp(nonce)})
        self._head(200, "text/html; charset=utf-8", len(body), extra)
        self.wfile.write(body)

    def get_health(self):
        self._json(200, {"ok": True})

    def get_whoami(self):
        authed = self._authed(touch=False)
        self._json(200, {"ok": True, "auth": authed, "version": VERSION if authed else ""})

    def get_status(self):
        self._json(200, status_view())

    def get_settings(self):
        self._json(200, settings_view())

    def get_system(self):
        self._json(200, system_view())

    def _query(self, name):
        return urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get(name, [""])[0]

    def get_heard(self):
        self._json(200, heard_view(self._query("all") == "1"))

    def get_log(self):
        which = self._query("which")
        text = log_view(which)
        if text is None:
            self._say(400, "Pick Radio, Networks, %s or This page." % ", ".join(bridge.mode for bridge in BRIDGES))
        else:
            self._json(200, {"ok": True, "text": text, "sliders": next((slider_text(bridge) for bridge in BRIDGES if bridge.keys[0] == which), "")})

    def get_files(self):
        self._json(200, files_view())

    def get_file(self, view=file_view):
        try:
            self._json(200, view(self._query("name")))
        except SettingsError as exc:
            self._say(400, str(exc))

    def get_library_file(self):
        self.get_file(lib_view)

    def get_library_download(self):
        path = lib_path(self._query("name"))
        if not path:
            self._say(404, NO_FILE)
            return
        with open(path, "rb") as fh:
            data = fh.read()
        self._head(200, "text/x-python; charset=utf-8", len(data), {"Content-Disposition": 'attachment; filename="%s"' % re.sub(r"[^A-Za-z0-9._-]", "_", os.path.basename(path))})
        self.wfile.write(data)

    def post_library_upload(self):
        self.close_connection = True
        if self.headers.get("X-Requested-With") != "XMLHttpRequest":
            self._say(403, "Missing X-Requested-With header.")
            return
        if not self._guard("auth"):
            return
        size = self.headers.get("Content-Length", "")
        if not size.isdigit() or not 0 < int(size) <= MAX_UPLOAD_BYTES:
            self._say(400, "The file is empty or larger than %d MB." % (MAX_UPLOAD_BYTES >> 20))
            return
        data = self.rfile.read(int(size))
        if len(data) != int(size):
            self._say(400, "The file did not arrive whole. Try again.")
            return
        try:
            code, said = lib_save(self._query("name"), data, self._query("mark"))
        except SettingsError as exc:
            code, said = 400, {"ok": False, "message": str(exc)}
        self._json(code, said)

    def get_install_log(self):
        step = self._query("step")
        if step not in STEPS and step not in ("reset", "update"):
            self._say(400, "Pick a step.")
        else:
            self._json(200, {"ok": True, "text": _job_log(step_log(step))})

    def get_install_plan(self):
        self._json(200, reset_plan())

    def post_login(self, body):
        ip = self._ip()
        wan = self._wan()
        wait = _lockout_remaining(ip, wan)
        if wait > 0:
            self._say(429, "Too many attempts. Try again in %d s." % (int(wait) + 1))
            return
        pw = body.get("password", "")
        if not isinstance(pw, str) or not pw or len(pw) > 512:
            self._say(400, "Type the root password.")
            return
        if _verify_root_password(pw):
            _record_success(ip)
            token, age = _issue_session()
            log_event("Login from %s" % ip, "ok")
            self._json(200, {"ok": True}, {"Set-Cookie": self._cookie(token, age)})
        else:
            _record_failure(ip, wan)
            log_event("Failed login from %s" % ip, "warn")
            self._say(401, "Wrong password.")

    def post_logout(self, body):
        _revoke_all_sessions()
        self._json(200, {"ok": True}, {"Set-Cookie": self._cookie("", 0, True)})

    def _save(self, work, body):
        try:
            code, message = work(body)
        except SettingsError as exc:
            code, message = 400, str(exc)
        except OSError as exc:
            log_event("Settings: write failed: %s" % exc, "err")
            code, message = 500, "The settings could not be written."
        self._say(code, message)

    def get_ids(self):
        self._json(200, ids_view())

    def get_rooms(self):
        self._json(200, rooms_view(self._query("q"), bridge_named(self._query("net")) or YSF))

    def post_ids(self, body):
        self._save(ids_do, body)

    def post_settings(self, body):
        self._save(save_settings, body)

    def post_net(self, body):
        self._save(save_net, body)

    def post_favs(self, body):
        self._save(save_favs, body)

    def post_favorites_file(self, body):
        self._save(load_conf, body)

    def post_file(self, body):
        self._save(file_save, body)

    def post_update(self, body):
        self._save(update_do, body)

    def post_tune(self, body):
        self._save(tune_cycle, body)

    def post_start(self, body):
        self._save(start, body)

    def post_install(self, body):
        action = body.get("action")
        if action == "stop":
            self._say(*job_stop())
        elif action in ("install", "update", "rebuild", "reset"):
            self._say(*job_start(action))
        elif action == "slow":
            self._say(*slow_set(body.get("slow")))
        else:
            self._say(400, "Pick Install, Stop or Reset.")

    def post_service(self, body):
        self._say(*service_action(str(body.get("unit", "")), str(body.get("action", ""))))

    def post_others(self, body):
        self._say(*other_switch(body.get("key"), body.get("on")))

    def post_power(self, body):
        if body.get("confirm") is not True:
            self._say(400, "Confirm it first.")
            return
        done = system_power(str(body.get("action", "")), self._ip())
        self._say(200 if done["ok"] else 400, done.get("message") or done["error"])

    def post_sdtest(self, body):
        self._say(*sd_test_start())

    def post_voicetest(self, body):
        self._say(*voice_test_start())

    def post_echocall(self, body):
        self._say(*echo_start())


_FONTS = r"""@font-face{font-family:"Readex Pro";font-style:normal;font-weight:400;font-display:swap;src:url(data:font/woff2;base64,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) format("woff2")}
@font-face{font-family:"Readex Pro";font-style:normal;font-weight:700;font-display:swap;src:url(data:font/woff2;base64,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) format("woff2")}"""


PAGE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>DMR_1701_Gateway</title>
<style nonce="__NONCE__">__FONTS__
:root{
  --bg:#0d1117;--surface:#161e2e;--surface2:#1e2a3f;
  --border:#2e4060;--border2:#3a5278;
  --amber:#ffd040;--amber-dim:#6b4800;
  --green:#00ffb0;--green-dim:#005538;
  --red:#ff5c74;--red-dim:#8a1a30;
  --blue:#22d4ff;--blue-dim:#0f5a86;
  --purple:#d466ff;--orange:#ffaa22;--lime:#d4ff00;--pink:#ff44cc;
  --text:#ffffff;--soft:#a9bbd0;--head:#131c2d;--text-bright:#ffffff;--muted:#a9bbd0;
  --sans:"Readex Pro",Arial,Helvetica,sans-serif;
  --mono:ui-monospace,Menlo,Consolas,"DejaVu Sans Mono",monospace;
  --fs-xs:.66rem;--fs-sm:.72rem;--fs-base:.8rem;--fs-md:.9rem;--fs-lg:1rem;--fs-logo:1.21rem;
  color-scheme:dark;
}
button,input,select{font-family:var(--sans)}
textarea,pre,code{font-family:var(--mono)!important}
*{box-sizing:border-box;min-width:0}
[hidden]{display:none!important}
body{margin:0;background:var(--bg);color:var(--text);font-family:var(--sans);font-size:15px;line-height:1.45;min-height:100vh}
::-webkit-scrollbar{width:8px;height:8px}
::-webkit-scrollbar-thumb{background:var(--border2);border-radius:2px}
@media (prefers-reduced-motion:reduce){*,*::before,*::after{animation:none!important;transition:none!important}}
button:focus-visible,textarea:focus-visible,input:focus-visible,select:focus-visible,pre:focus-visible,summary:focus-visible{outline:2px solid var(--amber);outline-offset:2px}
header{display:flex;align-items:center;gap:12px;padding:10px max(16px,env(safe-area-inset-right)) 10px max(16px,env(safe-area-inset-left));background:linear-gradient(90deg,#0f1a2e,#161e2e 50%,#0f1a2e);border-bottom:2px solid var(--amber)}
header .id{flex:1 1 auto}
header h1{margin:0;font-size:var(--fs-logo);font-weight:400;letter-spacing:.06em;white-space:nowrap;color:var(--amber);text-shadow:0 0 10px rgba(255,208,64,.6)}
header .who{font-size:13px;color:var(--amber);white-space:nowrap;min-height:1.4em}
header .up{text-align:right;white-space:nowrap;font-size:13px;line-height:1.5}
header .up div:first-child{color:var(--amber)}
.btn{font-size:14px;font-weight:700;letter-spacing:.05em;text-transform:uppercase;color:var(--text);background:transparent;border:1px solid var(--border2);border-radius:4px;padding:0 16px;min-height:44px;min-width:max-content;cursor:pointer;white-space:nowrap}
.btn:hover:not(:disabled){filter:brightness(1.35);background:rgba(255,255,255,.05)}
.btn:disabled{opacity:.45;cursor:default}
.btn.blue{color:var(--blue);border-color:var(--blue-dim)}
.btn.red{color:var(--red);border-color:var(--red-dim)}
.btn.amber{color:var(--amber);border-color:var(--amber-dim)}
.btn.green{color:var(--green);border-color:#00704a}
.btn.small{font-size:13px;padding:0 12px}
#logout{text-transform:none;letter-spacing:0;font-weight:400;padding:0 12px}
main{max-width:1180px;margin:0 auto;padding:14px 16px 72px}
nav{display:flex;gap:clamp(2px,.5vw,5px)}
html:not(.phone){--pin:calc(var(--hh,0px) + var(--nh,0px));scroll-padding:calc(var(--pin) + 8px) 0 8px}
html:not(.phone):has(#p-gateway:not([hidden])){scroll-padding-top:calc(var(--pin) + var(--ah,0px) + var(--fh,0px) + 26px)}
html:not(.phone):has(:is(#p-system,#p-edit):not([hidden])){scroll-padding-top:calc(var(--pin) + var(--bh,0px) + 14px)}
html:not(.phone):has(#p-gateway:not([hidden])){scroll-padding-bottom:calc(var(--kh,0px) + 18px)}
html:not(.phone):has(#p-edit:not([hidden]) #savebar.dirty){scroll-padding-bottom:calc(var(--bar,70px) + 8px)}
html:not(.phone):has(:is(#favcard,.pwrbar) :focus){scroll-padding:0}
html:not(.phone) header{position:sticky;top:0;z-index:11}
html:not(.phone) nav{position:sticky;top:calc(var(--hh,0px) - 1px);z-index:10;margin-top:-8px;padding-top:8px;background:var(--bg);box-shadow:0 1px var(--border2)}
html:not(.phone) #air{position:sticky;top:calc((var(--pin) + 6px)/var(--z,1));z-index:4;box-shadow:0 0 0 6px var(--surface)}
html:not(.phone) #notes{position:sticky;bottom:10px;z-index:3}
html:not(.phone) .pwrbar{position:sticky;top:calc((var(--pin) + 6px)/var(--z,1));z-index:4;box-shadow:0 0 0 6px var(--surface)}
html:not(.phone) #favcard{position:sticky;top:calc((var(--pin) + var(--ah,0px) + 12px - var(--th,0px))/var(--zs,1));z-index:3;box-shadow:0 0 0 6px var(--surface)}
html:not(.phone) #listbar{position:sticky;top:calc((var(--pin) + var(--ah,0px) + var(--fh,0px) + 20px)/var(--z,1));z-index:2}
html:not(.phone) #hcard>.cardhead{position:sticky;top:calc((var(--pin) + var(--ah,0px) + var(--fh,0px) + var(--lh,0px) + 20px)/var(--zs,1));z-index:1}
@media (max-width:620px) and (max-height:700px),(max-height:560px){
  html:not(.phone){--fh:0px!important}
  html:not(.phone) #favcard{position:static}
}
@media (max-width:759px),(max-height:760px){html:not(.phone) #listbar,html:not(.phone) #hcard>.cardhead{position:static}}
@media (max-height:500px){
  html:not(.phone) body:has(#p-edit:not([hidden]) #savebar.dirty) nav{position:static}
  html:not(.phone){--pin:var(--nh,0px)}
  html:not(.phone):has(#p-edit:not([hidden]) #savebar.dirty){--pin:0px}
  html:not(.phone){--ah:0px!important;--bh:0px!important}
  html:not(.phone) :is(header,#air,.pwrbar){position:static}
  html:not(.phone) nav{top:0}
}
nav button{min-height:44px;padding:0 18px;font-size:15px;font-weight:700;letter-spacing:.06em;text-transform:uppercase;color:var(--text);background:var(--surface2);border:1px solid var(--border2);border-bottom:0;border-radius:5px 5px 0 0;cursor:pointer}
nav button[aria-selected=true]{color:var(--blue);border-color:var(--blue);background:rgba(34,212,255,.16)}
.panel{background:var(--surface);border:1px solid var(--border2);border-radius:0 5px 5px 5px;padding:16px;display:flex;flex-direction:column;gap:16px}
.cols{display:flex;flex-wrap:wrap;gap:16px;align-items:flex-start}
.col{display:flex;flex-direction:column;gap:16px}
.cols>.col{flex:1 1 340px}
.sum{flex:0 1 auto;font-size:13px;color:var(--soft);text-align:right;overflow-wrap:anywhere}.sum.bad{color:var(--red)}.sum.warn{color:var(--amber)}
.card{background:var(--bg);border:1px solid var(--border);border-radius:5px;overflow:hidden}
.card h2,.cardhead{margin:0;padding:12px 16px;font-size:15px;font-weight:700;color:var(--blue);border-bottom:1px solid var(--border);background:var(--head)}
.cardhead{display:flex;flex-wrap:wrap;align-items:center;gap:8px;padding:8px 16px}
.cardhead h2{flex:1 1 90px;padding:0;border:0;background:none}
.body{padding:16px;display:flex;flex-direction:column;gap:14px}
.row{display:flex;flex-wrap:wrap;gap:14px}
.row>*{flex:1 1 190px}
.either{min-width:0}.either select:not([hidden])+input{margin-top:8px}
.acts{display:flex;flex-wrap:wrap;gap:8px}
.acts .btn{flex:1 1 130px}
#tform{display:grid;grid-template-columns:minmax(0,1.4fr) minmax(0,1fr) auto auto}
#tform select,#tform input{width:100%;min-width:0}
#tform.mods{grid-template-columns:minmax(0,1.4fr) minmax(0,1fr) 110px auto auto}
#trow,#keyhint{grid-column:1/-1}
#trow{display:grid;grid-auto-flow:column;grid-auto-columns:minmax(0,1fr);gap:8px}
#trow .btn{min-width:0;padding:0 6px}
label,.lab{display:block;margin-bottom:4px;font-size:14px}
input,select{width:100%;font-size:16px;color:var(--text);background:var(--bg);border:1px solid var(--border2);border-radius:4px;min-height:44px;padding:0 12px}
.hint{margin:0;font-size:14px;color:var(--soft)}
.ok{color:var(--green)}.bad{color:var(--red)}.warn{color:var(--amber)}.off{color:var(--soft)}
.pick{display:flex;flex-wrap:wrap;gap:6px}
.pick button{flex:1 1 80px;font-size:15px;font-weight:700;min-height:44px;border-radius:4px;cursor:pointer;color:var(--text);background:var(--surface2);border:1px solid var(--border2)}
.pick button[aria-pressed=true]{color:#1b1300;background:var(--amber);border-color:var(--amber)}
.cardhead .pick button{flex:0 0 auto;font-size:13px;padding:0 12px}
.pick.four{display:grid;grid-template-columns:repeat(4,1fr)}
.pick.helps{margin-top:10px}.pick.helps button{flex:1 1 200px}
@media (max-width:620px){.pick.four{grid-template-columns:1fr 1fr}}
dl{margin:0}
dl>div{display:flex;justify-content:space-between;gap:12px;padding:9px 16px;border-bottom:1px solid var(--border)}
dt{color:var(--soft);flex:none}
dd{margin:0;text-align:right;overflow-wrap:anywhere}
dl:last-child>div:last-child{border-bottom:0}
#next,.say{border:1px solid var(--amber-dim);border-radius:5px;padding:11px 14px;color:var(--amber);background:rgba(255,208,64,.07)}
#next{margin-bottom:12px}
#picks,#notes{display:flex;flex-direction:column;gap:12px}
.note>button{display:none}
#notes .note{display:flex;align-items:center;gap:12px;padding:8px 10px 8px 14px;border:1px solid var(--border2);border-radius:5px;background:var(--surface2);cursor:pointer;scroll-margin:8px}
#notes .note:has(>#next,>.say:not(.soft)){border-color:var(--amber-dim);background:linear-gradient(rgba(255,208,64,.07),rgba(255,208,64,.07)),var(--surface2)}
#notes .note>div{position:static;flex:1 1 0;width:auto;min-width:0;max-width:none;max-height:none;margin:0;padding:0;border:0;background:none;box-shadow:none;overflow:visible;overflow-wrap:anywhere}
#notes .note>button{display:block;flex:none}
.say.soft{color:var(--text);border-color:var(--border2);background:var(--surface2)}
#air{display:flex;flex-wrap:wrap;align-items:center;gap:4px 28px;min-height:84px;padding:12px 18px;border-radius:5px;border:1px solid var(--border2);background:var(--bg)}
#air.out{border-color:#a02a3a;background:linear-gradient(rgba(200,20,20,.22),rgba(200,20,20,.22)),var(--surface)}
#air.in{border-color:#00704a;background:linear-gradient(rgba(0,255,176,.1),rgba(0,255,176,.1)),var(--surface)}
#air small{display:block;font-size:14px;color:var(--soft)}
#air b{display:block;font-size:32px;line-height:1.15;overflow-wrap:anywhere}
#air.out small,#air.out b{color:#ffd700}#air.in small,#air.in b{color:var(--green)}
#airwhat{flex:1 1 180px}#airwhat div:first-child{font-size:17px;font-weight:700}
#airtime{margin-left:auto;font-size:28px;font-weight:700;font-variant-numeric:tabular-nums}
#path{display:flex;flex-wrap:wrap;align-items:stretch;gap:10px}
.stop{flex:1 1 140px;background:var(--surface2);border:1px solid var(--border2);border-radius:5px;padding:10px 12px;font-size:14px;overflow-wrap:anywhere}
.stop b{display:flex;align-items:center;gap:8px;font-size:15px}
.stop small{display:block;font-size:13px;color:var(--soft)}
.dot{flex:none;width:9px;height:9px;border-radius:50%;background:#3a5a7a}
.dot.ok{background:var(--green)}.dot.bad{background:#ff3d5a}.dot.warn{background:var(--amber)}
.hop{flex:0 0 70px;align-self:center;text-align:center;font-size:13px;color:var(--soft)}
.hop::before{content:"";display:block;border-top:2px dashed var(--blue);margin-bottom:3px}
.line{display:flex;flex-wrap:wrap;gap:8px;padding:12px 16px;border-bottom:1px solid var(--border)}
.fav{display:grid;grid-template-columns:86px 10px minmax(0,1fr);align-items:center;gap:10px;width:100%;min-height:50px;padding:6px 16px;font-size:15px;text-align:left;color:var(--text);cursor:pointer;border:0;border-bottom:1px solid var(--border);background:transparent}
.fav:last-child{border-bottom:0}
.fav.blank{cursor:default}.fav.blank:hover{background:transparent}
#favs,#tnet,#tnet option{--mc:var(--blue);--mc-rgb:34,212,255}
:is(#favs,#tnet,#tnet option):is([data-mode=YSF],[data-mode=M17]){--mc:var(--purple);--mc-rgb:212,102,255}
:is(#favs,#tnet,#tnet option)[data-mode=NXDN]{--mc:var(--lime);--mc-rgb:212,255,0}
:is(#favs,#tnet,#tnet option)[data-mode=P25]{--mc:var(--orange);--mc-rgb:255,170,34}
:is(#favs,#tnet,#tnet option)[data-mode=D-Star]{--mc:var(--pink);--mc-rgb:255,68,204}
#tnet,#tnet option{color:var(--mc)}#tnet option{background:var(--surface2)}
#favs::-webkit-scrollbar{width:12px}#favs::-webkit-scrollbar-track{background:var(--head);border-left:1px solid var(--border)}#favs::-webkit-scrollbar-thumb{background:var(--soft);border:3px solid var(--head);border-radius:6px}
.fav:hover:not(:disabled){background:rgba(255,255,255,.05)}
.fav:disabled{cursor:default;opacity:.6}
.fav span:first-child{text-align:right;font-variant-numeric:tabular-nums}
.fav b{font-size:17px;overflow-wrap:anywhere}
#favs .fav{grid-template-columns:34px 10px minmax(0,1fr)}
#favs .fav span:first-child{font-size:14.4px}
#favs .fav b{overflow:hidden;white-space:nowrap;text-overflow:ellipsis}
#favs .dot.ok{box-shadow:0 0 8px var(--green),0 0 16px rgba(0,255,176,.5)}
.fav[aria-pressed=true]{background:rgba(var(--mc-rgb),.1);border-left:3px solid var(--mc);padding-left:13px;box-shadow:inset 3px 0 12px rgba(var(--mc-rgb),.1)}
.fav.live{--mc:var(--amber);--mc-rgb:255,208,64}.fav.live b{color:#ffd700;text-shadow:0 0 8px rgba(255,215,0,.7)}
table{width:100%;border-collapse:collapse;font-size:14px;font-variant-numeric:tabular-nums}
th,td{padding:9px 6px;text-align:left;font-weight:400;border-bottom:1px solid var(--border);white-space:nowrap}
th:nth-child(4),td:nth-child(4),td.off{white-space:normal;overflow-wrap:anywhere}
th:first-child,td:first-child{padding-left:16px}th:last-child,td:last-child{padding-right:16px}
thead th{font-size:13px;color:var(--soft)}tbody th{font-weight:700}
tr.on>*{color:#ffd700}tr.in>*{color:var(--green)}
.nettop{display:flex;flex-wrap:wrap;align-items:center;gap:6px 12px;padding:10px 10px 10px 16px;background:var(--head)}
.nettop>div:first-child{flex:1 1 200px}
.nettop h2{display:flex;align-items:center;gap:9px;padding:0;border:0;background:none;font-size:17px;overflow-wrap:anywhere}
.nettop.one{flex-wrap:nowrap}.nettop.one .acts{flex:0 0 auto}
:is(#idcard,#p-system,#sdcard,#upcard,#others,#vtcard,#libcard) .cardhead [data-fold]{order:1}
.nettop small{display:block;font-size:13px;color:var(--soft);overflow-wrap:anywhere}
.nettop .acts{flex:0 1 auto;flex-direction:row-reverse}.nettop .acts .btn{flex:1 1 auto}
.nethead form{border-top:1px solid var(--border);background:var(--surface)}
.slots{display:grid;grid-template-columns:1fr 1fr;grid-auto-flow:column;gap:8px 20px;padding:14px 16px;border-top:1px solid var(--border)}
.slot{display:flex;align-items:center;gap:6px}
.slot>span{flex:none;width:20px;text-align:right;font-size:13px;color:var(--soft);font-variant-numeric:tabular-nums}
.slot .n{flex:3 1 0}.slot .t{flex:0 0 108px;font-variant-numeric:tabular-nums}.slot select{flex:0 0 100px;width:auto;min-width:0;padding:0 6px}.slot .t:has(+select){padding:0 7px}select.want{border-color:var(--amber)}
.slot input::placeholder{color:#7488a3;opacity:1}
.slot.new :is(input,select){border-color:var(--amber)}
.slot .icon:disabled{opacity:.2}.slot.blank .icon{visibility:hidden}
.rfind{padding:14px 16px 0;border-top:1px solid var(--border)}.rfind+.slots{border-top:0}.rfind .hint{margin:6px 0 0}
.rlist{max-height:260px;margin-top:8px;overflow-y:auto;overscroll-behavior:contain;border:1px solid var(--border)}.rlist:empty{display:none}
.toneset{border-top:1px solid var(--border);padding-top:14px!important}.reps{border-top:1px solid var(--border);padding-top:14px!important}.reps h3{margin:0 0 6px;font-weight:700}.reps .row{margin:8px 0}.reps .slim{flex:0 1 110px}.reps .wide{flex:2 1 220px}.reps .hint{margin:8px 0 0}
.rep{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:6px 12px;padding:8px 0;border-bottom:1px solid var(--border)}.rep small{display:block;font-size:13px;color:var(--soft);overflow-wrap:anywhere}
.under{padding:0 16px 14px}.acts.under .btn{flex:0 1 180px}
#savebar{display:flex;flex-wrap:wrap;align-items:center;gap:8px 14px;padding:12px 16px;border:1px solid var(--border2);border-radius:5px;background:var(--head)}
#savebar.dirty{position:sticky;bottom:0;z-index:5;border-color:var(--amber-dim)}
#savebar p{flex:1 1 220px;margin:0;font-size:14px;color:var(--soft)}#savebar p.warn{color:var(--amber)}
#savebar .acts{flex:0 1 320px}
@media (max-width:1050px){.slots:has(select){grid-template-columns:1fr;grid-auto-flow:row;grid-template-rows:none!important}.slots:has(select) .slot.blank~.slot.blank{display:none}}
@media (max-width:900px){.hop{display:none}}
@media (max-width:760px){.slots{grid-template-columns:1fr;grid-auto-flow:row;grid-template-rows:none!important}.slot.blank~.slot.blank{display:none}}
.icon{flex:none;width:44px;min-width:44px;padding:0;display:grid;place-items:center}
.icon svg{width:16px;height:16px;fill:none;stroke:currentColor;stroke-width:2}
pre{margin:0;padding:14px 16px;overflow:auto;font-size:13px;line-height:1.6;color:#e8f0fa;white-space:pre-wrap;overflow-wrap:anywhere}
.step-card{border:1px solid var(--border2);border-radius:6px;background:var(--surface2);padding:.8rem .95rem;margin-bottom:.6rem}
.step-head{display:flex;align-items:center;justify-content:space-between;gap:.6rem;flex-wrap:wrap}
.step-title{font-size:16px;color:var(--text-bright)}
.step-num{color:var(--blue);margin-right:.5rem}
.step-pill{font-size:12px;letter-spacing:.1em;text-transform:uppercase;padding:.18rem .55rem;border-radius:999px;border:1px solid var(--border2)}
.step-pill.not_started{color:var(--muted);border-color:var(--border2)}
.step-pill.attempted_unconfirmed{color:var(--amber);border-color:var(--amber);background:rgba(255,208,64,.10)}
.step-pill.done{color:var(--green);border-color:var(--green);background:rgba(0,255,176,.10)}
.step-pill.danger{color:var(--red);border-color:var(--red);background:rgba(255,61,90,.10)}
.step-body{font-size:14px;color:var(--soft);margin-top:.3rem;overflow-wrap:anywhere}
.step-actions{margin-top:.55rem;display:flex;gap:.5rem;flex-wrap:wrap;align-items:center}
.cardhead .step-actions,#resetbox .step-actions,#upbox .step-actions{margin-top:0}
#uplibhead{border-top:1px solid var(--border)}
.lib{padding:10px 16px;border-bottom:1px solid var(--border)}
.lib b{display:flex;flex-wrap:wrap;align-items:center;gap:4px 8px;font-size:17px}.lib small{display:block;font-size:13px;color:var(--soft);overflow-wrap:anywhere}
a.btn{display:inline-flex;align-items:center;justify-content:center;text-decoration:none}
.steps-reset{display:flex;flex-wrap:wrap;align-items:center;gap:.5rem 1rem}
.steps-reset .hint{flex:1 1 200px}
.asl3-console{font-size:13px;color:#ffffff;background:#05080f;border:1px solid var(--border2);border-radius:4px;padding:.5rem .6rem;margin-top:.5rem;white-space:pre-wrap;max-height:260px;overflow-y:auto}
.asl3-console.placeholder{font-style:italic}
#logtext{min-height:176px;max-height:420px;margin:0}
#insteps{border:1px solid var(--border);border-radius:5px}
#insteps summary{border-top:0}
#steps{padding:0 12px 2px}
.btn-copy,.btn-run{font-size:14px;font-weight:700;color:var(--text);background:transparent;border:1px solid var(--border2);border-radius:4px;padding:0 16px;min-height:44px;cursor:pointer}
.btn.copied,.btn-copy.copied{color:var(--green);border-color:var(--green)}
.ask-box{position:fixed;inset:0;margin:auto;width:min(34rem,calc(100vw - 16px));height:fit-content;max-width:none;max-height:calc(100vh - 16px);overflow:auto;padding:1rem 1.2rem;background:var(--surface);color:#fff;border:1px solid var(--border2);border-radius:8px;overflow-wrap:anywhere}
.ask-text{white-space:pre-wrap;line-height:1.45}
.ask-box textarea{display:block;width:100%;margin-top:.4rem;padding:.5rem;background:#05080f;color:#fff;border:1px solid var(--border2);border-radius:4px;font-size:13px}
.ast-row{display:grid;grid-template-columns:1fr auto;align-items:center;gap:6px 12px;padding:10px 16px;border-bottom:1px solid var(--border)}
.ast-name small{display:block;font-size:13px;color:var(--soft);overflow-wrap:anywhere}.ast-name small.warn{color:var(--amber)}
#uf-overlay{position:fixed;inset:0;z-index:40;overflow:hidden;overscroll-behavior:none}
#uf-box{width:100vw;height:100vh;height:100dvh;overflow:auto;display:flex;flex-direction:column;background:var(--surface);padding:0 env(safe-area-inset-right) env(safe-area-inset-bottom) env(safe-area-inset-left)}
#uf-hdr{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:8px 12px;padding:8px 16px;background:linear-gradient(90deg,#0f1a2e,#161e2e 50%,#0f1a2e);border-bottom:2px solid var(--blue)}
#uf-title{margin:0;font-size:16px;font-weight:700;color:var(--blue);overflow-wrap:anywhere}
#uf-hdr-right,.find-bar,#uf-toolbar{display:flex;flex-wrap:wrap;align-items:center;gap:8px}
.find-inp{flex:0 1 11rem;width:11rem}
.find-count{font-size:13px;min-width:5.5rem;text-align:center}
#uf-toolbar{padding:8px 16px;background:var(--head);border-bottom:1px solid var(--border)}
#uf-path{flex:1 1 240px;font-size:13px;color:var(--soft);overflow-wrap:anywhere}
#uf-status{flex:1 1 100%;margin:0;font-size:14px}#uf-status:empty{display:none}
#uf-textarea{flex:1 0 220px;width:100%;margin:0;padding:12px 16px;font-size:14px;line-height:1.55;color:#fff;background:#05080f;border:0;resize:none;tab-size:4;white-space:pre;overflow:auto}
#uf-textarea:focus-visible{outline-offset:-2px}
.ask-row{display:flex;justify-content:flex-end;flex-wrap:wrap;gap:.5rem;margin-top:.9rem}
#hhold{min-width:92px}#hhold[aria-pressed=true]{color:var(--amber);border-color:var(--amber-dim);background:rgba(255,208,64,.08)}#hnew{font-size:13px;color:var(--amber);white-space:nowrap}
#heard small{display:block;font-size:13px;font-weight:400;color:var(--soft);white-space:normal;overflow-wrap:anywhere}
#heard tr.on small{color:inherit}
#heard td:nth-child(3){white-space:normal;overflow-wrap:anywhere}
.ht th:nth-child(4),.ht td:nth-child(4){white-space:nowrap}
:is(#hlist,#clist){overflow-x:auto}:is(#hlist,#clist) thead th{background:var(--bg)}
#calls small{display:block;font-size:13px;font-weight:400;color:var(--soft);white-space:normal;overflow-wrap:anywhere}#calls tr:is(.on,.in) small{color:inherit}
#duo{display:flex;flex-direction:column;gap:16px}
#favcard,#favlist,#hcard,#callcard{overflow:clip;container-type:inline-size}
#tform{border-bottom:0}#keyhint{padding:10px 16px;border-bottom:1px solid var(--border)}
#listbar{display:flex;align-items:stretch;gap:8px;background:var(--surface);border-bottom:1px solid var(--blue)}
#listbar>div{flex:1 1 0;display:flex;gap:4px}
#listbar [role=tab]{flex:0 1 auto;min-height:48px;padding:0 14px;font-size:15px;font-weight:700;line-height:1.2;color:var(--text);background:var(--surface2);border:1px solid var(--border2);border-bottom:0;border-radius:5px 5px 0 0;cursor:pointer}
#listbar [role=tab][aria-selected=true]{color:var(--blue);border-color:var(--blue);background:rgba(34,212,255,.16)}
#ltip{align-self:center;flex:none;min-height:40px}
#lists>.card{border-top:0;border-radius:0 0 5px 5px}
html:not(.phone) #hhead{display:none}
html:not(.phone) #hcard>.cardhead{padding:6px 12px}html:not(.phone) #hpick{margin-left:auto}
.pwrbar{display:flex;align-items:center;gap:6px 14px;padding:6px 8px 6px 16px;background:var(--head)}
.pwrbar h2{flex:1 1 60px;padding:0;border:0;background:none}
.pwrbar .acts{flex:0 1 330px}.pwrbar .btn{flex:1 1 90px;min-height:40px;white-space:nowrap}
@media (max-width:620px){.pwrbar{gap:8px;padding-left:12px}.pwrbar .acts{flex:1 1 230px;flex-wrap:nowrap}.pwrbar .btn{font-size:13px;padding:0 6px;letter-spacing:0}}
.phone .pwrbar{position:sticky;top:0;z-index:4}.phone.typing .pwrbar{position:static}
.phone :is(#lists,#favlist){display:none}.phone #duo{display:contents}
@media (min-width:760px){
  html:not(.phone) #duo{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);align-items:start}
  html:not(.phone) #lists :is(th,td){padding:5px 5px;font-size:14px;line-height:1.25}
  html:not(.phone) #lists thead th{padding:6px 5px;font-size:13px}
  html:not(.phone) #lists :is(th,td):first-child{padding-left:12px}html:not(.phone) #lists :is(th,td):last-child{padding-right:12px}
  html:not(.phone) #lists :is(td,th) small{font-size:12px}
  html:not(.phone) #calls td:nth-child(4){overflow-wrap:break-word}
  html:not(.phone) .tgb{min-height:40px;line-height:1.25}
}
@media (min-width:760px) and (max-width:1000px){
  html:not(.phone) #lists :is(th,td){font-size:13px;padding-left:3px;padding-right:3px}
  html:not(.phone) #lists :is(td,th) small{font-size:11px}
  html:not(.phone) #listbar [role=tab]{padding:0 8px;font-size:13px}html:not(.phone) #listbar .btn,html:not(.phone) #hcard>.cardhead button{font-size:12px;padding:0 8px;letter-spacing:0}
}
@container (max-width:500px){
  html:not(.phone) :is(#tform,#tform.mods){grid-template-columns:repeat(2,minmax(min-content,1fr))}html:not(.phone) .mods #tnet{grid-column:1/-1}
  html:not(.phone) #trow .btn{padding:0;font-size:clamp(11px,3.6cqi,13px);line-height:1.2;letter-spacing:0;white-space:normal}
}
@container (max-width:230px){html:not(.phone) :is(#tform,#tform.mods){grid-template-columns:minmax(0,1fr)}html:not(.phone) #trow{grid-auto-flow:row}}
@media (min-width:760px) and (hover:hover) and (pointer:fine){html:not(.phone) .tgb{min-height:0}}
.tip{padding:12px 16px;border-bottom:1px solid var(--border)}
#hbad{padding:12px 16px}#hbad{white-space:pre-line;border-bottom:1px solid var(--border)}
.cred{margin:0}.cred dt{color:var(--amber);font-weight:700;margin-top:14px}.cred dd{margin:2px 0 0;font-size:14px;text-align:left;overflow-wrap:anywhere}.cred a{color:var(--blue)}#crbody h3{margin:8px 0 -14px;font-size:15px}
.tgb{display:block;width:100%;min-height:44px;padding:0;text-align:left;font-size:inherit;color:var(--blue);background:transparent;border:0;cursor:pointer}
.tgb:hover{text-decoration:underline}
summary{cursor:pointer;padding:12px 16px;border-top:1px solid var(--border);font-size:14px;color:var(--soft)}
.meters{display:flex;flex-wrap:wrap;gap:12px}
.meter{flex:1 1 200px;background:var(--surface2);border:1px solid var(--border2);border-radius:5px;padding:12px 14px}
.meter b{display:block;font-size:28px;line-height:1.2}
.meter .bar,#upbar .bar,#idbar .bar{height:6px;margin:8px 0 6px;border-radius:3px;background:var(--bg);overflow:hidden}
.meter .bar i,#upbar .bar i,#idbar .bar i{display:block;height:6px;border-radius:3px;background:var(--green)}
.meter small{font-size:13px;color:var(--soft)}
.svc{display:grid;grid-template-columns:minmax(150px,1.4fr) minmax(150px,1.6fr) 176px;gap:6px 12px;align-items:center;padding:10px 16px;border-bottom:1px solid var(--border)}
.svc:last-child{border-bottom:0}
.svc .acts{flex-wrap:nowrap}.svc .acts .btn{flex:1 1 auto}
.svc b{display:block}.svc small{font-size:13px;color:var(--soft)}
#osvcs .svc{grid-template-columns:minmax(150px,1.4fr) minmax(150px,1.6fr) auto}
#tsrows,.tone>div{display:grid;grid-template-columns:auto minmax(0,1fr);gap:4px 16px;align-items:center}#tsrows label,.tone label{margin:0}.tone{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,300px),1fr));gap:12px 28px}.tone h3{grid-column:1/-1;margin:0;font-weight:700}.toneset .acts{margin-top:10px}
.sl{display:flex;align-items:center;gap:10px;min-width:0}.sl input[type=range]{flex:1;min-width:0;min-height:44px;padding:0;border:0;background:none;accent-color:var(--amber)}.sl output{flex:0 0 4em;text-align:right;color:var(--soft);font-variant-numeric:tabular-nums}
.switch{position:relative;width:60px;height:32px;padding:0;margin:6px 0;border:1px solid var(--border2);border-radius:16px;background:var(--surface2);cursor:pointer;transition:background .15s,border-color .15s}
.switch i{position:absolute;top:3px;left:3px;width:24px;height:24px;border-radius:50%;background:var(--soft);transition:left .15s,background .15s}
.switch[aria-checked=true]{border-color:#00704a;background:rgba(0,224,144,.18)}.switch[aria-checked=true] i{left:31px;background:var(--green)}
.switch:disabled{opacity:.45;cursor:default}.switch::after{content:"";position:absolute;inset:-6px}
#toast{position:fixed;left:8px;right:8px;bottom:8px;margin:0 auto;width:fit-content;max-width:min(560px,calc(100vw - 16px));max-height:calc(100vh - 16px);overflow:auto;padding:11px 16px;border-radius:5px;background:var(--surface2);border:1px solid var(--border2);box-shadow:0 6px 30px rgba(0,0,0,.7);z-index:50}
body:has(#p-edit:not([hidden]) #savebar.dirty) #toast{bottom:calc(var(--bar,70px) + 8px);max-height:calc(100vh - var(--bar,70px) - 16px)}
dialog{margin:auto;width:min(420px,calc(100vw - 16px));max-width:none;max-height:calc(100vh - 16px);overflow:auto;padding:20px;color:var(--text);background:var(--surface);border:1px solid var(--border2);border-radius:6px}
dialog::backdrop{background:rgba(3,6,12,.72)}
dialog h2{margin:0 0 8px;font-size:18px;color:var(--amber)}
dialog p{margin:0 0 16px;white-space:pre-line;overflow-wrap:anywhere}
@media (max-width:620px){
  header{flex-wrap:wrap;gap:4px 12px;padding-left:12px;padding-right:12px}
  header h1{font-size:17px;letter-spacing:.02em}
  header .up{font-size:12px}
  main{padding:10px 8px 72px}
  .panel{padding:10px}
  nav button{flex:1 1 auto;padding:0 4px;font-size:clamp(11px,3.1vw,15px);white-space:nowrap;letter-spacing:.02em}
  .stop{flex-basis:130px;padding:10px}.stop b{font-size:14px;gap:6px}
  #air{padding:10px 12px}#air b{font-size:26px}
  .line{padding:10px 12px}
  #tform,#tform.mods{grid-template-columns:repeat(2,minmax(min-content,1fr))}.mods #tnet{grid-column:1/-1}
  #trow .btn{padding:0;font-size:clamp(11px,3.1vw,14px);line-height:1.2;letter-spacing:0;white-space:normal}
  .line .btn{flex:1 1 auto}
  .fav{grid-template-columns:58px 9px minmax(0,1fr);gap:0 8px;padding:6px 12px}#favs .fav{grid-template-columns:28px 9px minmax(0,1fr)}.fav[aria-pressed=true]{padding-left:9px}
  th,td{font-size:13px;padding:9px 4px}th:first-child,td:first-child{padding-left:12px}th:last-child,td:last-child{padding-right:12px}
  .nettop{padding:10px 8px 10px 12px}.nettop:not(.one) .acts{flex:1 1 100%}
  #uf-hdr{padding:8px 12px}#uf-hdr-right,.find-bar{flex:1 1 100%}.find-inp{flex:1 1 64px;width:auto}.find-count{min-width:3.4rem}#uf-toolbar{padding:8px 12px}#uf-path{flex-basis:120px}#uf-textarea{padding:12px}
  .slots{padding:12px 8px;gap:14px}.under{padding:0 12px 12px}
  .slot{flex-wrap:wrap}.slot .n{flex:1 1 calc(100% - 26px)}.slot .t{flex:1 1 90px;margin-left:26px}.slot select{flex:0 1 90px;padding:0 2px 0 4px}
  #savebar{padding:10px 12px}#savebar .acts{flex:1 1 100%}
  #incard .body{padding:10px}
  #insteps{border:0}#insteps summary{padding:10px 0}#steps{padding:0}.step-card{padding:.7rem}
  .meters{gap:8px}.meter{flex:1 1 130px;padding:10px 12px}.meter b{font-size:22px}
}
@media (max-width:1140px){
  .svc{grid-template-columns:1fr auto}
  .svc .acts{grid-column:1/-1}
  #osvcs .svc{grid-template-columns:1fr auto}#osvcs .switch{grid-column:2;grid-row:1/span 2}
}
@media (max-width:360px){.slot .t:has(+select){flex-basis:calc(100% - 26px)}.slot select{flex:1 1 90px;margin-left:26px}nav button{font-size:11px;letter-spacing:0}th,td{font-size:12px;padding:9px 2px}header .up{display:none}.btn{padding:0 10px;letter-spacing:.02em}}
.ti{display:none}
.phone,.phone body{height:100%}
.phone body{min-height:0;display:flex;flex-direction:column;overflow:hidden}
.phone header{flex:none;flex-wrap:wrap;gap:4px 16px}.phone header .up{display:block;margin-left:auto}.phone #logout{display:none}
.phone main{flex:1 1 0;width:100%;max-width:none;display:flex;flex-direction:column;padding:10px 8px 0;overflow:hidden}
.phone #app>.note{flex:none;margin-bottom:10px;max-height:40%;overflow:auto}
.phone #next{margin:0;white-space:pre-line}
.phone nav{order:1;flex:none;display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:0;margin:8px -8px 0;padding:4px 6px 8px;border-top:1px solid var(--border2)}
.phone nav button{display:flex;flex-direction:column;align-items:center;justify-content:center;gap:2px;min-height:52px;padding:0 4px;font-size:13px;letter-spacing:.08em;color:var(--muted);background:transparent}
.phone nav button[aria-selected=true]{color:var(--blue);background:rgba(34,212,255,.12);box-shadow:0 0 10px rgba(34,212,255,.35)}
.phone .ti{display:block;width:22px;height:22px;fill:none;stroke:currentColor;stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round}
.phone.typing nav,.phone #path,.phone #tstart,.phone #tsave,.phone #hbad,.phone #hhint,.phone #callcard{display:none}
.phone .panel{flex:1 1 0;gap:10px;padding:0;border:0;background:none;overflow:auto;overscroll-behavior:contain}
.phone .panel>*{flex-shrink:0}
.phone #air{flex:none;display:grid;grid-template-columns:minmax(0,1fr) auto auto;gap:4px 0;align-items:start}
.phone #air>div:first-child{grid-area:1/1/2/3}.phone #airtime{grid-area:1/3}.phone #airwhat{grid-area:2/1/3/4}
.phone #airname{min-height:1.45em}
.phone #picks{flex:1 0 auto;gap:10px}
.phone #favcard{flex:1 0 auto}
.phone #notes{flex:none;gap:10px}
.phone #p-gateway [data-pwr]{order:2}.phone #p-gateway [data-pwr] .body{padding:10px}.phone #p-gateway [data-pwr] .hint{display:none}
.phone #tform{border-bottom:1px solid var(--border);grid-template-columns:minmax(0,1.4fr) minmax(0,1fr) auto}.phone #tgo{padding:0 10px;letter-spacing:0}.phone #tform input,.phone #tform select{padding:0 8px}
.phone #tform.mods{grid-template-columns:minmax(0,1fr) minmax(0,1fr) auto}
.phone #favs{flex:1 1 0;min-height:150px;overflow-y:scroll;overscroll-behavior:contain}
.phone #p-heard{overflow:hidden}
.phone #hlist{max-height:none;overflow:visible}
.phone #p-heard .card{flex:1 1 0;max-height:100%;overflow:auto;overscroll-behavior:contain}
.phone #p-heard .cardhead{position:sticky;top:0;z-index:1}
.phone #toast{bottom:80px}.phone.typing #toast{bottom:8px}
.phone body:has(#p-edit:not([hidden]) #savebar.dirty) #toast{bottom:calc(var(--bar,70px) + 80px)}
@media (orientation:landscape) and (min-width:600px){
  .phone #p-gateway{display:grid;grid-template-columns:minmax(0,2fr) minmax(0,3fr);grid-template-rows:max-content 1fr max-content;align-items:start}
  .phone #picks{grid-area:1/2/4/3;align-self:stretch}.phone #p-gateway [data-pwr]{grid-area:3/1}
}
@media (orientation:landscape) and (min-width:600px) and (max-height:520px){
  .phone #picks h2{display:none}
  .phone #p-gateway{grid-template-columns:minmax(0,3fr) minmax(0,5fr)}
  .phone #favs{min-height:100px}
}
</style>
</head>
<body>
<header hidden id="top"><div class="id"><h1>DMR_1701_Gateway</h1><div class="who" id="who"></div></div>
<div class="up"><div id="up"></div><div>v__VERSION__</div></div><button class="btn" type="button" id="logout">Log out</button></header>
<div id="login" class="lg-screen" hidden><div class="lg-card"><h2 class="lg-title">DMR_1701_Gateway</h2><form id="loginform" class="lg-form"><input class="lg-in" type="password" id="pw" placeholder="Root password" autocomplete="current-password" aria-label="Root password"><button class="lg-btn" type="submit" id="login-btn">Log in</button></form><div class="lg-msg" id="lerr" role="alert"></div><div class="lg-note">__TLS_NOTE__</div></div><div class="lg-license">DMR_1701_Gateway · <a href="https://creativecommons.org/licenses/by-nc/4.0/" target="_blank" rel="noopener">CC BY-NC 4.0</a></div></div>
<main id="app" hidden>
<div class="note" id="nextnote" hidden><div id="next" role="status" hidden></div><button class="btn small" type="button">OK</button></div>
<nav role="tablist" aria-label="Pages"><button type="button" role="tab" id="tab-gateway" aria-controls="p-gateway" aria-selected="true"><svg class="ti" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 20v-9"/><circle cx="12" cy="9" r="2"/><path d="M8 13a5.7 5.7 0 0 1 0-8M16 5a5.7 5.7 0 0 1 0 8M5.2 15.8a9.6 9.6 0 0 1 0-13.6M18.8 2.2a9.6 9.6 0 0 1 0 13.6"/></svg>Gateway</button><button type="button" role="tab" id="tab-heard" aria-controls="p-heard" aria-selected="false" tabindex="-1" hidden><svg class="ti" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3.5 2"/></svg>Last Heard</button><button type="button" role="tab" id="tab-system" aria-controls="p-system" aria-selected="false" tabindex="-1">System</button><button type="button" role="tab" id="tab-edit" aria-controls="p-edit" aria-selected="false" tabindex="-1"><svg class="ti" viewBox="0 0 24 24" aria-hidden="true"><path d="M4 20h4L19 9l-4-4L4 16z"/><path d="M13.5 6.5l4 4"/></svg>Edit</button></nav>
<div class="panel" id="p-gateway" role="tabpanel" aria-labelledby="tab-gateway">
<section id="air" aria-label="On the air"><div><small id="airhead"></small><b id="airwho"></b><small id="airname"></small></div><div id="airwhat"><div id="airtg"></div><div id="airnet"></div></div><div id="airtime"></div></section>
<div id="picks">
<section class="card col" id="favcard" style="gap:0"><h2 id="favhead">Favorites</h2>
<form class="line" id="tform" autocomplete="off"><select id="tnet" aria-label="Network"></select><input id="tnum" aria-label="Talkgroup number" placeholder="TG number" inputmode="numeric" maxlength="9"><select id="tmod" aria-label="Module" hidden></select><button class="btn blue" type="submit" id="tgo">Connect</button><button class="btn" type="button" id="tsave">Save</button>
<div id="trow"><button class="btn green" type="button" id="tstart">Start</button><button class="btn red" type="button" id="toff">Disconnect</button><button class="btn amber" type="button" id="txoff">Transmit off</button></div></form></section>
<div id="duo"><section class="card" id="favlist" aria-label="Favorites list"><p class="hint" id="keyhint">Connect and the favorites key up by themselves. Start does the key-up again: one second of silence, sent to the network only. It stops when your handheld keys up.</p><div id="favs"></div></section>
<div id="lists"><div id="listbar"><div role="tablist" aria-label="Lists"><button type="button" role="tab" id="lt-heard" aria-controls="hcard" aria-selected="true">Last heard</button><button type="button" role="tab" id="lt-calls" aria-controls="callcard" aria-selected="false" tabindex="-1">Through this gateway</button></div><button class="btn small" type="button" id="ltip" aria-controls="hhint chint" aria-expanded="false">Help</button></div>
<section class="card col" id="hcard" aria-label="Last heard" style="gap:0"><div class="cardhead"><h2 id="hhead">Last heard</h2><span id="hnew" hidden></span><button class="btn small" type="button" id="hhold" aria-pressed="false" aria-label="Pause: stop new entries moving the list" title="Pause: stop new entries moving the list">Pause</button><div class="pick" id="hpick" role="group" aria-label="Which calls"></div></div>
<p class="hint tip" id="hhint" hidden>My talkgroups are your favorites and the one picked now. The calls come from each network's own website, so they show who is talking anywhere on the network, not only what this gateway sent. They are read while this list is on the screen. Press a talkgroup to connect to it.</p>
<p class="hint bad" id="hbad" role="status" hidden></p>
<div id="hlist" tabindex="0" role="region" aria-label="Last heard list"><table class="ht"><thead><tr><th scope="col">Time</th><th scope="col">Call sign</th><th scope="col">Talkgroup</th><th scope="col">Length</th></tr></thead><tbody id="heard"></tbody></table></div></section>
<section class="card col" id="callcard" aria-label="Through this gateway" style="gap:0" hidden>
<p class="hint tip" id="chint" hidden>Leave the handheld on TG 9 to use the pick under Favorites. Any other talkgroup you key up on goes straight through and shows here. The radio gets the calls of one network at a time: the one you picked or keyed up on last. The others stay signed in and quiet.</p>
<div id="clist" tabindex="0" role="region" aria-label="Through this gateway list"><table><thead><tr><th scope="col">Time</th><th scope="col">Call sign</th><th scope="col">TG</th><th scope="col">From</th><th scope="col">Length</th></tr></thead><tbody id="calls"></tbody></table></div></section></div>
</div>
<div id="notes" hidden><div class="note" id="pendnote" hidden><div class="say" id="pend" role="status" hidden></div><button class="btn small" type="button">OK</button></div></div>
</div>
<section id="path" aria-label="Signal path"></section>
<section class="card" data-pwr></section>
</div>
<div class="panel" id="p-heard" role="tabpanel" aria-labelledby="tab-heard" hidden></div>
<div class="panel" id="p-system" role="tabpanel" aria-labelledby="tab-system" hidden>
<section class="card pwrbar" data-pwr></section>
<p class="warn" id="supply" role="status" style="margin:0" hidden></p>
<section class="meters" id="meters" aria-label="Readings"></section>
<div class="cols">
<div class="col">
<section class="card"><div class="cardhead"><h2 id="svhead">Services</h2><button class="btn small" type="button" data-fold="svbody" aria-controls="svbody" aria-describedby="svhead" aria-expanded="false">Show</button><span class="sum" id="svsum"></span></div><div id="svbody" style="display:none"><div id="svcs"></div></div></section>
</div>
<div class="col">
<section class="card"><div class="cardhead"><h2 id="nthead">Network</h2><button class="btn small" type="button" data-fold="ntbody" aria-controls="ntbody" aria-describedby="nthead" aria-expanded="false">Show</button><span class="sum" id="ntsum"></span></div><div id="ntbody" style="display:none"><dl id="netfacts"></dl></div></section>
</div></div>
<section class="card"><div class="cardhead"><h2 id="lghead">Logs</h2><button class="btn small" type="button" data-fold="lgbody" aria-controls="lgbody" aria-describedby="lghead" aria-expanded="false">Show</button></div><div id="lgbody" style="display:none"><div class="cardhead"><div class="pick" id="logpick" role="group" aria-label="Log"></div><div class="step-actions"><button class="btn small" type="button" id="logcopy" title="Copies the log shown here">Copy</button><button class="btn small" type="button" id="logmodes" title="Copies the logs of all the modes and their sliders" hidden>Copy all modes</button><button class="btn small" type="button" id="logall" title="Copies every log and the state of each network">Copy all</button></div></div><div class="body"><pre class="asl3-console" id="logtext" tabindex="0" aria-label="Log lines"></pre></div></div></section>
</div>
<div class="panel" id="p-edit" role="tabpanel" aria-labelledby="tab-edit" hidden>
<section class="card pwrbar" data-pwr></section>
<section class="card"><div class="nethead"><div class="nettop one"><div><h2 id="hothead">Hotspot settings</h2><small id="hotline"></small></div><div class="acts"><button class="btn small" type="button" data-fold="rform" aria-controls="rform" aria-describedby="hothead" aria-expanded="false">Show</button></div></div></div><form class="body" id="rform" style="display:none" autocomplete="off">
<div class="row"><div><label for="freq">Frequency, MHz (send and receive)</label><input id="freq" inputmode="decimal" maxlength="9" aria-describedby="freqnote"></div>
<div><label for="cc">Color code</label><select id="cc"></select></div></div>
<p class="hint" id="freqnote" role="status"></p>
<div><div class="lab" id="powlab">Transmit power</div><div class="pick" id="power" role="group" aria-labelledby="powlab"></div><p class="hint" id="pownote" style="margin-top:6px"></p></div>
<div class="row"><div><label for="call">Call sign</label><input id="call" maxlength="12" autocapitalize="characters" spellcheck="false"></div>
<div><label for="did">DMR ID (7 digits)</label><input id="did" inputmode="numeric" maxlength="7"></div>
<div><label for="suffix">Hotspot number (01 to 99)</label><input id="suffix" inputmode="numeric" maxlength="2"></div></div>
<div id="nxset" hidden><div class="row"><div><label for="nxid">NXDN ID (empty: found by your call sign)</label><input id="nxid" inputmode="numeric" maxlength="5"></div>
<div><label for="nxend">NXDN name ending (optional)</label><input id="nxend" maxlength="3" autocapitalize="characters" spellcheck="false" aria-describedby="nxnote"></div></div>
<p class="hint" id="nxnote" style="margin-top:6px" role="status"></p></div>
<div id="m17set" hidden><div class="row"><div><label for="m17end">M17 call sign ending (two letters, optional)</label><input id="m17end" maxlength="2" autocapitalize="characters" spellcheck="false" aria-describedby="m17note"></div></div>
<p class="hint" id="m17note" style="margin-top:6px" role="status"></p></div>
<div class="row"><div><label for="cwid">Send call sign in Morse</label><select id="cwid"></select></div>
<div><label for="limit">Longest transmission</label><select id="limit"></select></div></div>
<div class="acts"><button class="btn green" type="submit" id="rsave" style="flex-grow:2">Save</button><button class="btn" type="button" id="rundo">Undo</button></div>
</form></section>
<section class="card"><div class="nethead"><div class="nettop one"><div><h2 id="dmhead">DM-1701</h2><small id="dmline"></small></div><div class="acts"><button class="btn small" type="button" data-fold="dmbody" aria-controls="dmbody" aria-describedby="dmhead" aria-expanded="false">Show</button><button class="btn small" type="button" id="dmcopy" title="Copies everything on this card">Copy</button></div></div></div><div id="dmbody" style="display:none"><dl id="facts"></dl><p class="hint" id="dmhint" style="padding:12px 16px;border-top:1px solid var(--border)"></p></div></section>
<div class="col" id="nets"></div>
<div id="savebar"><p id="enote" role="status"></p><div class="acts"><button class="btn green" type="button" id="esave" style="flex-grow:2">Save</button><button class="btn" type="button" id="ereload">Reload</button></div></div>
<div class="acts"><button class="btn" type="button" id="nadd" style="flex:0 1 220px">Add a network</button></div>
<section class="card" id="ncard" hidden><h2>Add a network</h2><form class="body" id="nform" autocomplete="off">
<div class="row"><div class="either"><label for="nnet">Name</label><select id="nnet"></select><input id="nname" aria-label="The network's name on this page" placeholder="Type a name" maxlength="24" autocomplete="off" autocapitalize="none" spellcheck="false" hidden></div>
<div class="either" style="flex:2 1 270px"><label for="nsrv">Server</label><select id="nsrv"></select><input id="naddr" aria-label="The server's address" placeholder="Address, or address:port" maxlength="260" inputmode="url" autocomplete="off" autocapitalize="none" spellcheck="false" hidden></div></div>
<p class="hint" id="srvnote" role="status" hidden></p>
<div class="row"><div><label for="nword">Hotspot password</label><input id="nword" type="text" maxlength="64" autocomplete="off" autocapitalize="off" autocorrect="off" spellcheck="false" data-1p-ignore data-bwignore data-lpignore="true" data-form-type="other"></div>
<div><label for="npre">Prefix on the handheld</label><select id="npre" aria-describedby="prenote"></select></div>
<div><label for="non">This network is</label><select id="non"><option value="1">On</option><option value="">Off</option></select></div></div>
<p class="hint" id="prenote" role="status"></p>
<p class="hint" id="wordnote"></p>
<div class="acts"><button class="btn green" type="submit" id="nsave" style="flex-grow:2">Save network</button><button class="btn" type="button" id="nclose">Close</button><button class="btn" type="button" id="nforget">Forget password</button><button class="btn red" type="button" id="ndrop">Remove</button></div>
</form></section>
<section class="card" id="cpcard"><div class="cardhead"><h2 id="cphead">Copy from your node</h2><button class="btn small" type="button" data-fold="cpbody" aria-controls="cpbody" aria-describedby="cphead" aria-expanded="false">Show</button></div><div class="body" id="cpbody" style="display:none"><div class="body" id="fhere" style="padding:0" hidden><p class="hint">Node Controller is on this Pi. Its DMR networks are on this page and follow what you change there. Copy talkgroups puts its DMR and STFU talkgroups under their networks here.</p><button class="btn blue" type="button" id="fnode">Copy talkgroups</button></div><p class="hint">From another Pi: in Node Talker on the node, open Favorites, then Favorites file, and press Download. Load that file here. It adds the DMR and STFU favorites, and the networks they need with their passwords. Nothing on the node changes.</p><p class="hint">Two networks on the same server, such as TGIF and TGIF 2, become one: the first keeps its name and password, and gets the talkgroups of both.</p><button class="btn blue" type="button" id="ffile">Load the file</button><input type="file" id="ffin" accept=".conf,.txt,text/plain" hidden></div></section>
<section class="card" id="idcard"><div class="cardhead"><h2 id="idhead">User IDs and servers</h2><div class="step-actions"><button class="btn small" type="button" data-fold="idbody" aria-controls="idbody" aria-describedby="idhead" aria-expanded="false">Show</button><button class="btn small green" type="button" id="idget">Download</button><button class="btn small red" type="button" id="iddrop">Remove</button></div></div><div id="idbody" style="display:none"><dl id="idfacts"></dl>
<div class="body"><div class="bar-row" id="idbar" hidden><p class="hint"></p><div class="bar"><i></i></div></div><p class="hint" id="idsaid" role="status" hidden></p><div class="pick" id="iddaily" role="group" aria-label="Daily updates"></div><p class="hint">User IDs from radioid.net, about 17 MB: with them this page shows the call sign and name behind a DMR ID. Servers from the DMR host file of Pi-Star (pistar.uk): the Name and Server lists of a network come from it, and it is fetched by itself when you open them. YSF, NXDN, P25, D-Star and M17 rooms, and the NXDN IDs, come from the same site while DMR2YSF, DMR2NXDN, DMR2P25, DMR2DSTAR or DMR2M17 is on. The daily update runs at night, while nobody talks.</p></div></div></section>
<section class="card" id="fcard"><div class="cardhead"><h2 id="fhead">Config files</h2><button class="btn small" type="button" data-fold="fbody" aria-controls="fbody" aria-describedby="fhead" aria-expanded="false">Show</button></div><div id="fbody" style="display:none"><div id="files"></div><p class="hint" style="padding:12px 16px;margin:0">A line you change in an .ini file stays that way until you change the same setting on this page. A talkgroup you pick writes the picked network's rules again.</p></div></section>
<section class="card" id="sdcard"><div class="cardhead"><h2 id="sdhead">SD card</h2><button class="btn small" type="button" data-fold="sdbody" aria-controls="sdbody" aria-describedby="sdhead" aria-expanded="false">Show</button><span class="sum" id="sdsum"></span></div><div id="sdbody" style="display:none"><dl id="sdfacts"></dl><div class="body" style="border-top:1px solid var(--border)"><p class="hint" id="sdnote" role="status" hidden></p><button class="btn blue" type="button" id="sdtest">Test the card</button></div></div></section>
<section class="card" id="upcard"><div class="cardhead"><h2 id="uphead">Updates</h2><button class="btn small" type="button" data-fold="upall" aria-controls="upall" aria-describedby="uphead" aria-expanded="false">Show</button><span class="sum" id="upsum"></span><button class="btn small green" type="button" id="upget">Update</button></div><div id="upall" style="display:none"><dl id="upfacts"></dl>
<div class="body" style="border-top:1px solid var(--border)"><button class="btn blue" type="button" id="upcheck">Check GitHub</button></div>
<div class="body" id="upbody" style="border-top:1px solid var(--border)"><div class="pick" id="upchan" role="group" aria-label="Update channel"></div><div id="upbar" hidden><p class="hint"></p><div class="bar"><i></i></div></div><p class="hint" id="upsaid" role="status" hidden></p><div id="upbox" hidden><div class="step-actions"><span class="step-title">Install output</span><button class="btn small" type="button" id="upcopy" aria-label="Copy the install output">Copy</button></div><pre class="asl3-console" id="upout" tabindex="0" aria-label="Install output"></pre></div></div></div></section>
<section class="card" id="others" hidden><div class="cardhead"><h2 id="oshead">Other services on this Pi</h2><button class="btn small" type="button" data-fold="osbody" aria-controls="osbody" aria-describedby="oshead" aria-expanded="false">Show</button><span class="sum" id="ossum"></span></div><div id="osbody" style="display:none"><div id="osvcs"></div><p class="hint" style="padding:12px 16px;border-top:1px solid var(--border)">A service you turn off here stays off, also after a restart, until you turn it back on. Uninstalling DMR_1701_Gateway turns it back on.</p></div></section>
<section class="card" id="vtcard"><div class="cardhead"><h2 id="vthead">Voice test</h2><button class="btn small" type="button" data-fold="vtbody" aria-controls="vtbody" aria-describedby="vthead" aria-expanded="false">Show</button><span class="sum" id="vtsum"></span></div><div id="vtbody" style="display:none"><dl id="vtfacts" aria-live="polite"></dl><div class="body"><p class="hint">Runs a made-up voice of known loudness, pitch and tone through the converter of each network, both ways, and checks what comes out. Nothing goes on the air or to a network.</p><div class="row"><button class="btn blue" type="button" id="vtest">Test the voice</button><button class="btn" type="button" id="vtcopy" hidden>Copy the results</button></div><p class="hint">Keeps your next call to an echo or parrot room, before and after the conversion, so that it can be played through the converter again. Pick the room, press the button, and say one short sentence. The copied text holds your voice, call sign and ID.</p><div class="row"><button class="btn" type="button" id="ekeep">Keep my next echo call</button><button class="btn" type="button" id="logecho" hidden>Copy the echo call</button></div></div></div></section>
<section class="card" id="libcard"><div class="cardhead"><h2 id="uplibname">Library</h2><button class="btn small" type="button" data-fold="uplib" aria-controls="uplib" aria-describedby="uplibname" aria-expanded="false">Show</button><span class="sum" id="libsum"></span></div><div id="uplib" style="display:none"><div id="uprows"></div><div class="body"><p class="hint">Versions of this page kept on this Pi. The last three you used stay here for Roll back, with their programs and settings. Install Monitor uses the same list.</p><button class="btn blue" type="button" id="upfile">Upload a file</button><input type="file" id="upfin" accept=".py" hidden></div></div></section>
<section class="card" id="tscard"><div class="cardhead"><h2 id="tshead">Text size</h2><button class="btn small" type="button" data-fold="tsbody" aria-controls="tsbody" aria-describedby="tshead" aria-expanded="false">Show</button></div><div class="body" id="tsbody" style="display:none"><div id="tsrows"></div><p class="hint">Each one has its own size. It is kept in this web browser, so a phone and a computer can differ. This card stays at full size, so you can always change it back.</p></div></section>
<section class="card" id="incard"><div class="cardhead"><h2 id="inhead">Install</h2><button class="btn small" type="button" data-fold="inbody" aria-controls="inbody" aria-describedby="inhead" aria-expanded="true">Hide</button></div><div class="body" id="inbody">
<div class="steps-reset"><button class="btn small red" type="button" id="in-reset">Reset</button><p class="hint">For a failed or stopped install. Shows what it would remove and asks first.</p></div>
<div id="resetbox" hidden><div class="step-actions"><span class="step-title">Reset output</span><button class="btn small" type="button" id="resetcopy" aria-label="Copy the Reset output">Copy</button></div><pre class="asl3-console" id="resetout" tabindex="0" aria-label="Reset output"></pre></div>
<p class="hint" id="inmsg" role="status" hidden></p>
<div class="acts" id="inacts"><button class="btn green" type="button" id="in-go">Install</button><button class="btn amber" type="button" id="in-stop">Stop</button><button class="btn" type="button" id="in-again">Build again</button></div>
<div><div class="lab" id="slowlab">Slow internet</div><div class="pick" id="in-slow" role="group" aria-labelledby="slowlab" aria-describedby="slownote"></div><p class="hint" id="slownote" style="margin-top:6px"></p></div>
<details id="insteps"><summary>Steps</summary><div id="steps"></div></details></div></section>
<section class="card" id="crcard"><div class="cardhead"><h2 id="crhead">Credits</h2><button class="btn small" type="button" data-fold="crbody" aria-controls="crbody" aria-describedby="crhead" aria-expanded="false">Show</button></div><div class="body" id="crbody" style="display:none">
<p class="hint">This gateway uses the work of the people below. Each part keeps its own license. Changed here means that the gateway changes a few lines of the source before it builds the program on this Pi. The changes are part of this page's own source.</p>
<dl class="cred">
<dt>DMR_1701_Gateway</dt><dd>This page and its service. &copy; 2026 KD8PGK. <a href="https://github.com/kd8pgk/ASL-DVS" target="_blank" rel="noopener noreferrer">Source</a>. CC BY-NC 4.0: <a href="https://github.com/kd8pgk/ASL-DVS/blob/main/LICENSE" target="_blank" rel="noopener noreferrer">license text</a>.</dd>
<dt>Claude AI</dt><dd>The code was written with <a href="https://claude.ai/" target="_blank" rel="noopener noreferrer">Claude</a>, the AI assistant by Anthropic.</dd>
</dl>
<h3>The radios</h3>
<dl class="cred">
<dt>RadioFoundry</dt><dd>The firmware in the DM-1701. By Spencer Fowler N4NQV and Alan Barrow KM4BA (maintainers), with AF, Gonzalo Avila Alterach, icivon, Joshua Fuller, Phillip Hunter and Stress5094. &copy; 2026 The RadioFoundry Authors. <a href="https://github.com/RadioFoundry/RadioFoundry" target="_blank" rel="noopener noreferrer">Source</a>. MIT: <a href="https://github.com/RadioFoundry/RadioFoundry/blob/main/LICENSE" target="_blank" rel="noopener noreferrer">license text</a>.</dd>
<dt>DM32-nxdn-p25</dt><dd>A firmware for the Baofeng DM-32, the handheld this gateway is tested with. By lyra XE1POC (donttellmeimcute on GitHub) and contributors, from Open25-DM32 by tylerwatt12, and built on RadioFoundry. <a href="https://github.com/donttellmeimcute/DM32-nxdn-p25" target="_blank" rel="noopener noreferrer">Source</a>. GNU GPL version 3: <a href="https://github.com/donttellmeimcute/DM32-nxdn-p25/blob/main/LICENSE" target="_blank" rel="noopener noreferrer">license text</a>.</dd>
</dl>
<h3>The hotspot programs</h3>
<dl class="cred">
<dt>MMDVM-Host</dt><dd>Runs the radio. &copy; Jonathan Naylor G4KLX and others: Bryan Biedenkapp N2PLL, Thomas Sailer HB9JNX, SASANO Takayoshi JG1UAA, Ian Wraith, Chip Cuccio W0CHP, Adrian Musceac YO8RZZ, Simon Rune G7RZU, Shawn Chain BG5HHP, Geoffrey Merck F4FXL KC3FRA, Andrei Shcherbakov R2BMP, Patrick Maier DK5MP, Mathias Weyland HB9FRV, Robert H. Morelos-Zaragoza and Hard Consulting Corporation. <a href="https://github.com/g4klx/MMDVM-Host" target="_blank" rel="noopener noreferrer">Source</a>. GNU GPL version 2: <a href="https://github.com/g4klx/MMDVM-Host/blob/master/LICENCE" target="_blank" rel="noopener noreferrer">license text</a>.</dd>
<dt>DMRGateway</dt><dd>Joins the DMR networks. &copy; Jonathan Naylor G4KLX, Adrian Musceac YO8RZZ and Ian Wraith. <a href="https://github.com/g4klx/DMRGateway" target="_blank" rel="noopener noreferrer">Source</a>. GNU GPL version 2: <a href="https://github.com/g4klx/DMRGateway/blob/master/LICENCE" target="_blank" rel="noopener noreferrer">license text</a>. Changed here.</dd>
<dt>YSFGateway</dt><dd>Joins the YSF rooms. &copy; Jonathan Naylor G4KLX, Mathias Weyland HB9FRV, Robert H. Morelos-Zaragoza and DV Developer Group DJ0ABR. <a href="https://github.com/g4klx/YSFClients" target="_blank" rel="noopener noreferrer">Source</a>. GNU GPL version 2: <a href="https://github.com/g4klx/YSFClients/blob/master/LICENCE" target="_blank" rel="noopener noreferrer">license text</a>. Changed here.</dd>
<dt>NXDNGateway</dt><dd>Joins the NXDN rooms. &copy; Jonathan Naylor G4KLX. <a href="https://github.com/g4klx/NXDNClients" target="_blank" rel="noopener noreferrer">Source</a>. GNU GPL version 2: <a href="https://github.com/g4klx/NXDNClients/blob/master/LICENCE" target="_blank" rel="noopener noreferrer">license text</a>. Changed here.</dd>
<dt>P25Gateway</dt><dd>Joins the P25 rooms. &copy; Jonathan Naylor G4KLX. <a href="https://github.com/g4klx/P25Clients" target="_blank" rel="noopener noreferrer">Source</a>. GNU GPL version 2: <a href="https://github.com/g4klx/P25Clients/blob/master/LICENCE" target="_blank" rel="noopener noreferrer">license text</a>. Changed here.</dd>
<dt>DStarGateway</dt><dd>Joins the D-Star rooms. &copy; Geoffrey Merck F4FXL / KC3FRA, Jonathan Naylor G4KLX, Thomas A. Early N7TAE, Michael Dirska DL1BFF and DV Developer Group DJ0ABR. <a href="https://github.com/g4klx/DStarGateway" target="_blank" rel="noopener noreferrer">Source</a>. GNU GPL version 2 or later: <a href="https://github.com/g4klx/DStarGateway/blob/master/LICENSE" target="_blank" rel="noopener noreferrer">license text</a>. Changed here.</dd>
<dt>M17Gateway</dt><dd>Joins the M17 rooms. &copy; Jonathan Naylor G4KLX. <a href="https://github.com/g4klx/M17Gateway" target="_blank" rel="noopener noreferrer">Source</a>. GNU GPL version 2: <a href="https://github.com/g4klx/M17Gateway/blob/master/LICENSE" target="_blank" rel="noopener noreferrer">license text</a>. Changed here.</dd>
<dt>DMR2YSF</dt><dd>Between DMR and YSF. &copy; Andy Uribe CA6JAU, Jonathan Naylor G4KLX, Mathias Weyland HB9FRV, Ian Wraith and Robert H. Morelos-Zaragoza, with Doug McLain AD8DP. <a href="https://github.com/juribeparada/MMDVM_CM" target="_blank" rel="noopener noreferrer">Source</a>. GNU GPL version 2: <a href="https://github.com/juribeparada/MMDVM_CM/blob/master/DMR2YSF/LICENCE" target="_blank" rel="noopener noreferrer">license text</a>. Its page adds: amateur and educational use only. Changed here.</dd>
<dt>DMR2NXDN</dt><dd>Between DMR and NXDN. &copy; Andy Uribe CA6JAU, Jonathan Naylor G4KLX, Mathias Weyland HB9FRV, Ian Wraith and Robert H. Morelos-Zaragoza. <a href="https://github.com/juribeparada/MMDVM_CM" target="_blank" rel="noopener noreferrer">Source</a>. GNU GPL version 2: <a href="https://github.com/juribeparada/MMDVM_CM/blob/master/DMR2NXDN/LICENSE" target="_blank" rel="noopener noreferrer">license text</a>. Its page adds: amateur and educational use only. Changed here.</dd>
<dt>DMR2P25</dt><dd>Between DMR and P25. &copy; Andy Uribe CA6JAU, Jonathan Naylor G4KLX, Doug McLain AD8DP, Mathias Weyland HB9FRV, Ian Wraith and Robert H. Morelos-Zaragoza. <a href="https://github.com/juribeparada/MMDVM_CM" target="_blank" rel="noopener noreferrer">Source</a>. GNU GPL version 2 or later: <a href="https://github.com/juribeparada/MMDVM_CM/blob/master/DMR2P25/LICENSE" target="_blank" rel="noopener noreferrer">license text</a>. Its page adds: amateur and educational use only. Changed here. Four of its files, DMRData and Utils, are under version 2 only. It is built with the voice coder of OP25, which is under version 3, and those two versions can't be combined in a program that is passed on. So it is built on this Pi, for use on this Pi.</dd>
<dt>DMR2DSTAR</dt><dd>Between DMR and D-Star, made here from DMR2M17. &copy; Doug McLain AD8DP, Andy Uribe CA6JAU, Jonathan Naylor G4KLX, Mathias Weyland HB9FRV, Ian Wraith and Robert H. Morelos-Zaragoza. <a href="https://github.com/juribeparada/MMDVM_CM" target="_blank" rel="noopener noreferrer">Source</a>. GNU GPL version 2 or later: <a href="https://github.com/juribeparada/MMDVM_CM/blob/master/DMR2M17/LICENSE" target="_blank" rel="noopener noreferrer">license text</a>. Its page adds: amateur and educational use only. Changed here. Its D-Star side was written for this gateway. Four of its files, DMRData and Utils, are under version 2 only. It is built with the voice coder of OP25, which is under version 3, and those two versions can't be combined in a program that is passed on. So it is built on this Pi, for use on this Pi.</dd>
<dt>DMR2M17</dt><dd>Between DMR and M17. &copy; Doug McLain AD8DP, Andy Uribe CA6JAU, Jonathan Naylor G4KLX, Mathias Weyland HB9FRV, Ian Wraith and Robert H. Morelos-Zaragoza. <a href="https://github.com/juribeparada/MMDVM_CM" target="_blank" rel="noopener noreferrer">Source</a>. GNU GPL version 2 or later: <a href="https://github.com/juribeparada/MMDVM_CM/blob/master/DMR2M17/LICENSE" target="_blank" rel="noopener noreferrer">license text</a>. Its page adds: amateur and educational use only. Changed here. Four of its files, DMRData and Utils, are under version 2 only. It is built with the voice coder of OP25, which is under version 3, and those two versions can't be combined in a program that is passed on. So it is built on this Pi, for use on this Pi.</dd>
<dt>Codec 2</dt><dd>The M17 voice coder, inside DMR2M17. &copy; 2009-2012 David Rowe and Perens LLC. <a href="https://github.com/drowe67/codec2" target="_blank" rel="noopener noreferrer">Source</a>. GNU LGPL version 2.1: <a href="https://github.com/drowe67/codec2/blob/main/COPYING" target="_blank" rel="noopener noreferrer">license text</a>. It holds KISS FFT, &copy; 2003-2010 Mark Borgerding, BSD license.</dd>
<dt>OP25</dt><dd>The voice coder in DMR2P25, DMR2DSTAR and DMR2M17. &copy; 2009 Pavel Yazev (IMBE), 2013-2016 Max H. Parke KA1RBI (AMBE), and the mbelib author, 2010. This copy is kept by <a href="https://github.com/boatbod/op25" target="_blank" rel="noopener noreferrer">boatbod</a>. GNU GPL version 3 or later: <a href="https://www.gnu.org/licenses/gpl-3.0.html" target="_blank" rel="noopener noreferrer">license text</a>. The mbelib part: ISC license. Patents may apply to these voice coders.</dd>
</dl>
<h3>Used by these programs</h3>
<dl class="cred">
<dt>Eclipse Mosquitto</dt><dd>Carries messages between the programs. &copy; Roger Light and others. <a href="https://github.com/eclipse-mosquitto/mosquitto" target="_blank" rel="noopener noreferrer">Source</a>. EPL 2.0 or EDL 1.0: <a href="https://github.com/eclipse-mosquitto/mosquitto/blob/master/LICENSE.txt" target="_blank" rel="noopener noreferrer">license text</a>.</dd>
<dt>JSON for Modern C++</dt><dd>&copy; 2013-2026 Niels Lohmann. <a href="https://github.com/nlohmann/json" target="_blank" rel="noopener noreferrer">Source</a>. MIT: <a href="https://github.com/nlohmann/json/blob/develop/LICENSE.MIT" target="_blank" rel="noopener noreferrer">license text</a>.</dd>
<dt>Readex Pro</dt><dd>The font of this page. By Thomas Jockin, Nadine Chahine, Bonnie Shaver-Troup and others. &copy; 2018 The Readex Pro Project Authors. <a href="https://github.com/ThomasJockin/readexpro" target="_blank" rel="noopener noreferrer">Source</a>. SIL OFL 1.1: <a href="https://github.com/ThomasJockin/readexpro/blob/master/OFL.txt" target="_blank" rel="noopener noreferrer">license text</a>.</dd>
<dt>System</dt><dd>Debian or Raspberry Pi OS, Python, Git, GNU make and the GNU compiler, each under its own license: see /usr/share/doc on this Pi.</dd>
</dl>
<h3>Lists and data</h3>
<dl class="cred">
<dt>Pi-Star host files</dt><dd>DMR servers, YSF, NXDN, P25, D-Star and M17 rooms, and NXDN IDs. &copy; Andy Taylor MW0MWZ, <a href="https://www.pistar.uk/" target="_blank" rel="noopener noreferrer">pistar.uk</a>. The DMR list is from an idea by M0GLJ. The D-Star lists are made from xrefl.net, xreflector.net, dstargateway.org and the XLX reflector directory (xlxapi.rlx.lu). No license is stated.</dd>
<dt>DVRef</dt><dd>Reflector data in the YSF, NXDN, P25 and M17 lists provided by <a href="https://dvref.com/" target="_blank" rel="noopener noreferrer">DVRef</a>: <a href="https://dvref.com/aup/" target="_blank" rel="noopener noreferrer">terms of use</a>.</dd>
<dt>radioid.net</dt><dd>The DMR user IDs, from <a href="https://radioid.net/" target="_blank" rel="noopener noreferrer">RadioID.net</a>. No license was found.</dd>
<dt>Last heard</dt><dd>From the public pages of BrandMeister, TGIF, FreeDMR, FreeSTAR, QuadNet, AmComm, ADN and Ham United. Each network owns its data.</dd>
</dl>
</div></section>
</div>
</main>
<div class="note" id="toastnote" hidden><div id="toast" role="status" hidden></div><button class="btn small" type="button">OK</button></div>
<div id="uf-overlay" role="dialog" aria-modal="true" aria-labelledby="uf-title" hidden><div id="uf-box" tabindex="-1"><div id="uf-hdr"><h2 id="uf-title"></h2><div id="uf-hdr-right">
<div class="find-bar"><input class="find-inp" id="uf-find-inp" type="text" placeholder="Find" aria-label="Find in this file" spellcheck="false" autocomplete="off" autocapitalize="none"><span class="find-count" id="uf-find-count" role="status"></span><button class="btn small" type="button" id="uf-find-prev" aria-label="Previous match" disabled>Prev</button><button class="btn small" type="button" id="uf-find-next" aria-label="Next match" disabled>Next</button></div>
<button class="btn small green" type="button" id="uf-save" disabled>Save</button><button class="btn small" type="button" id="uf-copy">Copy</button><button class="btn small" type="button" id="uf-close">Close</button></div></div>
<div id="uf-toolbar"><span id="uf-path"></span><button class="btn small" type="button" id="uf-reload">Reload</button><button class="btn small red" type="button" id="uf-undo" hidden>Undo my changes</button><p id="uf-status" role="status"></p></div>
<textarea id="uf-textarea" aria-label="The file's text" spellcheck="false" autocomplete="off" autocapitalize="off" autocorrect="off" data-gramm="false"></textarea></div></div>
<dialog id="ask" aria-labelledby="askt"><h2 id="askt"></h2><p id="askp"></p><div class="acts"><button class="btn" type="button" id="askno">Cancel</button><button class="btn" type="button" id="askalt" hidden></button><button class="btn amber" type="button" id="askyes">OK</button></div></dialog>
<script nonce="__NONCE__">
(function(){
"use strict";
const $=(id)=>document.getElementById(id);
const phone=/\bGatewayApp\//.test(navigator.userAgent);
const DESK=" That is on the dashboard, in a web browser.";
function say(t){
  if(!phone||!t)return t;
  t=t.replace(/([Pp])ress Start( again)?/g,(_,p)=>/ to tell /.test(t)?p+"ress Disconnect again":p==="P"?"Connect again":"connect again").replace("Start can't be used for TG 9 itself.","TG 9 itself can't be started from here.");
  return/\bSystem tab\b/.test(t)?t+DESK:t;
}
let radioTyped=false,tab="gateway",drawn="",drawnMore="",saved=null,power=0,editing="",favAt=-1,favKey="",favNet="",drafts={},netOpen=false,first=true,status=null,timer=0,logWhich="radio",logSliders="",busy=false,skew=0,heardAll=false,heardKey="",heardNets=[],inKey="";
function el(tag,cls,text){const n=document.createElement(tag);if(cls)n.className=cls;if(text!==undefined)n.textContent=text;return n;}
function put(node,kids){node.replaceChildren(...kids);}
let toastTimer=0,_copyCmdOnly=false;
function askText(text, opt) {
  var box = document.createElement('dialog'), form = document.createElement('form'), said = null;
  var p = document.createElement('div'), row = document.createElement('div'), inp;
  box.className = 'ask-box';
  p.className = 'ask-text'; p.textContent = text;
  form.appendChild(p);
  if (opt.show) {
    inp = document.createElement('textarea');
    inp.readOnly = true; inp.rows = 8; inp.value = opt.show;
    inp.setAttribute('aria-label', 'Text to copy');
    form.appendChild(inp);
  } else {
    var lab = document.createElement('label');
    inp = document.createElement('input');
    inp.type = 'text'; inp.autocomplete = 'off'; inp.spellcheck = false;
    lab.textContent = opt.label;
    lab.appendChild(inp);
    form.appendChild(lab);
  }
  row.className = 'ask-row';
  var no = document.createElement('button');
  no.type = 'button'; no.className = 'btn-copy'; no.textContent = opt.show ? 'Close' : 'Cancel';
  no.onclick = function() { box.close(); };
  row.appendChild(no);
  if (!opt.show) {
    var go = document.createElement('button');
    go.type = 'submit'; go.className = 'btn-run'; go.textContent = opt.go;
    row.appendChild(go);
  }
  form.onsubmit = function(e) { e.preventDefault(); if (!opt.show) said = inp.value; box.close(); };
  form.appendChild(row);
  box.appendChild(form);
  document.body.appendChild(box);
  return new Promise(function(done) {
    box.onclose = function() { box.remove(); done(said); };
    box.showModal();
    inp.focus();
    inp.select();
  });
}
function copyTextToClipboard(text, btn) {
  if (_copyCmdOnly) {
    var nl = String.fromCharCode(10), at = text.indexOf(nl + '$ '), end = text.lastIndexOf(nl + nl + '--- output ---');
    if (at < 0) return;
    text = text.slice(at + 3, end > at ? end : text.length);
    if (_copyCmdOnly !== 'raw') text = pasteCmd(text);
  }
  function flip(ok) {
    if (!btn) return;
    var original = btn.getAttribute('data-original-label') || btn.textContent;
    btn.setAttribute('data-original-label', original);
    btn.textContent = ok ? 'Copied!' : 'Copy failed';
    btn.classList.toggle('copied', ok);
    setTimeout(function() {
      btn.textContent = original;
      btn.classList.remove('copied');
    }, 1200);
  }
  function fallbackCopy() {
    var ta = document.createElement('textarea');
    ta.value = text;
    ta.style.position = 'fixed';
    ta.style.opacity = '0';
    document.body.appendChild(ta);
    ta.focus();
    ta.select();
    var ok = false;
    try { ok = document.execCommand('copy'); } catch (e) { ok = false; }
    document.body.removeChild(ta);
    if (ok) { flip(true); } else {
      askText('Copy failed automatically — copy manually:', {show: text});
      flip(false);
    }
  }
  if (navigator.clipboard && navigator.clipboard.writeText && window.isSecureContext) {
    navigator.clipboard.writeText(text).then(function() { flip(true); }).catch(fallbackCopy);
  } else {
    fallbackCopy();
  }
}
function pasteCmd(cmd) {
  var c = String(cmd || '').trim();
  if (!c) return '';
  if (c.indexOf('sudo ') === 0 && !/[;&|!<>(){}#\n]/.test(c)) return c;
  return 'sudo sh -c ' + "'" + c.split("'").join("'" + '"' + "'" + '"' + "'") + "'";
}
const gone={next:"",pend:"",fail:""};
function seen(n,on){n.hidden=!on;n.parentNode.hidden=!on;$("notes").hidden=![...$("notes").children].some((x)=>!x.hidden);}
function tell(n,text,key){
  if(tab==="gateway"&&gone[key]!==text)gone[key]="";
  if(n.textContent!==text)n.textContent=text;
  n.dataset.key=key;seen(n,!!text&&!(tab==="gateway"&&gone[key]));
}
function seat(){
  if(tab==="gateway"){$("notes").prepend($("toastnote"),$("nextnote"));seen($("next"),false);}
  else{document.querySelector("nav").before($("nextnote"));$("app").after($("toastnote"));}
}
function dismiss(e){
  const note=e.currentTarget,n=note.firstElementChild;
  if(tab!=="gateway"||e.target.tagName!=="BUTTON"&&String(getSelection()))return;
  if(n.id==="toast")clearTimeout(toastTimer);else gone[n.dataset.key]=n.textContent;
  const held=note.contains(document.activeElement);seen(n,false);
  if(held)(document.querySelector("#notes .note:not([hidden])>button")||$("tab-gateway")).focus({preventScroll:true});
}
function toast(text,bad){const t=$("toast");t.textContent=say(text);t.className=bad?"bad":"";seen(t,true);if(tab==="gateway")setTimeout(()=>{const at=t.parentNode.getBoundingClientRect();const low=$("trow").getBoundingClientRect().bottom+8;if(phone||at.top<0||at.bottom>innerHeight)t.parentNode.scrollIntoView({block:"nearest"});else if(low>at.top&&low<at.bottom+8)scrollBy(0,low-at.top);},0);clearTimeout(toastTimer);toastTimer=setTimeout(()=>seen(t,false),bad?9000:5000);}
async function api(path,body){
  const raw=body instanceof Blob,opt=body===undefined?{}:{method:"POST",headers:{"Content-Type":raw?"application/octet-stream":"application/json","X-Requested-With":"XMLHttpRequest"},body:raw?body:JSON.stringify(body)};
  let r,d;
  try{r=await fetch(path,opt);d=await r.json();}catch(e){throw new Error("This Pi does not answer.");}
  if(r.status===401&&path!=="/api/login"){showLogin();throw new Error("Log in first.");}
  if(!r.ok)throw new Error(d.message||"It failed.");
  return d;
}
function showLogin(){clearTimeout(timer);status=null;shutFile();$("app").hidden=true;$("top").hidden=true;$("login").hidden=false;}
async function showApp(){$("login").hidden=true;$("top").hidden=false;$("app").hidden=false;first=true;await loadSettings();tick();}
function ask(title,text,yes,cls,alt){
  return new Promise((done)=>{const d=$("ask");$("askt").textContent=title;$("askp").textContent=text;const b=$("askyes");b.textContent=yes;b.className="btn "+(cls||"amber");
    let said=false;$("askalt").hidden=!alt;$("askalt").textContent=alt||"";$("askalt").onclick=()=>{said="alt";d.close();};b.onclick=()=>{said=true;d.close();};$("askno").onclick=()=>d.close();d.onclose=()=>done(said);d.showModal();$("askno").focus();});
}
const pad=(n)=>String(n).padStart(2,"0");
function span(s){s=Math.max(0,Math.floor(s));const d=Math.floor(s/86400),h=Math.floor(s%86400/3600),m=Math.floor(s%3600/60);return d?d+" d "+pad(h)+":"+pad(m):h?h+" h "+m+" min":m?m+" min":s+" s";}
function talk(s){s=Math.round(s);const h=Math.floor(s/3600),m=Math.floor(s%3600/60);return h?h+" h "+m+" min":m?m+" min "+s%60+" s":s+" s";}
function clock24(t){return new Date(t*1000).toLocaleTimeString([],{hour:"2-digit",minute:"2-digit",hour12:false});}
function stamp(t){return new Date(t*1000).toLocaleString([],{month:"short",day:"numeric",hour:"2-digit",minute:"2-digit"});}
function clock(t){return new Date(t*1000).toLocaleTimeString([],{hour:"2-digit",minute:"2-digit"});}
function facts(node,rows){put(node,rows.map(([k,v,c])=>{const d=el("div");d.append(el("dt","",k),el("dd",c||"",v));return d;}));}
function fill(sel,rows){put(sel,rows.map(([v,t])=>{const o=el("option","",t);o.value=v;return o;}));}
function pickRow(node,names,now,onpick){put(node,names.map(([v,t])=>{const b=el("button","",t);b.type="button";b.setAttribute("aria-pressed",String(v===now));b.addEventListener("click",()=>{onpick(v);const p=node.querySelector("[aria-pressed=true]");if(p)p.focus();});return b;}));}
function freqNote(){
  const n=$("freqnote"),raw=$("freq").value.trim(),f=parseFloat(raw);
  let text="Outside the satellite segments. Check your local band plan too.",cls="hint ok";
  if(!/^\d{3}(\.\d{1,5})?$/.test(raw)||!((f>=136&&f<=174)||(f>=400&&f<=480))){text="The DM-1701 covers 136-174 and 400-480 MHz.";cls="hint bad";}
  else if((f>=145.8&&f<=146)||(f>=435&&f<=438)){text="This is in a satellite segment. BrandMeister asks hotspots to stay out of it.";cls="hint warn";}
  else if(!((f>=144&&f<=148)||(f>=420&&f<=450))){text="This is outside the US amateur bands (144-148 and 420-450 MHz). Check that your license covers it.";cls="hint warn";}
  n.textContent=text;n.className=cls;
}
function drawPower(){
  pickRow($("power"),saved.powers.map((t,i)=>[i,t]),power,(v)=>{power=v;radioTyped=true;drawPower();});
  const hot=power>1,n=$("pownote");n.textContent=hot?"More heat and battery use on long calls. A hotspot in the same room rarely needs it.":"Enough for a handheld in or near the house.";n.className=hot?"hint warn":"hint";
}
function showRadio(){radioTyped=false;const r=saved.radio;$("freq").value=r.freq;$("cc").value=r.cc;$("call").value=r.call;$("did").value=r.id;$("suffix").value=r.suffix;$("nxid").value=r.nxid;$("nxend").value=r.nxend;$("m17end").value=r.m17end;$("cwid").value=r.cwid;$("limit").value=r.limit;power=r.power;drawPower();freqNote();nxNote();}
const modeNet=(mode)=>saved.nets.find((n)=>n.on&&n.rooms&&n.rooms.mode===mode);
function nxNote(){
  const n=modeNet("NXDN"),own=n&&n.rooms.own,end=$("nxend").value,call=$("call").value.trim().toUpperCase()||"your call sign";$("nxset").hidden=!n;$("nxid").placeholder=own&&!own.typed?String(own.id):"";
  $("nxnote").textContent="The rooms list this gateway as "+call+(end?"-"+end:"")+". An ending such as 2 tells it apart from your other node there. When you talk, people see your call sign and NXDN ID.";
  const two=$("m17end").value;$("m17set").hidden=!modeNet("M17");
  $("m17note").textContent="The rooms see you as "+call+(two?"-"+two:"")+". An ending such as AB tells this gateway apart from your other node there.";
}
function hotLine(){
  const r=saved.radio,need=[r.call?"":"call sign",r.id?"":"DMR ID"].filter(Boolean).join(" and ");
  nxNote();put($("hotline"),[el("span","",[r.freq+" MHz","color code "+r.cc,r.call,r.id?r.id+"-"+r.suffix:""].filter(Boolean).join(", ")),el("span","warn",need?", needs your "+need:"")]);
}
function saveNames(){$("rsave").textContent=saved.installed?"Save and restart hotspot":"Save";}
const roomsOf=(name)=>(saved&&saved.nets.find((n)=>n.name===name)||{}).rooms||null;
const modeOf=(name)=>(roomsOf(name)||{}).mode||"";
const byName=(net)=>!!(roomsOf(net)||{}).names,ABC="ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789";
let tmodLook=()=>{};
const SPELL={"M17":(x)=>x<46656?"M17-"+[1296,36,1].map((y)=>ABC[Math.floor(x/y)%36]).join(""):"","D-Star":(x,net)=>x<3000?["XRF","DCS","REF"][Math.floor(x/1000)]+String(x%1000).padStart(3,"0"):(roomsOf(net).repeaters.find((r)=>r.at===x-3000)||{call:""}).call},LIKE={"M17":"M17-USA","D-Star":"XRF012"};
const named=(t,net)=>{const spell=byName(net)&&SPELL[modeOf(net)],n=t-10000,x=spell&&/^\d+$/.test(t)&&n>=0?spell(Math.floor(n/26),net):"";return spell&&t==="1"?"ECHO":x?x+" "+ABC[n%26]:t;};
const roomText=(t,net)=>named(t,net).padStart(roomsOf(net).digits,"0"),shortText=(t,net)=>named(t,net).replace(/^M17-|#/,"");
const tgText=(t,net)=>roomsOf(net)&&t!=="4000"?"Room "+roomText(t,net):t.endsWith("#")?"Private "+t.slice(0,-1):"TG "+t;
const favTitle=(f,net)=>f.label+(new RegExp("\\b0*"+shortText(f.num,net)+"\\b").test(f.label)?"":", "+tgText(f.num,net));
const placeText=(p)=>p&&p.tg?tgText(p.tg,p.net)+(p.name?" "+p.name:"")+(p.net?" on "+p.net:""):"";
const plain=(v)=>v.replace(/[^0-9#]/g,"").replace(/#(?=.)/g,"");
const solo=(t)=>/^(ECHO|1|\d{5,})?$/.test(t.trim()),joined=(t,m)=>m&&m.value&&!solo(t)?t.trim()+" "+m.value:t.trim();
const PARTS={"M17":/^((?:M17-)?[A-Z0-9]{3})[ -]?([A-Z])$/,"D-Star":/^((?:XRF|DCS|REF)-?\d{1,3}(?=[ -]?[A-Z])|[A-Z0-9]{3,6}(?=[ -]))[ -]?([A-Z])$/};
function modules(t,m,then,mode){
  const look=()=>{const v=t.value.trim();m.disabled=!!v&&solo(v);if(m.disabled)m.value="";m.classList.toggle("want",!solo(v)&&!m.value);};
  const part=()=>{const x=(PARTS[mode()]||PARTS["M17"]).exec(t.value.trim());if(x&&t.value.trim()!=="ECHO"){t.value=x[1];m.value=x[2];}look();};
  fill(m,[["","Module"],...[...ABC.slice(0,26)].map((x)=>[x,"Mod-"+x])]);part();
  t.addEventListener("input",look);t.addEventListener("change",()=>{part();then();});m.addEventListener("change",()=>{look();then();});return look;
}
const typedNum=(v,net)=>byName(net)?v.toUpperCase().replace(/[^A-Z0-9 -]/g,""):plain(v);
const byId=$,_edCollapsed={},sectionOf=(name)=>"eds-TGS-"+name;
function toggleEdSection(id){
  const el = byId(id);
  if(!el) return;
  _edCollapsed[id] = !_edCollapsed[id];
  el.style.display = _edCollapsed[id] ? 'none' : '';
  // Update button label on the sibling header
  const hdr = el.previousElementSibling;
  if(hdr){
    const btn = hdr.querySelector('button');
    if(btn) btn.textContent = _edCollapsed[id] ? 'Show' : 'Hide';
  }
}
function applyEdCollapsed(){
  Object.entries(_edCollapsed).forEach(([id, collapsed]) => {
    const el = byId(id);
    if(!el) return;
    el.style.display = collapsed ? 'none' : '';
    const hdr = el.previousElementSibling;
    if(hdr){ const btn = hdr.querySelector('button'); if(btn) btn.textContent = collapsed ? 'Show' : 'Hide'; }
  });
}
function foldMarks(){for(const b of document.querySelectorAll("[data-fold]"))b.setAttribute("aria-expanded",String(!_edCollapsed[b.dataset.fold]));}
function fold(id,shut){_edCollapsed[id]=shut;applyEdCollapsed();foldMarks();}
const ICON={up:"M8 13V3M3.5 7.5 8 3l4.5 4.5",drop:"M3.5 3.5l9 9M12.5 3.5l-9 9"};
function icon(name,label,cls,work){const b=el("button","btn icon"+cls),v=document.createElementNS("http://www.w3.org/2000/svg","svg"),p=document.createElementNS("http://www.w3.org/2000/svg","path");
  b.type="button";b.setAttribute("aria-label",label);v.setAttribute("viewBox","0 0 16 16");v.setAttribute("aria-hidden","true");p.setAttribute("d",ICON[name]);v.append(p);b.append(v);b.addEventListener("click",()=>work(b));return b;}
function keep(sel,rows){const was=sel.value;fill(sel,rows);if(rows.some(([v])=>v===was))sel.value=was;}
const blankRow=()=>({label:"",num:""});
const written=(r)=>!!(r.label.trim()||r.num);
const savedOn=(name)=>saved.favs.filter((f)=>f.net===name).map((f)=>({label:f.label,num:named(f.num,name),net:name}));
const typedOn=(name)=>drafts[name].filter(written).map((r)=>({label:r.label.trim(),num:r.num,net:name}));
const changed=(name)=>JSON.stringify(typedOn(name))!==JSON.stringify(savedOn(name));
const unsaved=()=>saved.nets.some((n)=>changed(n.name));
const count=(n,one)=>n+" "+one+(n===1?"":"s");
function take(next,at,drop){
  const was=saved?saved.nets.map((n)=>n.name):[],mine={},now=at>=0&&next.nets[at]?next.nets[at].name:"";
  if(!drop)for(const n of was)if(changed(n))mine[n]=drafts[n];
  if(now&&!was.includes(now)&&mine[was[at]])mine[now]=mine[was[at]];
  saved=next;drafts={};
  for(const n of saved.nets){const r=drafts[n.name]=mine[n.name]||savedOn(n.name);while(r.length<10||r.length%10)r.push(blankRow());}
}
function editNote(){
  const on=unsaved(),p=$("enote"),all=saved.favs.length,t=on?"Favorites not saved yet.":count(saved.nets.length,"network")+", "+count(all,"favorite")+(all?": "+saved.nets.map((n)=>[savedOn(n.name).length,n.name]).filter(([c])=>c).map(([c,n])=>c+" on "+n).join(", "):"")+".";
  $("savebar").classList.toggle("dirty",on);for(const b of [$("esave"),...document.querySelectorAll("[data-save]")])b.disabled=!on;p.className=on?"warn":"";if(p.textContent!==t)p.textContent=t;
  document.documentElement.style.setProperty("--bar",$("savebar").getBoundingClientRect().height+"px");
}
function redraw(name,i,want){
  drawCards();const c=$(sectionOf(name)),r=[...c.querySelectorAll(".slot")].slice(0,i+1).filter((x)=>!x.matches(".blank")).pop(),b=r?r.querySelector(want+":not(:disabled)")||r.querySelector(".red"):c.previousElementSibling.querySelector(".acts .btn:last-child");
  b.focus({preventScroll:true});
}
function slot(name,rows,i,more){
  const f=rows[i],k=name+" favorite "+(i+1),d=el("div","slot"),n=el("input","n"),t=el("input","t"),m=byName(name)?el("select"):null;
  const up=icon("up","Move "+k+" up","",()=>{[rows[i-1],rows[i]]=[rows[i],rows[i-1]];redraw(name,i-1,".btn");}),off=icon("drop","Clear "+k," red",()=>{rows.splice(i,1);rows.push(blankRow());redraw(name,i,".red");});
  const note=()=>{mark();editNote();if(status)drawNets(status);},mark=()=>{const on=written(f);up.disabled=!i||!on;d.classList.toggle("blank",!on);d.classList.toggle("new",on&&!savedOn(name).some((x)=>x.num===f.num&&x.label===f.label.trim()));more.hidden=!rows.every(written);};
  for(const [x,key,hint,size,say] of [[n,"label","Name",40,", name"],[t,"num",m?LIKE[modeOf(name)]:roomsOf(name)?"Room":"TG",9,m?", reflector":roomsOf(name)?", room number":", talkgroup number"]]){
    x.value=f[key];x.placeholder=hint;x.maxLength=size;x.autocomplete="off";x.setAttribute("aria-label",k+say);
    x.addEventListener("input",()=>{if(key==="num")x.value=typedNum(x.value,name);f[key]=key==="num"?joined(x.value,m):x.value;note();});}
  t.inputMode=m?"text":"numeric";d.append(el("span","",String(i+1)),n,t,...m?[m]:[],up,off);
  if(m){m.setAttribute("aria-label",k+", module");modules(t,m,()=>{const was=t.value.trim();f.num=joined(was,m);if(m.value&&was&&f.label.replace(/ [A-Z]$/,"")===was)n.value=f.label=f.num;note();},()=>modeOf(name));}
  mark();return d;
}
function netCard(n){
  const id=sectionOf(n.name),rows=drafts[n.name],c=el("section","card"),h=el("div","nethead"),top=el("div","nettop"),w=el("div"),t=el("h2"),a=el("div","acts"),hide=el("button","btn small","Hide"),set=el("button","btn small",n.rooms?n.on?"Turn off":"Turn on":"Settings"),box=el("div"),g=el("div","slots"),more=el("div","acts under"),b=el("button","btn small","10 more rows"),keepIt=el("button","btn small green","Save");
  hide.type=set.type=b.type=keepIt.type="button";keepIt.dataset.save=n.name;hide.dataset.fold=id;hide.setAttribute("aria-controls",id);if(!n.rooms)set.dataset.net=n.name;t.id=id+"-name";box.id=id;
  for(const x of [hide,set,b,keepIt])x.setAttribute("aria-describedby",t.id);
  keepIt.addEventListener("click",()=>saveFavs(keepIt));
  set.addEventListener("click",()=>{if(n.rooms){bridgeSwitch(set,n);return;}if(netOpen&&editing===n.name){closeNet();return;}openNet(n);$("nform").scrollIntoView({block:"nearest"});$(n.has_password?"nnet":"nword").focus();});
  b.addEventListener("click",()=>{const at=rows.length;while(rows.length<at+10)rows.push(blankRow());drawCards();$(id).querySelectorAll(".slot")[at].querySelector("input").focus();});
  t.append(el("span","dot"),el("span","",n.name));w.append(t,el("small"));a.append(hide,set);top.append(w,a);h.append(top);
  g.style.gridTemplateRows="repeat("+rows.length/2+",auto)";more.append(keepIt,b);rows.forEach((f,i)=>g.append(slot(n.name,rows,i,b)));if(n.rooms&&n.on)box.append(finder(n).box);box.append(g);
  if(n.rooms){const num=(saved.favs.find((f)=>f.net===n.name)||{num:n.rooms.sample}).num,own=n.rooms.own;box.append(el("p","hint under","These are "+n.rooms.what+" rooms, heard on your DMR handheld. "+(n.rooms.names?"Type the reflector's name and pick its module, "+named(num,n.name).replace(" "," and Mod-")+". Each module is a room of its own, and you are in one at a time"+(n.rooms.mode==="D-Star"?". REF reflectors only take call signs that are registered for D-Star. A repeater works the same way once it is under Repeaters below":""):"Type the room's number, "+named(num,n.name))+". On the handheld it is "+(n.prefix*1e6+Number(num))+", and "+n.prefix+"000000 leaves the room."+(!own||!n.on?"":(own.typed?" The rooms see the NXDN ID you typed, "+own.id+"."+(own.taken?" The list gives that number to "+own.taken+", so check it.":""):own.listed?" The rooms see your NXDN ID, "+own.id+", found by your call sign.":" Your call sign has no NXDN ID yet, so the rooms see the end of your DMR ID, "+own.id+". radioid.net gives out NXDN IDs.")+" To change it, use the Hotspot settings card.")));}
  if(n.on&&(!n.rooms||n.rooms.level!==null))box.append(levelBox(n));
  if(!n.rooms&&n.prefix){const num=(savedOn(n.name).find((f)=>/^\d{1,6}$/.test(f.num))||{num:"31665"}).num;box.append(el("p","hint under","Type the plain number, "+num+". On the handheld it is "+n.prefix+num.padStart(6,"0")+"; if you type that, it is saved as "+num+"."));}
  box.append(more);
  if(n.rooms&&n.on&&n.rooms.tone)box.append(toneBox(n));
  if(n.rooms&&n.on&&n.rooms.repeaters)box.append(repeaterBox(n));
  c.append(h,box);return c;
}
function placeForm(){
  const c=netOpen&&editing?$(sectionOf(editing)):null;if(!c&&editing){netOpen=false;editing="";}
  (c?c.previousElementSibling:$("ncard")).append($("nform"));$("nform").hidden=!netOpen;$("ncard").hidden=!netOpen||!!c;
  for(const b of document.querySelectorAll("[data-net]"))b.setAttribute("aria-expanded",String(!!c&&b.dataset.net===editing));
}
function drawCards(){
  $("ncard").append($("nform"));
  for(const n of saved.nets)if(_edCollapsed[sectionOf(n.name)]===undefined)_edCollapsed[sectionOf(n.name)]=true;
  put($("nets"),saved.nets.length?saved.nets.map(netCard):[el("p","hint","No networks yet.")]);
  applyEdCollapsed();foldMarks();placeForm();if(status)drawNets(status);editNote();
}
function showLists(){hotLine();const was=$("tnet").value;keep($("tnet"),saved.nets.filter((n)=>n.on&&n.has_password&&n.ready).map((n)=>[n.name,n.name]));if($("tnet").value!==was)favNet="";for(const o of $("tnet").options)o.dataset.mode=modeOf(o.value);drawCards();favKey="";if(status)drawFavs(status);}
async function reload(at,drop){take(await api("/api/settings"),at,drop);$("fhere").hidden=!saved.node;showLists();drawName();drawServer();findRooms();}
function bridgeSwitch(button,n){act(button,async()=>{const d=await api("/api/net",{action:"save",was:n.name,net:{on:!n.on}});_edCollapsed[sectionOf(n.name)]=n.on;await reload();loadIds();return d;});}
function levelBox(n){
  const d=el("div","under"),l=el("div","lab",n.rooms?"Your voice in the "+n.rooms.mode+" rooms":"Your voice on "+n.name),p=el("div","pick four"),h=el("p","hint","Raise it when "+(n.rooms?"the rooms say":"others say")+" you are too quiet. The voice you hear stays the same."),id="lv-"+(n.rooms?n.rooms.mode:"net"+saved.nets.indexOf(n)),at=n.rooms||n;
  l.id=id;h.id=id+"-note";h.style.marginTop="6px";p.setAttribute("role","group");p.setAttribute("aria-labelledby",l.id);p.setAttribute("aria-describedby",h.id);
  const draw=()=>pickRow(p,[[0,"As it comes"],[3,"+3 dB"],[6,"+6 dB"],[9,"+9 dB"]],at.level,(v)=>{if(v!==at.level)act(p,async()=>{const r=await api("/api/net",{action:"save",was:n.name,net:{level:v}}),had=p.contains(document.activeElement);at.level=v;draw();if(had)p.querySelector("[aria-pressed=true]").focus({preventScroll:true});return r;});});
  const g=el("div","pick helps"),w=el("p","hint"),marks=()=>{for(const b of g.children){const on=at.help[b.dataset.help];b.textContent=b.dataset.name+(on?": On":": Off");b.setAttribute("aria-pressed",String(on));}};
  w.id=id+"-help";w.style.marginTop="6px";g.setAttribute("role","group");g.setAttribute("aria-label","Automatic help for your voice");g.setAttribute("aria-describedby",w.id);
  w.textContent="Automatic level brings your voice to an even loudness and learns while you talk; it starts from the choice above. Quieter pauses turns down the noise between words. Loud word control holds back the loudest words. Turn one off if your voice gets worse.";
  for(const [key,name] of [["auto","Automatic level"],["pauses","Quieter pauses"],["peaks","Loud word control"]]){const b=el("button");b.type="button";b.dataset.help=key;b.dataset.name=name;
    b.addEventListener("click",async()=>{const had=document.activeElement===b;await act(b,async()=>{const v=!at.help[key],r=await api("/api/net",{action:"save",was:n.name,net:{help:{[key]:v}}});at.help[key]=v;marks();return r;});if(had&&document.activeElement===document.body)b.focus({preventScroll:true});});g.append(b);}
  marks();draw();d.append(l,p,h,g,w);return d;
}
const dB=(v)=>(v>0?"+":"")+v+" dB";
function toneBox(n){
  const d=el("div","under toneset"),rows=el("div","tone"),acts=el("div","acts"),zero=el("button","btn small","Back to 0"),h=el("p","hint","At 0 the tone is that of a D-Star voice chip. More bass helps when a voice is thin or tinny, less treble when it is harsh. ECHO goes both ways, so it plays all four."),all=[];
  let wait=0,saving=false,again=false;
  const show=(want)=>{for(const [key,i,o] of all){if(want)i.value=want[key];o.textContent=dB(Number(i.value));}zero.disabled=all.every(([,i])=>i.value==="0");};
  const save=async()=>{
    again=true;if(saving)return;saving=true;let ok=true;
    while(again&&ok){again=false;ok=await act(rows,async()=>{const now=Object.fromEntries(all.map(([key,i])=>[key,Number(i.value)])),r=await api("/api/net",{action:"save",was:n.name,net:{tone:now}});n.rooms.tone=now;return r;});}
    saving=false;if(!ok)show(n.rooms.tone);
  };
  h.id="tone-note";zero.type="button";
  for(const [way,title] of [["hear","The voice you hear"],["send","Your voice in the "+n.rooms.mode+" rooms"]]){
    const g=el("div"),t=el("h3","lab",title);g.setAttribute("role","group");g.setAttribute("aria-labelledby",t.id="tone-"+way);g.append(t);
    for(const [part,label] of [["bass","Bass"],["treble","Treble"]]){const key=way+"_"+part,[l,w,i,o]=slider("tone-"+way+"-"+part,label,-12,12,1,n.rooms.tone[key],dB(n.rooms.tone[key]));
      i.setAttribute("aria-describedby",h.id);i.addEventListener("input",()=>show());i.addEventListener("change",()=>{clearTimeout(wait);wait=setTimeout(save,400);});all.push([key,i,o]);g.append(l,w);}
    rows.append(g);
  }
  zero.addEventListener("click",()=>{show(Object.fromEntries(all.map(([key])=>[key,0])));clearTimeout(wait);save();});
  acts.append(zero);d.append(rows,h,acts);show();return d;
}
const reps={};
function repeaterBox(n){
  if(!reps.box){
    const f=reps,send=el("button","btn small green","Save repeater");
    Object.assign(f,{box:el("form","under reps"),list:el("div"),call:el("input"),mod:el("select"),link:el("select"),host:el("input"),send});f.box.autocomplete="off";
    const cell=(text,x,id,wide)=>{const d=el("div",wide||""),l=el("label","",text);l.htmlFor=x.id=id;d.append(l,x);return d;},row=el("div","row"),h=el("h3","lab","Repeaters"),acts=el("div","acts"),note=el("p","hint","What you say goes out on the repeater's own frequency, and you hear everything the repeater is linked to. With D-Plus the address can stay empty: the sign-in for REF reflectors also brings the addresses of repeaters.");
    row.append(cell("Call sign",f.call,"rpcall"),cell("Module",f.mod,"rpmod","slim"),cell("Link over",f.link,"rplink","slim"),cell("Address",f.host,"rphost","wide"));
    Object.assign(f.call,{maxLength:9,placeholder:"W1AW",autocapitalize:"characters",spellcheck:false});Object.assign(f.host,{maxLength:260,placeholder:"Name or IP address",inputMode:"url",autocapitalize:"none",spellcheck:false});f.host.setAttribute("aria-describedby",note.id="rpnote");
    fill(f.link,[["REF","D-Plus"],["XRF","DExtra"]]);modules(f.call,f.mod,()=>{},()=>"D-Star");f.mod.classList.remove("want");f.call.addEventListener("input",()=>{f.call.value=typedNum(f.call.value,f.name);});
    acts.append(send);f.box.append(h,f.list,row,acts,note);
    f.box.addEventListener("submit",(e)=>{e.preventDefault();const call=f.call.value.trim(),module=f.mod.value,name=f.name;act(send,async()=>{const d=await api("/api/net",{action:"save",was:name,net:{repeater:{call,module,link:f.link.value,host:f.host.value.trim()}}});f.call.value=f.mod.value=f.host.value="";f.link.value="REF";await reload();const num=call+" "+module;if(module&&!drafts[name].some((r)=>r.num===num))rowOn(name,num,num);return d;});});
  }
  reps.name=n.name;
  put(reps.list,n.rooms.repeaters.map((r)=>{
    const d=el("div","rep"),acts=el("div","step-actions"),edit=el("button","btn small","Change"),drop=el("button","btn small red","Remove"),mine=saved.favs.filter((f)=>f.net===n.name&&named(f.num,n.name).slice(0,-2)===r.call).length;
    edit.type=drop.type="button";edit.setAttribute("aria-label","Change "+r.call);drop.setAttribute("aria-label","Remove "+r.call);
    edit.addEventListener("click",()=>{reps.call.value=r.call;reps.mod.value="";reps.link.value=r.link;reps.host.value=r.host;reps.host.focus();});
    drop.addEventListener("click",async()=>{if(await ask("Remove "+r.call+"?","This Pi forgets the repeater"+(mine?" and its "+count(mine,"favorite"):"")+".","Remove","red"))act(drop,async()=>{const d=await api("/api/net",{action:"save",was:n.name,net:{repeater:{call:r.call,drop:true}}});drafts[n.name]=drafts[n.name].map((f)=>f.num.replace(/ [A-Z]$/,"")===r.call?blankRow():f);await reload();return d;});});
    acts.append(edit,drop);const text=el("div");text.append(el("b","",r.call),el("small","",(r.link==="REF"?"D-Plus":"DExtra")+", "+(r.host||"address from the D-Plus sign-in")));d.append(text,acts);return d;}));
  return reps.box;
}
const finders={};
function finder(n){
  if(!finders[n.name]){
    const f=finders[n.name]={name:n.name,box:el("div","rfind"),q:el("input"),note:el("p","hint"),list:el("div","rlist")},l=el("label","","Find a room"),id="rq-"+n.rooms.mode;
    l.htmlFor=f.q.id=id;f.note.id=id+"-note";f.q.setAttribute("aria-describedby",f.note.id);f.note.setAttribute("role","status");
    Object.assign(f.q,{maxLength:40,placeholder:n.rooms.names?"Name, such as USA":"Name, number or country",autocomplete:"off",autocapitalize:"none",spellcheck:false});
    f.q.addEventListener("focus",()=>want(roomsOf(f.name).list));f.q.addEventListener("input",()=>{clearTimeout(f.timer);f.timer=setTimeout(()=>find(f),300);});
    f.box.append(l,f.q,f.note,f.list);
  }
  return finders[n.name];
}
const findRooms=()=>Promise.all(Object.values(finders).map(find));
async function find(f){
  const q=f.q.value.trim(),r=roomsOf(f.name),note=(t)=>{f.note.textContent=t;};
  if(!r.count||!q){put(f.list,[]);note(r.count?r.count.toLocaleString("en-US")+(r.names?" reflectors. Type a name such as USA. ECHO plays back what you say.":" rooms. Type a name, a number, or a country such as US."):"The room list comes when you press in the box.");return;}
  let d;try{d=await api("/api/rooms?net="+encodeURIComponent(f.name)+"&q="+encodeURIComponent(q));}catch(e){note(e.message);return;}
  if(q!==f.q.value.trim())return;
  note(!d.found?"No room matches.":d.found>d.rooms.length?"The first "+d.rooms.length+" of "+d.found+". Type more to narrow it down.":d.letters?count(d.found,"reflector")+". Press one, then pick its module.":count(d.found,"room")+". Press one to add it.");
  put(f.list,d.rooms.map(([num,name,about])=>{const b=el("button","fav");b.type="button";b.append(el("span","",r.names?shortText(num,f.name).replace(d.letters?/ [A-Z]$/:"",""):roomText(num,f.name)),el("span","dot"),el("b","",name+(about&&!name.endsWith(about)?", "+about:"")));b.addEventListener("click",()=>rowOn(f.name,d.letters&&num!=="1"?name:num,name.slice(0,40).trim()));return b;}));
}
function rowOn(name,num,label){
  num=named(num,name);const r=drafts[name];let i=r.findIndex((x)=>x.num===num);const had=i>=0;
  if(!had){i=r.findIndex((x)=>!written(x));if(i<0){i=r.length;while(r.length<i+10)r.push(blankRow());}r[i].num=num;if(label)r[i].label=label;}
  show("edit");fold(sectionOf(name),false);drawCards();const c=$(sectionOf(name)),row=c.querySelectorAll(".slot")[i],pick=row.querySelector("select.want"),x=pick||(label&&!had?c.querySelector("[data-save]"):row.querySelector("input"));x.scrollIntoView({block:label?"nearest":"center"});x.focus({preventScroll:true});
  toast(had?tgText(num,name)+" is already under "+name+".":pick?"Pick the module of "+num+", then press Save.":label?label+" is in the list. Press Save to keep it.":"Give it a name, then press Save.");
}
const settled=()=>{if(!unsaved())return true;toast("Save your favorites first, or press Reload to drop the changes.",true);return false;};
const host=(a)=>a.replace(/:62031$/,"");
const serverOf=(a)=>{a=a.trim().toLowerCase();if(a&&!a.includes(":"))a+=":62031";return /(^|\.)brandmeister\.network:/.test(a)?"brandmeister.network":a;};
const mates=()=>{const at=serverOf($("naddr").value);return saved.nets.filter((x)=>x.name!==editing&&serverOf(x.address)===at);};
const forTgif=(with_)=>[$("nname").value].concat(with_.map((x)=>x.name)).some((x)=>/^\s*tgif/i.test(x))||/(^|\.)tgif\.network(:|$)/i.test($("naddr").value.trim());
function fillPre(open){
  const n=saved.nets.find((x)=>x.name===editing),with_=mates(),stays=n&&serverOf(n.address)===serverOf($("naddr").value),was=Number($("npre").value);
  const used=saved.nets.filter((x)=>!x.rooms&&x.name!==editing&&!with_.includes(x)).map((x)=>x.prefix),kept=saved.kept.filter(([p])=>p!==saved.tgif).map(([p])=>p),tgif=forTgif(with_),free=with_.length&&!stays?[with_[0].prefix]:saved.prefixes.filter((p)=>n&&p===n.prefix&&p!==saved.tgif||!used.includes(p)&&!kept.includes(p)&&(p!==saved.tgif||tgif));
  fill($("npre"),free.map((p)=>[p,p?String(p):"None"]));
  $("npre").value=[open||!free.includes(was)||(tgif&&!n&&was&&was===saved.prefix)?null:was,n?n.prefix:null,tgif&&saved.prefix?saved.tgif:null,saved.prefix,free[0]].find((p)=>p!==null&&free.includes(p));
  preNote();
}
function preNote(){const p=$("npre").value,n=$("nname").value.trim()||"this network";$("prenote").textContent=p==="0"?"Talkgroups you dial on the handheld go to "+n+" as they are, and so do private calls. One network can work this way.":"On the handheld, "+p+" goes in front: "+p+"031665 reaches TG 31665 on "+n+". Calls from it show the same way. On this page you type the plain number.";
  const w=mates().map((x)=>x.name);if(w.length)$("prenote").textContent+=" "+w.join(" and ")+(w.length>1?" are":" is")+" on the same server, so they share this prefix and one sign-in.";
  else if(!forTgif([]))$("prenote").textContent+=" "+saved.kept.map(([p,who],i)=>p+(i?" for ":" is kept for ")+who).join(", ").replace(/, ([^,]*)$/," and $1")+".";
  const lent=saved.lent.find((x)=>String(x[0])===p);if(lent)$("prenote").textContent+=" "+lent[1]+" uses "+p+" when it is on. If you turn it on, this network gets another prefix.";if(p.length>1)$("prenote").textContent+=" To dial it, the handheld has to take talkgroup numbers of 8 digits. Tuning on this page works with any handheld.";}
function wordNote(){const n=$("nname").value.trim().toLowerCase(),given=givenWord&&$("nword").value===givenWord,from=editing&&saved.nets.some((x)=>x.name===editing&&x.node);$("wordnote").textContent=(given?(inList($("naddr").value)?"This password came with the server list.":"Most networks use this password.")+" If the network gave you your own, type that one.":n.startsWith("brandmeister")||isBm($("naddr").value)?"You set this password in BrandMeister SelfCare, under Hotspot Security. It is not your SelfCare login password.":forTgif([])?"Your TGIF hotspot security key, from your profile on tgif.network.":"The network's own site gives the server and the hotspot password.")+" It is kept on this Pi."+(from?" This network comes from Node Controller on this Pi and follows it. If you change the server or the password here, this page keeps yours.":"");}
let givenWord="";
const OWN="|";
let netPick="",srvOwn=false,wanted="";
const isBm=(a)=>serverOf(a)==="brandmeister.network";
const inList=(a)=>{a=serverOf(a);return a&&saved.hosts.find((r)=>serverOf(r[0])===a);};
const mainNets=()=>saved.known.map(([n])=>n);
const smallNets=()=>[...new Set(saved.hosts.map((r)=>r[1]))].filter((n)=>!mainNets().includes(n)).sort((a,b)=>a.localeCompare(b,"en",{sensitivity:"base"}));
function serversOf(net){const here=saved.hosts.filter((r)=>r[1]===net).map((r)=>[host(r[0]),(r[2]==="Network"?"":r[2]+", ")+host(r[0])]),k=saved.known.find(([n])=>n===net);return here.length?here:k?k[1].map((a)=>[a,a]):[];}
function netOf(name,addr){
  if(isBm(addr))return mainNets()[0];if(/(^|\.)tgif\.network(:|$)/i.test(addr.trim()))return"TGIF";
  const hit=inList(addr);if(hit)return hit[1];
  name=name.trim().toLowerCase();return mainNets().concat(smallNets()).find((n)=>{n=n.toLowerCase();return name.startsWith(n)&&!/^[a-z]/.test(name.slice(n.length));})||"";
}
function choices(sel,first,groups,now){
  const opt=([v,t])=>{const o=el("option","",t);o.value=v;return o;};
  put(sel,[opt(["",first])].concat(groups.filter(([,rows])=>rows.length).flatMap(([label,rows])=>{if(!label)return rows.map(opt);const g=el("optgroup");g.label=label;g.append(...rows.map(opt));return[g];}),opt([OWN,"Type my own\u2026"])));
  sel.value=now;
}
function drawName(){
  const small=smallNets();if(netPick&&netPick!==OWN&&!mainNets().concat(small).includes(netPick))netPick=OWN;
  choices($("nnet"),"Pick a network",[["",mainNets().map((n)=>[n,n])],["Smaller networks",small.map((n)=>[n,n])]],netPick);
  $("nname").hidden=!netPick||netPick!==OWN&&$("nname").value===netPick;
}
function drawServer(){
  const net=netPick===OWN?netOf($("nname").value,$("naddr").value):netPick,rows=net?serversOf(net):[],at=host($("naddr").value.trim().toLowerCase()),listed=rows.some(([a])=>a===at),typed=srvOwn||!!at&&!listed;
  choices($("nsrv"),netPick?"Pick a server":"Pick the network first",[["",rows]],typed?OWN:listed?at:"");
  $("nsrv").disabled=!netPick;$("nsrv").hidden=!!netPick&&!rows.length;$("naddr").hidden=!netPick||!!rows.length&&!typed;
}
function giveWord(){
  const a=$("naddr").value.trim(),hit=inList(a),word=$("nword");
  if(!word.value||word.value===givenWord)word.value=givenWord=!a||isBm(a)||forTgif([])?"":hit&&hit[3]||saved.most;
}
function netForm(){drawName();drawServer();fillPre();wordNote();}
function pickNet(){
  const v=netPick=$("nnet").value,name=$("nname"),addr=$("naddr");srvOwn=false;
  if(v!==OWN){
    const taken=(n)=>saved.nets.some((x)=>x.name!==editing&&x.name.toLowerCase()===n.toLowerCase());
    let n=v,i=2;while(v&&taken(n))n=v.slice(0,21)+" "+i++;name.value=n;
    if(!v||netOf("",addr.value)!==v){const rows=v?serversOf(v):[],first=((saved.known.find(([k])=>k===v)||["",[]])[1])[0];addr.value=rows.length===1?rows[0][0]:first&&rows.some(([a])=>a===first)?first:"";}
  }
  giveWord();netForm();if(v===OWN){name.focus();name.select();}
}
function pickServer(){
  const v=$("nsrv").value,addr=$("naddr");srvOwn=v===OWN;addr.value=srvOwn?"":v;
  giveWord();netForm();if(srvOwn)addr.focus();
}
const listNet=(list)=>saved.nets.find((n)=>n.rooms&&n.rooms.list===list);
const listHere=(name)=>name==="hosts"?!!saved.hosts.length:!!listNet(name).rooms.count;
function listSays(name,text,bad){
  if(name==="hosts"){const p=$("srvnote");p.textContent=text;p.className="hint"+(bad?" bad":"");p.hidden=!text;}
  else if(text)finder(listNet(name)).note.textContent=text;
}
async function want(name){
  if(listHere(name)){listSays(name,"");return;}
  wanted=name;listSays(name,name==="hosts"?"Getting the list of networks and servers. You can type meanwhile.":"Getting the room list.");
  try{await api("/api/ids",{action:"want",name:name});}catch(e){wanted="";listSays(name,e.message,true);return;}
  loadIds();
}
async function listCame(d){
  const name=wanted;if(!name||d.busy)return;
  if(d.tone==="bad"){wanted="";listSays(name,d.said+(name==="hosts"?" Type the name and the address, or open this again to try once more.":" Press in the box to try once more."),true);return;}
  const s=await api("/api/settings");saved.hosts=s.hosts;for(const n of saved.nets)n.rooms=(s.nets.find((x)=>x.name===n.name)||n).rooms;
  if(!listHere(name)){want(name);return;}
  wanted="";listSays(name,"");if(name!=="hosts"){findRooms();return;}
  const at=document.activeElement;if(editing&&netPick===OWN&&at!==$("nname"))netPick=netOf($("nname").value,$("naddr").value)||OWN;if(netPick===""||at!==$("nnet"))drawName();if(at!==$("naddr")&&at!==$("nsrv"))drawServer();
}
let netTyped=false;
function openNet(n){
  netTyped=false;editing=n?n.name:"";netOpen=true;srvOwn=false;givenWord="";
  $("nname").value=n?n.name:"";$("naddr").value=n?host(n.address):"";$("nword").value="";giveWord();
  if(!n||n.password!==givenWord){givenWord="";$("nword").value=n?n.password:"";}
  netPick=n?netOf(n.name,n.address)||OWN:"";fillPre(true);$("non").value=!n||n.on?"1":"";
  $("nforget").hidden=!(n&&n.has_password);$("ndrop").hidden=!n;drawName();drawServer();wordNote();placeForm();want("hosts");
}
const closeNet=()=>{netOpen=false;editing="";placeForm();};
const FIND_TEXTAREA={uf:"uf-textarea"},_findIdx={};
function findHits(ta, needle) {
  const hits = [];
  if (!needle) return hits;
  const text = ta.value.toLowerCase();
  const q = needle.toLowerCase();
  let i = text.indexOf(q);
  while (i !== -1) {
    hits.push(i);
    i = text.indexOf(q, i + q.length);
  }
  return hits;
}
function findShow(p, hits, q) {
  const ta   = document.getElementById(FIND_TEXTAREA[p]);
  const cnt  = document.getElementById(`${p}-find-count`);
  const prev = document.getElementById(`${p}-find-prev`);
  const next = document.getElementById(`${p}-find-next`);
  if (!ta || !cnt) return;
  const idx  = _findIdx[p] || 0;
  const n    = hits.length;
  const none = n === 0;
  prev.disabled = none;
  next.disabled = none;
  cnt.textContent = none ? (q ? "No matches" : "") : `${idx + 1} of ${n}`;
  if (none) return;
  const start = hits[idx];
  ta.setSelectionRange(start, start + q.length);
  findScrollTo(ta, start);
}
function findScrollTo(ta, pos) {
  const cs = getComputedStyle(ta);
  const pad = parseFloat(cs.paddingLeft) + parseFloat(cs.paddingRight);
  const m = document.createElement("div");
  for (const k of ["fontFamily", "fontSize", "fontWeight", "lineHeight", "letterSpacing",
                   "tabSize", "whiteSpace", "overflowWrap", "wordBreak",
                   "paddingTop", "paddingRight", "paddingBottom", "paddingLeft"]) {
    m.style[k] = cs[k];
  }
  m.style.position = "absolute";
  m.style.visibility = "hidden";
  m.style.left = "-10000px";
  m.style.top = "0";
  m.style.boxSizing = "content-box";
  m.style.width = (ta.clientWidth - pad) + "px";
  m.textContent = ta.value.slice(0, pos);
  const mark = document.createElement("span");
  mark.textContent = "​";
  m.appendChild(mark);
  document.body.appendChild(m);
  const y = mark.offsetTop;
  m.remove();
  ta.scrollTop = Math.max(0, y - ta.clientHeight / 3);
}
function findStart(p) {
  _findIdx[p] = 0;
  findStep(p, 0);
}
function findStep(p, dir) {
  const ta = document.getElementById(FIND_TEXTAREA[p]);
  const q  = document.getElementById(`${p}-find-inp`)?.value || "";
  if (!ta) return;
  const hits = findHits(ta, q);
  const n = hits.length;
  const idx = _findIdx[p] || 0;
  _findIdx[p] = n ? (((idx + dir) % n) + n) % n : 0;
  findShow(p, hits, q);
}
function findKey(e, p) {
  if (e.key === "Enter") {
    e.preventDefault();
    findStep(p, e.shiftKey ? -1 : 1);
  } else if (e.key === "Escape") {
    e.target.value = "";
    findStart(p);
  }
}
function findReset(p) {
  const inp = document.getElementById(`${p}-find-inp`);
  if (inp) inp.value = "";
  _findIdx[p] = 0;
  findShow(p, [], "");
}
let ufName="",ufText="",ufMark="";
const ufDirty=()=>!!ufName&&$("uf-textarea").value!==ufText;
function ufStatus(text,cls){const s=$("uf-status");s.textContent=text;s.className=cls||"";}
const lines=(n)=>n+(n===1?" line":" lines")+" changed by hand";
function drawFile(f){
  const row=el("div","ast-row"),name=el("span","ast-name",f.name),b=el("button","btn small blue","Edit");b.type="button";b.dataset.file=f.name;b.setAttribute("aria-label","Edit "+f.name);
  name.append(el("small","",f.about),el("small","",f.path+(f.exists?"":" (not written yet)")));if(f.changed)name.append(el("small","warn",lines(f.changed)));
  b.addEventListener("click",()=>{if(f.name.endsWith(".json")&&!settled())return;act(b,()=>openFile(f.name));});row.append(name,b);return row;
}
let idTimer=0,idDaily=null;
function drawIds(d){
  clearTimeout(idTimer);
  facts($("idfacts"),[["User IDs",d.count?d.count.toLocaleString("en-US"):"No list yet",d.count?"ok":"off"],["Servers",d.hosts?String(d.hosts):"No list yet",d.hosts?"ok":"off"]].concat(d.rooms.map(([mode,n])=>[mode+" rooms",n?n.toLocaleString("en-US"):"No list yet",n?"ok":"off"])).concat(d.hosts?[["Networks",d.nets.map(([n,c])=>n+" "+c).join(", "),""]]:[],[["Updated",d.at?day(d.at):"Never",d.at?"":"off"]]));
  $("idget").disabled=d.busy;const any=d.count||d.hosts||d.rooms.some(([,n])=>n);$("idget").textContent=d.busy?"Updating\u2026":any?"Update":"Download";$("iddrop").disabled=d.busy||!any;
  if(idDaily!==d.daily){idDaily=d.daily;pickRow($("iddaily"),[[true,"Update daily"],[false,"Only when I press"]],d.daily,async(on)=>{await idAct({action:"daily",on:on});});}
  $("idbar").hidden=!d.bar;if(d.bar){$("idbar").firstChild.textContent=barText(d.bar,"radioid.net");$("idbar").querySelector("i").style.width=(d.bar.total?Math.min(100,100*d.bar.done/d.bar.total):0)+"%";}
  $("idsaid").textContent=d.busy&&!d.bar?"Reading the lists.":d.said;$("idsaid").className="hint "+d.tone;$("idsaid").hidden=!$("idsaid").textContent;
  if(d.busy&&tab==="edit")idTimer=setTimeout(loadIds,1500);
}
async function loadIds(){clearTimeout(idTimer);if($("app").hidden)return;try{const d=await api("/api/ids");drawIds(d);await listCame(d);}catch(e){if(!$("app").hidden)idTimer=setTimeout(loadIds,5000);}}
async function idAct(body,button){
  try{const d=await api("/api/ids",body);toast(d.message);}catch(e){toast(e.message,true);}
  await loadIds();if(button&&!button.disabled)button.focus({preventScroll:true});
}
async function loadFiles(){if(_edCollapsed.fbody)return;try{put($("files"),(await api("/api/files")).files.map(drawFile));}catch(e){toast(e.message,true);}}
const isLib=(name)=>name.endsWith(".py"),libUrl=(what,name)=>"/api/library/"+what+"?name="+encodeURIComponent(name);
async function openFile(name){
  const d=await api(isLib(name)?libUrl("file",name):"/api/file?name="+encodeURIComponent(name)),t=$("uf-textarea"),fresh=ufName!==name,at=t.scrollTop;
  ufName=name;ufMark=d.mark;$("uf-title").textContent=name;$("uf-path").textContent=d.path;t.value=d.text;ufText=t.value;$("uf-save").disabled=true;$("uf-undo").hidden=!d.changed;
  ufStatus((d.exists?"":"This file is not on the Pi yet. Your changes are kept for when it is written. ")+(d.changed?lines(d.changed)+".":""),"warn");
  findReset("uf");for(const x of ["app","top"])$(x).inert=true;$("uf-overlay").hidden=false;t.scrollTop=fresh?0:at;if(fresh){t.setSelectionRange(0,0);$("uf-box").focus();}
}
function shutFile(){const n=ufName;ufName=ufText=ufMark="";$("uf-textarea").value="";$("uf-overlay").hidden=true;for(const x of ["app","top"])$(x).inert=false;return n;}
async function closeFile(){
  if(ufDirty()&&!await ask("Close without saving?","Your changes in "+ufName+" are lost.","Close","red"))return;
  const n=shutFile();await loadFiles();const b=[...document.querySelectorAll("[data-file],[data-lib]")].find((x)=>x.dataset.file===n||x.dataset.lib==="Edit "+n);if(b)b.focus();
}
function toLine(text){
  const m=/^Line (\d+)/.exec(text),t=$("uf-textarea");if(!m)return;
  const rows=t.value.split("\n"),n=Math.min(Number(m[1]),rows.length)-1,from=rows.slice(0,n).reduce((a,r)=>a+r.length+1,0);
  t.focus();t.setSelectionRange(from,from+rows[n].length);findScrollTo(t,from);
}
async function sendFile(button,body,title,text,yes,cls){
  if(busy||!await ask(title,text,yes,cls))return;
  const name=ufName;let bad="";
  const ok=await act(button,async()=>{try{return isLib(name)?await api(libUrl("upload",name)+"&mark="+ufMark,new Blob([body.text])):await api("/api/file",Object.assign({name:name,mark:ufMark},body));}catch(e){bad=e.message;throw e;}});
  if(ufName!==name)return;
  if(ok){try{await openFile(name);if(name.endsWith(".json")){await reload();showRadio();}}catch(e){toast(e.message,true);}}
  else{ufStatus(bad,"bad");toLine(bad);}
  $("uf-save").disabled=!ufDirty();
}
async function loadSettings(){
  take(await api("/api/settings"));
  fill($("cc"),Array.from({length:16},(_,i)=>[i,String(i)]));
  fill($("cwid"),saved.cwid.map((m)=>[m,m?"Every "+m+" minutes":"Off"]));
  fill($("limit"),saved.limits.map((s)=>[s,s/60+(s===60?" minute":" minutes")]));
  $("fhere").hidden=!saved.node;showRadio();fold("rform",!!(saved.radio.call&&saved.radio.id));showLists();saveNames();closeNet();drawName();drawServer();
}
async function act(button,work){
  if(busy)return false;let ok=false;busy=true;button.disabled=true;
  try{const d=await work();ok=true;if(d&&d.message)toast(d.message);}catch(e){toast(e.message,true);}
  busy=false;button.disabled=false;tick();return ok;
}
function nowText(s){
  if(s.now)return s.now.way==="in"?["Receiving "+s.now.from+", "+placeText(s.now.place),"warn"]:["Sending, "+s.power+": "+s.now.from+", "+placeText(s.now.place),"warn"];
  if(s.host.tone!=="ok")return["-","off"];
  return["Idle",""];
}
const clip=(s)=>{s=Math.max(0,Math.round(s));return Math.floor(s/60)+":"+pad(s%60);};
const tone=(n)=>n.state==="wait"?"warn":n.state;
function airTime(){const s=status;$("airtime").textContent=s&&s.now?clip(Date.now()/1000+skew-s.now.at):"";}
function drawAir(s){
  const c=s.now,l=s.last,p=c?c.place:null;
  $("air").className=c?c.way:"";
  $("airhead").textContent=c?c.way==="in"?"Talking now, from the handheld":"Talking now, from the network":"On the air now";
  $("airwho").textContent=c?c.from||"Unknown":"Nobody";
  $("airname").textContent=c&&c.id?[c.name,c.where].filter(Boolean).join(", "):"";
  $("airtg").textContent=p?p.name||tgText(p.tg,p.net):l?"Last: "+(l.from||"unknown")+", "+clock(l.at):"";
  $("airnet").textContent=p?(p.name?tgText(p.tg,p.net)+" on ":"on ")+p.net:l?placeText(l.place):"No call yet";
  airTime();
}
function stop(name,dot,line,sub){const d=el("div","stop"),b=el("b"),o=el("span","dot "+dot);o.setAttribute("aria-hidden","true");b.append(o,name);d.append(b,el("div","",line),el("small","",sub));return d;}
function drawPath(s){
  const t=s.tune,picked=t.tg&&!t.off,astray=picked&&t.pending&&t.dial,name=s.open||t.net||s.main,net=s.nets.find((n)=>n.name===name),used=s.nets.filter((n)=>n.used&&!n.shares),still=used.filter((n)=>n.quiet&&n.state==="ok"),up=used.filter((n)=>n.state==="ok").length,c=s.now;
  const hops=[
    stop("Your handheld",astray?"warn":c?"ok":s.lost?"warn":"",t.dial?t.keyed.on:"TG 9, slot 2",c&&c.way==="in"?"Talking":astray?"Change it to TG 9":c?t.dial&&(t.dial.tg!==c.place.tg||t.dial.net!==c.place.net)?"Last keyed there":"Hears this call":s.lost?"Signal lost":t.dial?"Last keyed there":t.pending?t.keyed&&t.keyed.on!=="TG 9"?"Change it to TG 9":t.off?"Press Start to tell "+t.net+" to disconnect":"Press Start, or key up once":"Leave it on this talkgroup"),
    stop("DM-1701",!s.host.on?"":s.host.tone!=="ok"?s.host.tone:c&&c.way==="out"?"bad":"ok",s.host.tone!=="ok"?s.host.on||!s.install.complete?s.host.text:"Transmit is off":c?c.way==="out"?"Sending, "+s.power:"Receiving":"Ready",saved.radio.freq+" MHz, color code "+saved.radio.cc),
    stop("This gateway",picked?"ok":"",picked?"TG 9 is "+(roomsOf(t.net)?"room "+roomText(t.tg,t.net):t.tg.endsWith("#")?"private call "+t.tg.slice(0,-1):"TG "+t.tg):"TG 9 is not set",picked?t.name||(byName(t.net)?(modeOf(t.net)==="M17"?"An ":"A ")+modeOf(t.net)+" room":"Typed on this page"):"Pick a favorite"),
    stop(name||"No network",net?net.state==="ok"?"ok":tone(net):"",net?net.state==="bad"?"Not signed in":net.text:"Set one up on the Edit tab",net&&net.state==="bad"?net.text:used.length>1||t.silent?up+" of "+used.length+" networks signed in"+(t.silent?", silent until you pick a talkgroup":still.length?", "+(still.length>1?"the others are":still[0].name+" is")+" quiet":""):"")];
  const names=[saved.radio.freq,"USB","Internet"];
  put($("path"),hops.flatMap((h,i)=>i?[el("div","hop",names[i-1]),h]:[h]));
  const p=$("pend");let text="",soft=true;
  if(phone&&t.pending&&t.off){text=(t.silent?"This Pi is silent now. ":"")+"Press Start, or key up once on TG 9, to tell "+t.net+" to disconnect"+(t.silent?" too.":". Until then it may keep sending the last talkgroup.");soft=false;}
  else if(phone&&astray){text="Your handheld keyed up on "+t.keyed.on+", not on TG 9. "+(t.dial.net===t.net&&t.dial.tg===t.tg?placeText(t)+" now comes out on TG 9, so the handheld may stay silent.":placeText(t)+" has not started.")+" Change the handheld to TG 9, then press Start or key up once.";soft=false;}
  else if(phone&&t.pending){text=placeText(t)+" is picked. "+(t.keyed&&t.keyed.on!=="TG 9"?"Your handheld was last on "+t.keyed.on+". Change it to TG 9, then press Start or key up once.":"Press Start, or key up once on TG 9, to start it.");soft=false;}
  else if(t.silent)text="Disconnected. This Pi plays nothing from the networks until you pick a talkgroup, or key up on one.";
  else if(t.dial)text="The handheld last keyed "+placeText(t.dial)+"."+(picked?" Go back to TG 9 for "+placeText(t)+".":"");
  p.className=soft?"say soft":"say";tell(p,say(text),"pend");
}
let favShown=["",""];
const listTells=CSS.supports("selector(:open)");
let listOpen=false,listTimer=0;
function drawOff(){
  const s=status;$("toff").disabled=listOpen||keying||$("tgo").disabled;
  $("tstart").disabled=listOpen||keying||!s||!s.install.complete||!s.host.on||!s.tune.tg;$("txoff").disabled=listOpen||!s||!s.install.complete;
}
function netList(open){
  clearTimeout(listTimer);const now=listTells?$("tnet").matches(":open"):open;
  if(now||!listOpen){listOpen=now;drawOff();if(now&&listTells)listTimer=setTimeout(netList,150);return;}
  listTimer=setTimeout(()=>{listOpen=listTells&&$("tnet").matches(":open");drawOff();if(listOpen)netList(true);},300);
}
function watchList(){
  const sel=$("tnet"),soon=(open)=>setTimeout(()=>netList(open),30);
  sel.addEventListener("pointerdown",()=>soon(!listOpen));
  sel.addEventListener("keydown",(e)=>{if(e.key===" "||e.key==="F4"||e.altKey&&e.key==="ArrowDown")soon(!listOpen);else if(["Escape","Enter","Tab"].includes(e.key))soon(false);});
  if(listTells)sel.addEventListener("click",()=>soon(true));
  for(const what of["change","blur"])sel.addEventListener(what,()=>soon(false));
  document.addEventListener("pointermove",(e)=>{if(listOpen&&!listTells&&e.target!==sel)netList(false);});
}
function drawFavs(s){
  const sel=$("tnet");
  const used=s.open||s.tune.net,mark=[used,s.tune.net,s.tune.tg].join("|");
  if(sel.length&&!keying&&mark!==favNet){const has=[...sel.options].some((o)=>o.value===used);if((!favNet||tab!=="gateway")&&has)sel.value=used;if(has||!used)favNet=mark;}
  const t=s.tune.dial||s.tune,name=sel.value,net=s.nets.find((n)=>n.name===name),ready=s.install.complete&&s.nets.some((n)=>n.used),on=ready&&!!net&&net.used,c=s.now&&s.now.place,live=!!c&&c.net===t.net&&c.tg===t.tg,key=JSON.stringify([t.net,t.tg,on,name,live]);
  $("tgo").disabled=!ready;drawOff();const rooms=!!roomsOf(name),words=byName(name),ask_=words?LIKE[modeOf(name)]:rooms?"Room number":"TG number";if($("tnum").placeholder!==ask_){const i=$("tnum");i.placeholder=ask_;i.inputMode=words?"text":"numeric";i.value=typedNum(i.value,name);i.setAttribute("aria-label",words?"Reflector name":rooms?ask_:"Talkgroup number");$("tform").classList.toggle("mods",words);$("tmod").hidden=!words;$("tmod").value="";tmodLook();}
  if(key===favKey)return;favKey=key;
  const favs=savedOn(name),box=$("favs"),pick=t.net+" "+t.tg,top=favShown[0]===name?box.scrollTop:0,seek=favShown[0]!==name||favShown[1]!==pick;
  sel.dataset.mode=box.dataset.mode=modeOf(name);
  const free=name?Math.max(10,Math.ceil(favs.length/10)*10)-favs.length:0;
  put(box,(favs.length?favs.map((f,i)=>{
    const now=name===t.net&&f.num===named(t.tg,name),b=el("button","fav"+(now&&live?" live":""));
    b.type="button";b.title=favTitle(f,name);b.setAttribute("aria-pressed",String(now));b.disabled=!on;
    b.append(el("span","",String(i+1)),el("span","dot"+(now?" ok":"")),el("b","",f.label));
    b.addEventListener("click",()=>{favAt=i;go(b,name,f.num);});return b;}):[el("p","hint",rooms?"No rooms saved yet. Find them on the Edit tab.":name?"No favorites on "+name+" yet. "+(phone?"Add":"Type a talkgroup and press Save, or add")+" them on the Edit tab.":"No network is ready yet. Set one up on the Edit tab.")]).concat(Array.from({length:free},()=>{const d=el("div","fav blank");d.setAttribute("aria-hidden","true");return d;})));
  if(!favs.length){box.firstChild.style.padding="12px 16px";box.firstChild.style.borderBottom="1px solid var(--border)";}
  box.scrollTop=top;favShown=[name,pick];
  const hit=seek&&box.querySelector("[aria-pressed=true]");
  if(hit){const a=box.getBoundingClientRect(),b=hit.getBoundingClientRect(),z=a.height/box.offsetHeight||1;if(b.top<a.top)box.scrollTop-=(a.top-b.top)/z;else if(b.bottom>a.bottom)box.scrollTop+=(b.bottom-a.bottom)/z;}
  if(favAt>=0&&document.activeElement===document.body&&$("favs").children[favAt])$("favs").children[favAt].focus({preventScroll:true});
  favAt=-1;
}
function drawCalls(s){
  const rows=(s.now?[Object.assign({live:true},s.now)]:[]).concat(s.calls);
  put($("calls"),rows.length?rows.map((c)=>{const r=el("tr",c.live?"on":c.way==="in"?"in":""),h=el("th","",c.from||"?"),who=[c.name,c.where].filter(Boolean).join(", ");h.scope="row";if(who)h.append(el("small","",who));
    r.append(el("td","",clock24(c.at)),h,el("td","",c.place.tg?shortText(c.place.tg,c.place.net):"?"),el("td","",c.way==="in"?"Handheld":c.place.net||"Network"),el("td","",c.live?"Now":clip(c.secs)));return r;}):[(()=>{const r=el("tr"),d=el("td","off","No call yet.");d.colSpan=5;r.append(d);return r;})()]);
}
function drawNets(s){
  for(const n of saved.nets){
    const x=s.nets.find((y)=>y.name===n.name)||{state:"off",text:"Off"},h=$(sectionOf(n.name)).previousElementSibling,line=h.querySelector("small"),long=/\./.test(x.text);
    const rest=(long?" ":", ")+(n.prefix?(long?"P":"p")+"refix "+n.prefix:(long?"N":"n")+"o prefix")+", "+count(typedOn(n.name).length,"favorite")+(x.shares?", shares "+x.shares+"'s sign-in":"")+(n.node?", from Node Controller":""),key=x.state+x.text+rest;
    if(line.dataset.key===key)continue;line.dataset.key=key;h.querySelector(".dot").className="dot "+tone(x);put(line,[el("span",tone(x),say(x.text)),el("span","",rest)]);
  }
}
async function cycle(button,body,text){
  if(keying){toast("Still busy with the last one. Wait a few seconds.",true);return false;}
  if(busy||!status)return false;
  keying=true;drawStart(status);toast(text);
  const ok=await act(button,()=>api("/api/tune",Object.assign({key:true},body)));
  keying=false;if(status)drawStart(status);drawOff();return ok;
}
function showNet(net){const sel=$("tnet");if(sel.value!==net&&[...sel.options].some((o)=>o.value===net)){sel.value=net;if(status)drawFavs(status);}}
const go=(button,net,tg)=>{if(!keying&&!busy)showNet(net);return cycle(button,{net:net,tg:tg},"Tuning "+tgText(tg,net)+" on "+net+": disconnect, switch, key up. This takes a few seconds.");};
let keying=false;
function drawStart(s){const b=$("tstart");b.textContent=keying?"Starting\u2026":"Start";drawOff();}
async function startPick(){
  if(keying||!status)return;keying=true;drawStart(status);
  try{toast((await api("/api/start",{})).message);}catch(e){toast(e.message,true);}
  keying=false;drawStart(status);tick();
}
function drawGate(s){
  drawStart(s);drawAir(s);drawPath(s);drawFavs(s);drawCalls(s);drawNets(s);
  $("txoff").textContent=s.host.on?"Transmit off":"Transmit on";$("txoff").className="btn "+(s.host.on?"amber":"green");
}
function trouble(s){
  if(tab==="heard")return heardNets.filter((n)=>n.tone==="bad").map((n)=>n.name+": "+n.text).join("\n");
  return(s.host.on&&s.host.tone==="bad"?["DM-1701: "+s.host.text+(s.host.note?". "+s.host.note:"")]:[]).concat(s.nets.filter((n)=>n.used&&!n.shares&&n.state==="bad").map((n)=>n.name+": "+n.text)).concat(s.lost?["The DM-1701 lost your handheld's signal at "+clock(s.lost.at+s.lost.secs)+", after "+s.lost.secs.toFixed(1)+" seconds. If it is near the DM-1701, use its lowest power or move it farther away."]:[]).map(say).join("\n");
}
const STEP={"":["Not run","not_started"],run:["Running\u2026","attempted_unconfirmed"],ok:["OK","done"],fail:["Failed","danger"],stop:["Stopped","attempted_unconfirmed"],wait:["Waiting","attempted_unconfirmed"]};
function drawStatus(s){
  status=s;skew=s.time-Date.now()/1000;
  $("who").textContent=s.call?s.call+(s.id?" · "+s.id.slice(0,7)+"-"+s.id.slice(7):""):"";
  $("up").textContent="Up "+span(s.up);
  const next=s.onpath&&!phone&&tab==="gateway"?"":say(s.next)||(phone?trouble(s):"");gone.fail="";tell($("next"),next,"next");
  const rows=[["State",s.host.text,s.host.tone]];
  if(s.host.note)rows.push(["Last message",s.host.note,"bad"]);
  rows.push(["Connection",s.radio?"USB serial, "+s.radio.dev:"Not plugged in",s.radio?"":"bad"]);
  rows.push(["Firmware",s.firmware||"Not known yet",s.firmware?"":"off"]);
  for(const [k,v,c,at] of s.report)rows.push([k,v+(at?", "+stamp(at):""),c]);
  put($("dmhint"),[s.report.some((r)=>r[0]==="Battery")?"The battery is as it was when the hotspot started. To see it now, look on the radio.":"The hotspot connection doesn't report battery or temperature. Check those on the radio."]);
  const n=nowText(s);rows.push(["Now",n[0],n[1]]);
  if(s.last)rows.push(["Last call",[(s.last.way==="in"?"From ":"Sent ")+(s.last.from||"unknown"),placeText(s.last.place)].filter(Boolean).join(", ")+", "+talk(s.last.secs)+", "+clock(s.last.at)+(s.last.cut?", signal lost":""),s.last.cut?"warn":""]);
  if(s.lost)rows.push(["Signal lost","If the handheld is near the DM-1701, its signal may be too strong: set it to its lowest power, move it farther away, or update RadioFoundry (a fix came on December 26, 2026). If it is far away, its signal may be too weak.","warn"]);
  for(const x of s.nets)if(x.state!=="off"||x.used)rows.push([x.name,x.text+(x.state==="ok"&&x.since?" since "+clock(x.since):"")+(x.state==="ok"&&x.quiet?s.tune.silent?", silent until you pick a talkgroup":", quiet while "+s.open+" is in use":""),tone(x)]);
  rows.push(["Sent today",talk(s.today.sent),""],["Longest call sent",talk(s.today.longest),""]);
  rows.push(["Handheld error rate",s.today.ber===null?"No call yet today":s.today.ber+"%",s.today.ber===null?"off":s.today.ber<3?"ok":"warn"]);
  facts($("facts"),rows);
  put($("dmline"),[el("span",s.radio?s.host.tone:"bad",s.radio?"Connected by USB, "+s.host.text.charAt(0).toLowerCase()+s.host.text.slice(1):"Not plugged in")]);
  drawInstall(s.install);drawGate(s);
  if(first){first=false;if(s.install.complete&&!s.install.update)$("crcard").before($("incard"));else $("p-edit").firstElementChild.after($("incard"));if(!s.install.complete&&tab==="gateway")show("edit");}
  if(saved&&saved.installed!==s.install.complete){saved.installed=s.install.complete;saveNames();}
}
const cards={},outs={};let slowNow=null;
const SLOW={auto:"Auto tests the line first. Under 30 KB a second, or once a download breaks off, it works as On.",on:"Downloads only the files the build needs, in small groups, and waits out a line that drops. What has arrived is kept: after a stop, press the button again to carry on.",off:"Downloads each program whole, in one go. One that breaks off starts from the beginning, three times at most."};
function drawSlow(j){
  const s=SLOW[j.slow]+(j.slow==="auto"&&j.line?" "+(j.running?"This time: ":"Last time: ")+j.line.replace("Auto: ",""):"");
  if($("slownote").textContent!==s)$("slownote").textContent=s;
  if(slowNow!==j.slow){const had=$("in-slow").contains(document.activeElement);slowNow=j.slow;pickRow($("in-slow"),[["auto","Auto"],["on","On"],["off","Off"]],j.slow,(v)=>act($("in-slow"),()=>api("/api/install",{action:"slow",slow:v})));if(had)$("in-slow").querySelector("[aria-pressed=true]").focus({preventScroll:true});}
}
function box(p,text){const none=!text,end=p.scrollHeight-p.scrollTop-p.clientHeight<30;if(none)text="(not run yet)";p.classList.toggle("placeholder",none);if(p.textContent===text)return;p.textContent=text;if(end)p.scrollTop=p.scrollHeight;}
function out(key){return outs[key]||(outs[key]={stamp:"",text:""});}
async function loadOut(key,stamp,done){
  const o=out(key);if(o.stamp===stamp)return;o.stamp=stamp;
  if(!stamp){o.text="";return;}
  try{o.text=(await api("/api/install/log?step="+key)).text;done();}catch(e){o.stamp="";}
}
const commands=(text)=>text.split("\n").filter((l)=>l.startsWith("$ ")).map((l)=>l.slice(2)).join("\n");
function stepCard(x,i){
  const c=el("div","step-card"),h=el("div","step-head"),t=el("span","step-title"),a=el("div","step-actions"),n={pill:el("span","step-pill"),note:el("div","step-body"),pre:el("pre","asl3-console"),copy:el("button","btn small","Copy"),cmd:el("button","btn small","Copy command")};
  t.id="step-"+x.key;t.append(el("span","step-num",String(i+1)),x.name);h.append(t,n.pill);n.pre.tabIndex=0;n.pre.setAttribute("aria-label","Output: "+x.name);
  if(x.key==="radio"){const b=el("button","btn small blue","Check again");b.type="button";b.id="in-check";b.addEventListener("click",()=>act(b,async()=>{drawStatus(await api("/api/status"));return{message:status.radio?"Checked. The radio is there.":"Checked. No radio found."};}));a.append(b);}
  for(const b of [n.copy,n.cmd]){b.type="button";b.setAttribute("aria-describedby",t.id);a.append(b);}
  n.copy.title="Copies this step's commands and output";n.cmd.title="Copies only the commands, ready to paste into a terminal on this Pi";
  n.copy.addEventListener("click",()=>copyTextToClipboard("DMR_1701_Gateway __VERSION__, step "+(i+1)+": "+x.name+", "+n.pill.textContent+"\n"+out(x.key).text.trim(),n.copy));
  n.cmd.addEventListener("click",()=>copyTextToClipboard(pasteCmd(commands(out(x.key).text)),n.cmd));
  c.append(h,n.note,a,n.pre);$("steps").append(c);cards[x.key]=n;return n;
}
const inLive=(j)=>j.running||!j.complete||j.steps.some((x)=>x.state==="fail"||x.state==="stop");
function drawInstall(j){
  if(j.steps.some((x)=>!cards[x.key])||j.steps.length!==Object.keys(cards).length){for(const k in cards)delete cards[k];put($("steps"),[]);}
  j.steps.forEach((x,i)=>{
    const n=cards[x.key]||stepCard(x,i),st=STEP[x.state]||STEP[""],live=j.running&&x.state==="run"&&j.progress;
    n.pill.textContent=st[0];n.pill.className="step-pill "+st[1];n.note.textContent=x.note;
    const draw=()=>{const text=out(x.key).text;box(n.pre,text.trimEnd()+(live?(text?"\n":"")+j.progress:""));n.copy.disabled=!text;n.cmd.disabled=!commands(text);};
    if(tab==="edit")loadOut(x.key,x.log,draw);
    draw();
  });
  const r=$("resetout"),show_=()=>{$("resetbox").hidden=!out("reset").text;box(r,out("reset").text.trimEnd());};
  if(tab==="edit")loadOut("reset",j.output,show_);
  show_();
  const at=j.steps.findIndex((x)=>x.state==="run"),m=$("inmsg"),t=j.running?(j.action==="reset"?"Resetting.":"Running for "+span(Date.now()/1000+skew-j.started)+"."+(at<0?"":" Step "+(at+1)+" of "+j.steps.length+".")):j.message;
  m.textContent=t;m.hidden=!t;m.className="hint "+(j.running?"warn":j.ok?"ok":"bad");
  $("in-go").hidden=j.running||j.complete&&!j.update;$("in-go").textContent=j.complete?"Update":"Install";$("in-stop").hidden=!j.running||j.action==="reset";$("in-again").hidden=j.running||!j.complete;$("in-reset").disabled=j.running;
  drawSlow(j);
  const key=[j.complete,j.running,j.ended,!!j.update].join(),live=inLive(j);
  if(key!==inKey){if(!inKey||live||j.update)fold("inbody",!live&&!j.update);inKey=key;$("insteps").open=live;}
}
let heardHeld=false,heardLast=null,heardSeen=new Set(),heardNew=new Set();
const heardId=(r)=>[r.net,r.from,r.tg,r.at].join("|");
function syncHold(){
  const b=$("hhold"),n=heardNew.size,q=heardHeld?"Resume"+(n?" ("+n+" new)":""):"Pause: stop new entries moving the list";
  b.textContent=heardHeld?"Resume":"Pause";b.setAttribute("aria-pressed",String(heardHeld));b.setAttribute("aria-label",q);b.title=q;
  $("hnew").textContent=n?n+" new":"paused";$("hnew").hidden=!heardHeld;
}
function holdHeard(on){heardHeld=on;heardNew=new Set();syncHold();if(!on&&heardLast)drawHeard(heardLast);}
function drawHeard(d){
  heardNets=d.nets;heardLast=d;
  const bad=d.nets.length?d.nets.filter((n)=>n.tone==="bad"||n.tone==="off"&&!d.rows.length).map((n)=>n.name+": "+n.text).join("\n"):"No network is on. Turn one on, on the Edit tab.",line=$("hbad");
  if(line.textContent!==bad)line.textContent=bad;line.hidden=!bad;line.className="hint "+(d.nets.some((n)=>n.tone==="bad")?"bad":"");
  if(heardHeld){for(const r of d.rows)if(!heardSeen.has(heardId(r)))heardNew.add(heardId(r));syncHold();return;}
  const key=JSON.stringify(d.rows);if(key===heardKey)return;heardKey=key;heardSeen=new Set(d.rows.map(heardId));
  const at=document.activeElement&&document.activeElement.dataset.row;
  put($("heard"),d.rows.length?d.rows.map((r)=>{
    const t=el("tr",r.live?"on":""),h=el("th","",r.from),g=el("td");h.scope="row";if(r.who)h.append(el("small","",r.who));
    const name=r.name||tgText(r.tg),sub=(r.name?tgText(r.tg)+", ":"")+r.net;
    if(r.can){const b=el("button","tgb",name);b.type="button";b.append(el("small","",sub));b.dataset.row=[r.net,r.from,r.tg].join("|");b.addEventListener("click",()=>heardGo(b,r));g.append(b);}else g.append(name,el("small","",sub));
    t.append(el("td","",clock24(r.at)),h,g,el("td","",r.live?"Now":r.secs===null?"":clip(r.secs)));return t;}):[(()=>{const r=el("tr"),c=el("td","off",heardAll?"Nothing heard yet.":"Nothing heard on your talkgroups yet.");c.colSpan=4;r.append(c);return r;})()]);
  if(at){const b=[...document.querySelectorAll("#heard .tgb")].find((x)=>x.dataset.row===at);if(b)b.focus({preventScroll:true});}
}
async function heardGo(b,r){if(await ask("Connect to "+tgText(r.tg)+"?",(r.name?r.name+" on ":"")+r.net+" goes on TG 9 of your handheld.","Connect","blue"))go(b,r.net,r.tg);}
function drawHeardPick(){pickRow($("hpick"),[[false,"My talkgroups"],[true,"Everything"]],heardAll,(v)=>{if(v!==heardAll){heardLast=null;holdHeard(false);}heardAll=v;drawHeardPick();tick();});}
async function loadHeard(){const all=heardAll,d=await api("/api/heard"+(all?"?all=1":""));if(all===heardAll&&listing())drawHeard(d);}
let list="heard";
const listing=()=>tab===(phone?"heard":"gateway")&&list==="heard";
function showList(name){
  list=name;for(const [n,card] of [["heard","hcard"],["calls","callcard"]]){const on=n===name,b=$("lt-"+n);$(card).hidden=!on;b.setAttribute("aria-selected",String(on));b.tabIndex=on?0:-1;}
  tips();if(name==="heard")tick();
  const at=$(name==="heard"?"hcard":"callcard").getBoundingClientRect().top-$("listbar").getBoundingClientRect().bottom;if(at<-1)scrollBy(0,at);
}
let tipOn=false;
function tips(){$("hhint").hidden=$("chint").hidden=!tipOn;$("ltip").setAttribute("aria-expanded",String(tipOn));}
const gb=(n)=>(n/1e9).toFixed(1)+" GB";
function meter(name,value,sub,pct,cls){const m=el("div","meter"),b=el("div","bar"),i=el("i");i.style.width=Math.max(0,Math.min(100,pct||0))+"%";if(cls)i.style.background="var(--"+cls+")";b.append(i);m.append(el("div","",name),el("b","",value),b,el("small","",sub));return m;}
const sum=(id,text,tone)=>{const n=$(id);if(n.textContent!==text)n.textContent=text;n.className="sum "+(tone||"");};
const worst=(rows)=>["bad","warn"].find((t)=>rows.some((x)=>x.tone===t))||"";
const heat=(p,a,b)=>p>=b?"red":p>=a?"amber":"";
function drawSystem(s){
  $("supply").textContent=s.supply;$("supply").hidden=!s.supply;
  const mp=s.mem.total?100*s.mem.used/s.mem.total:0,dp=100*s.disk.used/s.disk.total;
  put($("meters"),[meter("Processor",s.cpu===null?"-":s.cpu+"%","Load "+(s.load||"-"),s.cpu,heat(s.cpu,75,92)),
    meter("Temperature",s.temp===null?"-":s.temp+" °C",s.temp===null?"No sensor":"Slows down at 80 °C",s.temp===null?0:s.temp/0.8,heat(s.temp,70,80)),
    meter("Memory",s.mem.used+" MB","of "+s.mem.total+" MB, swap "+s.mem.swap+" MB",mp,heat(mp,80,92)),
    meter("SD card",gb(s.disk.used),"of "+gb(s.disk.total)+" used",dp,heat(dp,80,92))]);
  const now=JSON.stringify(s.services.map((x)=>[x.name,x.found,x.active,x.actions,x.text,x.tone]));if(now!==drawn){drawn=now;put($("svcs"),s.services.map(drawService));}
  const more=JSON.stringify(s.others);if(more!==drawnMore){drawnMore=more;$("others").hidden=!s.others.length;const at=$("osvcs").contains(document.activeElement)&&document.activeElement.getAttribute("aria-label");put($("osvcs"),s.others.map(drawOther));if(at&&switchOf(at))switchOf(at).focus();}
  const n=s.net;facts($("netfacts"),[[n.link.label,n.link.text,n.link.tone],["Address",n.ips.join(", ")||"None",""]].concat(n.reach.map((r)=>{const x=status&&status.nets.find((y)=>y.name===r.name);return[r.name,(x?x.text.replace(/\.$/,"")+". ":"")+r.text,x&&x.state!=="ok"?tone(x):r.tone];}),n.modes.map((r)=>{const x=status&&status.nets.find((y)=>y.name===r.name);return[r.mode,x?x.text:"Checking",x?tone(x):""];})));
  const sd=s.sd;facts($("sdfacts"),[["Health",sd.health.text,sd.health.tone],["Written since the start",sd.written===null?"Not known":sd.written<1e9?Math.round(sd.written/1e6)+" MB":gb(sd.written),""],["Logs kept in memory",sd.logs,""]]);
  $("sdnote").textContent=sd.test.text;$("sdnote").hidden=!sd.test.text;$("sdnote").className="hint "+sd.test.tone;$("sdtest").disabled=sd.test.running||!sd.can_test;
  const vt=s.voice;facts($("vtfacts"),vt.rows.map((r)=>[r.name,r.text,r.tone]).concat(vt.running?[["Next","Testing",""]]:vt.at?[["Tested",clock(vt.at),""]]:[]).concat(s.echo.text?[["Echo call",s.echo.text,s.echo.tone]]:[]));$("vtest").disabled=vt.running;$("vtcopy").hidden=vt.running||!vt.at;$("ekeep").disabled=s.echo.running;$("logecho").hidden=!s.echo.kept||s.echo.running;
  const here=s.services.filter((x)=>x.found),run=here.filter((x)=>x.active==="active").length,spare=s.others.filter((x)=>x.found),on=spare.filter((x)=>x.on).length,down=status?status.nets.filter((x)=>x.used&&x.state==="bad").length:0,failed=vt.rows.filter((r)=>r.tone==="bad").length;
  sum("svsum",run===here.length?"All "+run+" running":run+" of "+here.length+" running",worst(here));
  sum("ossum",on+" on, "+(spare.length-on)+" off",worst(spare));
  sum("ntsum",down?count(down,"network")+" not signed in":[n.link.label,n.ips[0]].filter(Boolean).join(", "),down?"bad":worst([n.link]));
  sum("sdsum",sd.test.running?"Testing":sd.health.text,worst([sd.health]));
  sum("vtsum",vt.running?"Testing":!vt.at?"Not run yet":(failed?failed+" of "+vt.rows.length+" failed":"Tested")+", "+clock(vt.at),worst(vt.rows));
  drawUpdate(s.update);
}
function drawService(x){
  const row=el("div","svc"),name=el("div"),acts=el("div","acts");
  name.append(el("b","",x.name),el("small","",x.about));
  const list=x.found?x.actions.filter((a)=>x.active==="inactive"||x.active==="failed"?a==="start"||x.name==="dmrgate":a!=="start"):[];
  for(const a of list){const b=el("button","btn small"+(a==="stop"?" red":""),a);b.type="button";b.setAttribute("aria-label",a+" "+x.name);b.addEventListener("click",()=>service(b,x,a));acts.append(b);}
  row.append(name,el("div",x.tone,x.text),acts);return row;
}
const sizes={},SIZES_KEY="dmrgate-text-size";
const SIZED={favs:["favcard","favlist"],heard:["hcard"],calls:["callcard"]};
const inGate=(name)=>name==="favs"||!phone&&!!SIZED[name];
function sizeOn(name,v){
  const zoom=(id,z)=>{$(id).style.zoom=z===1?"":String(z);};
  sizes[name]=v;for(const id of SIZED[name]||["p-"+name]){zoom(id,v/(inGate(name)?sizes.gateway:100));$(id).style.setProperty(SIZED[name]?"--zs":"--z",v/100);}
  if(name==="edit")zoom("tscard",100/v);
  if(name==="gateway")for(const n in SIZED)if(sizes[n]&&inGate(n))sizeOn(n,sizes[n]);
}
function slider(id,title,min,max,step,value,text){
  const l=el("label","",title),w=el("span","sl"),i=el("input"),o=el("output","",text);
  Object.assign(i,{type:"range",min,max,step,value});l.htmlFor=i.id=id;o.htmlFor=id;w.append(i,o);return[l,w,i,o];
}
function sizeRow([name,title]){
  const [l,w,i,o]=slider("ts-"+name,title,25,SIZED[name]?150:100,5,sizes[name],sizes[name]+" %");
  i.addEventListener("input",()=>{
    const card=$("tscard"),was=card.getBoundingClientRect().top;sizeOn(name,Number(i.value));o.textContent=i.value+" %";
    const by=card.getBoundingClientRect().top-was;if(phone)$("p-edit").scrollTop+=by*100/sizes.edit;else scrollBy(0,by);
    try{localStorage.setItem(SIZES_KEY,JSON.stringify(sizes));}catch(e){}
  });
  return[l,w];
}
function drawSizes(){
  let kept={};try{kept=JSON.parse(localStorage.getItem(SIZES_KEY))||{};}catch(e){}
  const tabs=[["gateway","Gateway",100],["favs","Favorites","gateway"],["heard","Last heard",100],["calls","Through this gateway","heard"],["system","System",100],["edit","Edit",100]].filter(([name])=>!phone||name!=="system"&&name!=="calls");
  for(const [name,,or] of tabs){const v=Number(kept[name]);sizeOn(name,v>=25&&v<=(SIZED[name]?150:100)?v:sizes[or]||100);}
  put($("tsrows"),tabs.flatMap(sizeRow));
}
const switchOf=(name)=>[...$("osvcs").querySelectorAll("button")].find((n)=>n.getAttribute("aria-label")===name);
function drawOther(x){
  const row=el("div","svc"),name=el("div"),b=el("button","switch");
  name.append(el("b","",x.name),el("small","",x.about));
  b.type="button";b.setAttribute("role","switch");b.setAttribute("aria-label",x.name);b.setAttribute("aria-checked",String(x.on));b.disabled=!x.found;b.append(el("i"));
  b.addEventListener("click",()=>other(b,x));
  row.append(name,el("div",x.tone,x.text),b);return row;
}
async function other(b,x){
  if(x.on&&!await ask("Turn off "+x.name+"?",x.stops+" It stays off, also after a restart, until you turn it back on here.","Turn off","red"))return;
  const had=b===document.activeElement;await act(b,()=>api("/api/others",{key:x.key,on:!x.on}));if(had&&switchOf(x.name))switchOf(x.name).focus();
}
async function service(b,x,a){
  if(a==="stop"&&!await ask("Stop "+x.name+"?","The hotspot goes off the air until you start it again.","Stop","red"))return;
  act(b,()=>api("/api/service",{unit:x.unit,action:a}));
}
let upKey="",upBusy=false,upOpen=false,upChan="";
const size=(n)=>n<1024?n+" bytes":n<1048576?Math.round(n/1024)+" KB":(n/1048576).toFixed(1)+" MB";
const day=(t)=>new Date(t*1000).toLocaleDateString([],{month:"short",day:"numeric",year:"numeric"});
function barText(b,from="GitHub"){
  if(!b.done)return "Waiting for "+from+", "+span(b.elapsed);
  return size(b.done)+(b.total?" of "+size(b.total):"")+(b.idle>=20?". Nothing arrived for "+span(b.idle)+". The line may be down.":(b.speed?", "+size(Math.round(b.speed))+" a second":"")+(b.steady&&b.speed&&b.total>b.done?", about "+span((b.total-b.done)/b.speed)+" left":""));
}
const upAct=(b,action,more)=>act(b,()=>api("/api/update",Object.assign({action:action},more)));
function drawLib(f){
  const row=el("div","lib"),name=el("b","","Version "+f.version),acts=el("div","step-actions");
  const button=(text,cls,work,off)=>{const b=el("button","btn small"+cls,text);b.type="button";b.disabled=!!off;b.dataset.lib=text+" "+f.name;b.setAttribute("aria-label",text+" "+f.name);b.addEventListener("click",()=>work(b));acts.append(b);return b;};
  if(f.installed)name.append(el("span","step-pill done","Installed"));if(f.locked)name.append(el("span","step-pill","Locked"));
  row.append(name,el("small","",f.name),el("small","",f.size+", "+day(f.at)+(f.back&&f.back.at?". Last used "+stamp(f.back.at):"")));
  if(f.back)button(f.back.newer?"Go forward":"Roll back"," green",async(b)=>{const way=await ask((f.back.newer?"Go forward":"Roll back")+" to version "+f.version+"?","This page restarts, and the hotspot goes off the air for a few seconds while the programs of that version are put back. If it does not run, the version you have now comes back by itself. "+(f.back.conf?"Keep the settings you have now, or go back to the settings from "+stamp(f.back.at)+", when you last used that version.":"Your settings stay as they are."),"Keep my settings","green",f.back.conf?"Settings from then":"");if(way)upAct(b,"rollback",{name:f.name,settings:way==="alt"?"then":"keep"});});
  else button(f.installed?"Reinstall":"Install"," green",async(b)=>{if(await ask("Install version "+f.version+"?","This page restarts. The hotspot stays on the air. If the version does not run, the one you have now comes back by itself."+(f.old?" This version has no Updates card, so you need Install Monitor or a terminal to go forward again.":""),f.installed?"Reinstall":"Install"))upAct(b,"install",{name:f.name});});
  button("Edit"," blue",(b)=>act(b,()=>openFile(f.name)));
  const get=el("a","btn small","Download");get.href=libUrl("download",f.name);get.setAttribute("download",f.name);get.setAttribute("aria-label","Download "+f.name);acts.append(get);
  button("Delete"," red",async(b)=>{if(await ask("Delete "+f.name+"?",f.installed?"The copy in the library goes. The page that runs now stays installed.":"The copy in the library goes.","Delete","red"))upAct(b,"delete",{name:f.name});},f.locked);
  button(f.locked?"Unlock":"Lock","",async(b)=>{if(!f.locked||await ask("Unlock "+f.name+"?","It can be deleted or overwritten again.","Unlock"))upAct(b,"lock",{name:f.name,locked:!f.locked,confirm:true});});
  row.append(acts);return row;
}
function drawUpdate(u){
  const w=u.swap,busy=u.busy||w.running,channel=u.channel==="testing"?"Testing":"Stable";
  facts($("upfacts"),[["This page","Version __VERSION__",""],["On GitHub",u.found?"Version "+u.found.version+". "+u.found.text:u.busy?"Checking":u.checked?"None found":"Not checked yet",u.found?u.found.tone:"off"],["Channel",channel+(u.follows?", set in Install Monitor":""),""]].concat(u.checked?[["Last check",clock(u.checked),""]]:[]));
  $("upcheck").disabled=$("upget").disabled=!!busy;$("upget").textContent=u.busy==="update"?"Updating\u2026":"Update";$("upcheck").textContent=u.busy==="check"?"Checking\u2026":"Check GitHub";
  $("upchan").hidden=u.follows;if(!u.follows&&upChan!==u.channel){upChan=u.channel;pickRow($("upchan"),[["stable","Stable"],["testing","Testing"]],u.channel,pickChannel);}
  $("upbar").hidden=!u.bar;if(u.bar){$("upbar").firstChild.textContent=barText(u.bar);$("upbar").querySelector("i").style.width=(u.bar.total?Math.min(100,100*u.bar.done/u.bar.total):0)+"%";}
  const said=w.running?"Installing version "+w.version+". It takes a minute or two.":w.ended>0||w.message?w.message:"",tone=w.running?"":w.ok?"ok":"bad",mine=u.said||u.busy;
  $("upsaid").textContent=mine?u.said:said;$("upsaid").className="hint "+(mine?u.tone:tone);$("upsaid").hidden=!$("upsaid").textContent;
  loadOut("update",w.log,()=>{}).then(()=>{$("upbox").hidden=!out("update").text;box($("upout"),out("update").text.trimEnd());});
  $("upbody").hidden=u.follows&&!u.bar&&$("upsaid").hidden&&!out("update").text;
  const now=JSON.stringify([u.files,busy]);
  if(now!==upKey){upKey=now;const at=document.activeElement&&document.activeElement.dataset.lib;put($("uprows"),u.files.length?u.files.map(drawLib):[el("p","hint lib","No versions kept yet. Press Update to get the newest one.")]);
    if(busy)for(const b of $("uprows").querySelectorAll("button"))b.disabled=true;
    const same=at&&[...$("uprows").querySelectorAll("[data-lib]")].find((b)=>b.dataset.lib===at);if(same)same.focus({preventScroll:true});}
  if(upOpen&&!u.busy){upOpen=false;if(u.tone==="ok")fold("uplib",false);}
  upBusy=!!busy;
  sum("upsum",w.running?"Installing "+w.version:busy?"Working":!u.found?u.checked?"None found":"Not checked yet":u.found.tone==="warn"&&u.found.version!=="__VERSION__"?u.found.version+" is ready":u.found.tone==="ok"?"Up to date":u.found.text,u.found&&!busy&&u.found.tone!=="ok"?u.found.tone:"");
  sum("libsum",count(u.files.length,"version")+" kept");
}
async function pickChannel(v){
  if(v===upChan||!await ask(v==="testing"?"Use the Testing channel?":"Use the Stable channel?",v==="testing"?"Update gets the newest version as soon as it is on GitHub. It passed the automatic tests, but it is not proven on many nodes yet.":"Update gets only versions that have been in use for a while.",v==="testing"?"Use Testing":"Use Stable"))return;
  upAct($("upcheck"),"channel",{channel:v});
}
const logs=()=>[["radio","Radio"],["networks","Networks"],...saved.nets.filter((n)=>n.rooms&&n.on).map((n)=>[n.rooms.mode.toLowerCase().replace("-",""),n.rooms.mode]),["page","This page"]];
function drawLogPick(){$("logmodes").hidden=!saved.nets.some((n)=>n.rooms&&n.on);if(!logs().some(([k])=>k===logWhich))logWhich="radio";pickRow($("logpick"),logs(),logWhich,(v)=>{logWhich=v;drawLogPick();loadLog(true);});}
async function loadLog(jump){if(_edCollapsed.lgbody)return;try{const which=logWhich,p=$("logtext"),end=jump||p.scrollHeight-p.scrollTop-p.clientHeight<30,d=await api("/api/log?which="+which);if(which!==logWhich)return;logSliders=d.sliders?d.sliders+"\n":"";p.textContent=d.text||"No lines yet.";p.classList.toggle("placeholder",!d.text);if(end)p.scrollTop=p.scrollHeight;}catch(e){}}
async function tick(){
  clearTimeout(timer);
  if($("app").hidden)return;
  if(!document.hidden){
    try{const d=await api("/api/status");if(d.version!=="__VERSION__"&&!(tab==="edit"&&(netOpen||radioTyped))&&!unsaved()&&!ufName&&!$("ask").open){location.hash=tab;location.reload();return;}drawStatus(d);if(d.lists!==saved.lists&&!busy&&!(tab==="edit"&&(netOpen||$("nets").contains(document.activeElement))))await reload();if(tab==="system"||tab==="edit")drawSystem(await api("/api/system"));if(tab==="system")await loadLog(false);if(listing())await loadHeard();}
    catch(e){if($("app").hidden)return;tell($("next"),e.message+" Trying again.","fail");}
  }
  clearTimeout(timer);timer=setTimeout(tick,upBusy&&(tab==="system"||tab==="edit")?1500:tab==="system"?5000:tab==="edit"&&!(status&&status.install.running)?4000:2000);
}
const TABS=phone?["gateway","heard","edit"]:["gateway","system","edit"];
function shutEdit(){
  const stay=status&&inLive(status.install);
  for(const b of document.querySelectorAll("#p-edit [data-fold]"))if(b.dataset.fold!=="inbody"||!stay)_edCollapsed[b.dataset.fold]=true;
  applyEdCollapsed();foldMarks();if(netOpen&&!netTyped)closeNet();
}
function show(name){if(name!==tab){if(tab==="edit")shutEdit();if(!phone)scrollTo(0,0);}tab=name;seat();for(const n of TABS){$("p-"+n).hidden=n!==name;$("tab-"+n).setAttribute("aria-selected",String(n===name));$("tab-"+n).tabIndex=n===name?0:-1;}if(name==="system"){drawLogPick();$("logtext").textContent="";}if(name==="edit")loadIds();if(name==="edit"&&saved){editNote();loadFiles();}tick();}
TABS.forEach((n,i)=>{$("tab-"+n).addEventListener("click",()=>show(n));$("tab-"+n).addEventListener("keydown",(e)=>{const step=e.key==="ArrowLeft"?-1:e.key==="ArrowRight"?1:0;if(step){const o=TABS[(i+step+TABS.length)%TABS.length];show(o);$("tab-"+o).focus();}});});
if(phone){
  document.documentElement.classList.add("phone");
  $("tab-system").hidden=true;$("tab-heard").hidden=false;$("p-heard").append($("hcard"));$("favcard").append($("favs"));
  const tall={},typing=()=>{const w=innerWidth;tall[w]=Math.max(tall[w]||0,innerHeight);document.documentElement.classList.toggle("typing",innerHeight<tall[w]-140);};
  typing();addEventListener("resize",typing);
  let warned=0;
  window.gatewayBack=()=>{
    if($("app").hidden)return false;
    const box=document.querySelector("dialog[open]");
    if(box){box.close();return true;}
    if(ufName){closeFile();return true;}
    if(tab!=="gateway"){show("gateway");return true;}
    if(!saved||!unsaved()||Date.now()-warned<4000)return false;
    warned=Date.now();toast("The favorites on the Edit tab are not saved yet. Go back once more to leave without saving.",true);return true;
  };
}
drawHeardPick();
setInterval(()=>{if(tab==="gateway"&&!document.hidden)airTime();},1000);
seat();for(const n of["nextnote","pendnote","toastnote"])$(n).addEventListener("click",dismiss);
$("tnum").addEventListener("input",()=>{$("tnum").value=typedNum($("tnum").value,$("tnet").value);});
tmodLook=modules($("tnum"),$("tmod"),()=>{},()=>modeOf($("tnet").value));
const typed_=()=>byName($("tnet").value)?joined($("tnum").value,$("tmod")):$("tnum").value;
document.addEventListener("click",(e)=>{const b=e.target.closest("[data-fold]");if(b){toggleEdSection(b.dataset.fold);foldMarks();if(b.dataset.fold==="fbody")loadFiles();if(b.dataset.fold==="lgbody")loadLog(true);}});
$("ltip").addEventListener("click",()=>{tipOn=!tipOn;tips();});
for(const [n,o] of [["heard","calls"],["calls","heard"]]){$("lt-"+n).addEventListener("click",()=>showList(n));$("lt-"+n).addEventListener("keydown",(e)=>{if(e.key==="ArrowLeft"||e.key==="ArrowRight"){showList(o);$("lt-"+o).focus();}});}
for(const id of ["dmbody","cpbody","idbody","fbody","tsbody","uplib","vtbody","crbody","svbody","lgbody","sdbody","upall","osbody","ntbody"])fold(id,true);
if(!phone){
  const bars=[["hh",()=>[$("top")]],["nh",()=>[$("tab-gateway").parentNode]],["ah",()=>[$("air")]],["th",()=>[$("favhead")]],["fh",()=>[$("tform")]],["lh",()=>[$("listbar")]],["kh",()=>[$("notes")]],["bh",()=>[...document.querySelectorAll(".pwrbar")]]];
  const pin=()=>{for(const [name,all] of bars)document.documentElement.style.setProperty("--"+name,Math.max(...all().map((n)=>n.getBoundingClientRect().height))+"px");},seen_=new ResizeObserver(pin);
  for(const [,all] of bars)for(const n of all())seen_.observe(n);pin();
}
$("uf-textarea").addEventListener("input",()=>{const d=ufDirty();$("uf-save").disabled=!d;ufStatus(d?"Not saved yet.":"","warn");});
$("uf-find-inp").addEventListener("input",()=>findStart("uf"));$("uf-find-inp").addEventListener("keydown",(e)=>findKey(e,"uf"));
const ufStep=(way)=>{findStep("uf",way);if(matchMedia("(hover:hover)").matches)$("uf-textarea").focus({preventScroll:true});};
$("uf-find-prev").addEventListener("click",()=>ufStep(-1));$("uf-find-next").addEventListener("click",()=>ufStep(1));
$("uf-copy").addEventListener("click",()=>copyTextToClipboard($("uf-textarea").value,$("uf-copy")));
$("uf-close").addEventListener("click",closeFile);
$("uf-overlay").addEventListener("keydown",(e)=>{if(e.key==="Escape"&&e.target!==$("uf-find-inp")){e.preventDefault();closeFile();}});
$("uf-save").addEventListener("click",()=>sendFile($("uf-save"),{text:$("uf-textarea").value},"Save "+ufName+"?",isLib(ufName)?"This overwrites the copy in the library. The page that runs now does not change until you press Install.":"This overwrites the file on the Pi. If the hotspot is on, it restarts with your changes and is off the air for a few seconds.","Save"));
$("uf-undo").addEventListener("click",()=>sendFile($("uf-undo"),{undo:true},"Undo your changes?","Every line you changed by hand in "+ufName+" goes back to what this page writes. If the hotspot is on, it restarts.","Undo","red"));
$("uf-reload").addEventListener("click",async()=>{if(!ufDirty()||await ask("Reload the file?","Your changes in "+ufName+" are lost.","Reload","red"))act($("uf-reload"),()=>openFile(ufName));});
addEventListener("resize",()=>{if(saved)editNote();});
$("tnet").addEventListener("change",()=>{if(status)drawFavs(status);});
$("idget").addEventListener("click",()=>{fold("idbody",false);idAct({action:"get"});});
$("iddrop").addEventListener("click",async()=>{if(await ask("Remove both lists?","This page shows DMR IDs as numbers again, and the Server box offers only a few servers. Your networks stay. Daily updates stop until you press Download.","Remove","red"))idAct({action:"remove"});});
watchList();
$("tform").addEventListener("submit",(e)=>{e.preventDefault();const n=typed_();if($("tmod").matches(".want:not([hidden])")){toast("Pick the module of "+n+".",true);$("tmod").focus();return;}if(!n){toast("Type a talkgroup number, or press one of the favorites.",true);$("tnum").focus();return;}go($("tgo"),$("tnet").value,n);});
$("tsave").addEventListener("click",()=>{const t=status&&(status.tune.dial||status.tune),typed=typed_(),num=typed||(t&&!t.off?t.tg:""),net=typed?$("tnet").value:t?t.net:"";
  if(!num){toast("Type a talkgroup number first.",true);$("tnum").focus();return;}if(!drafts[net]){toast("Pick a network first.",true);return;}rowOn(net,num);});
$("tstart").addEventListener("click",startPick);
$("toff").addEventListener("click",()=>cycle($("toff"),{off:true},"Disconnecting."));
$("txoff").addEventListener("click",()=>act($("txoff"),async()=>{const on=status&&status.host.on;await api("/api/service",{unit:"mmdvmhost.service",action:on?"stop":"start"});return{message:on?"Transmit is off. It comes back when you turn it on, or when the Pi restarts.":"Transmit is on."};}));
async function saveFavs(button){
  for(const n of saved.nets){const i=drafts[n.name].findIndex((r)=>r.label.trim()&&!r.num);if(i>=0){fold(sectionOf(n.name),false);toast(drafts[n.name][i].label.trim()+" on "+n.name+" needs its talkgroup number.",true);$(sectionOf(n.name)).querySelectorAll(".slot")[i].querySelector(".t").focus();return;}}
  $("nets").inert=true;await act(button,async()=>{const d=await api("/api/favs",{favs:saved.nets.flatMap((n)=>typedOn(n.name))});await reload(-1,true);return d;});$("nets").inert=false;editNote();}
$("esave").addEventListener("click",()=>saveFavs($("esave")));
$("ereload").addEventListener("click",async()=>{if(!unsaved()||await ask("Drop your changes?","The favorites go back to what is saved on this Pi.","Reload"))act($("ereload"),async()=>{await reload(-1,true);return{message:"Loaded again."};});});
$("nadd").addEventListener("click",()=>{openNet(null);$("nnet").focus();});
$("nclose").addEventListener("click",()=>{const n=editing;closeNet();(n?$(sectionOf(n)).previousElementSibling.querySelector("[data-net]"):$("nadd")).focus();});
$("nnet").addEventListener("change",pickNet);$("nsrv").addEventListener("change",pickServer);
$("nname").addEventListener("input",()=>{if($("naddr").hidden||!$("naddr").value)drawServer();giveWord();fillPre();wordNote();});
$("naddr").addEventListener("input",()=>{srvOwn=true;giveWord();fillPre();wordNote();});$("nword").addEventListener("input",()=>wordNote());
$("npre").addEventListener("change",preNote);
for(const kind of ["input","change"])$("nform").addEventListener(kind,()=>{netTyped=true;});
$("nform").addEventListener("submit",(e)=>{e.preventDefault();act($("nsave"),async()=>{
  const at=saved.nets.findIndex((n)=>n.name===editing);if(at>=0&&saved.nets[at].has_password&&!$("nword").value)throw new Error("Type the password, or press Forget password.");const d=await api("/api/net",{action:"save",was:editing,net:{name:$("nname").value,address:$("naddr").value,password:$("nword").value,prefix:$("npre").value,on:$("non").value==="1"}});await reload(at);closeNet();return d;});});
$("nforget").addEventListener("click",async()=>{const n=editing;if(await ask("Forget the password?","This Pi deletes the hotspot password for "+n+" and leaves that network.","Forget","red"))act($("nforget"),async()=>{const d=await api("/api/net",{action:"forget",was:n});await reload();closeNet();return d;});});
$("ndrop").addEventListener("click",async()=>{const n=editing,c=saved.favs.filter((f)=>f.net===n).length;if(await ask("Remove "+n+"?","This Pi forgets the network and its password"+(c?", and "+(c===1?"its favorite":"its "+c+" favorites")+" too.":"."),"Remove","red"))act($("ndrop"),async()=>{const d=await api("/api/net",{action:"remove",was:n});await reload();closeNet();return d;});});
$("ffile").addEventListener("click",()=>{if(settled())$("ffin").click();});
$("fnode").addEventListener("click",()=>settled()&&act($("fnode"),async()=>{const d=await api("/api/favorites-file",{node:true});await reload();return d;}));
$("ffin").addEventListener("change",()=>{const f=$("ffin").files[0];if(!f)return;act($("ffile"),async()=>{try{if(f.size>48000)throw new Error("That file is too big for a favorites file.");const d=await api("/api/favorites-file",{text:await f.text()});await reload();return d;}finally{$("ffin").value="";}});});
$("freq").addEventListener("input",()=>{$("freq").value=$("freq").value.replace(/[^0-9.]/g,"");freqNote();});
for(const [i,not] of [["nxend",/[^A-Z0-9]/g],["m17end",/[^A-Z]/g],["call",null]])$(i).addEventListener("input",()=>{if(not)$(i).value=$(i).value.toUpperCase().replace(not,"");nxNote();});
for(const i of ["did","suffix","nxid"])$(i).addEventListener("input",()=>{$(i).value=$(i).value.replace(/\D/g,"");});
for(const kind of ["input","change"])$("rform").addEventListener(kind,()=>{radioTyped=true;});
$("rform").addEventListener("submit",(e)=>{e.preventDefault();act($("rsave"),async()=>{
  const d=await api("/api/settings",{radio:{freq:$("freq").value,cc:$("cc").value,power:power,call:$("call").value,id:$("did").value,suffix:$("suffix").value,nxid:$("nxid").value,nxend:$("nxend").value,m17end:$("m17end").value,cwid:$("cwid").value,limit:$("limit").value}});
  take(await api("/api/settings"));showRadio();showLists();return d;});});
$("rundo").addEventListener("click",()=>{if(saved)showRadio();});
const job=(b,action)=>act(b,()=>api("/api/install",{action:action}));
const builds=["rebuild","update"];
$("in-go").addEventListener("click",async()=>{if(!status||!status.install.complete)job($("in-go"),"install");else if(await ask("Update the hotspot programs?","It downloads and builds only what has a fix. The hotspot keeps running until the new build is ready, and then restarts.","Update"))job($("in-go"),"update");});
$("in-stop").addEventListener("click",async()=>{const again=status&&builds.includes(status.install.action);if(await ask(again?"Stop the build?":"Stop the install?",again?"The programs that are installed now stay as they are.":"The finished steps are kept. Install carries on from there.","Stop"))job($("in-stop"),"stop");});
$("in-again").addEventListener("click",async()=>{if(await ask("Build the programs again?","It downloads and builds every program from the start. It takes a while. The hotspot keeps running until the new build is ready.","Build again"))job($("in-again"),"rebuild");});
const listed=(rows)=>rows.map((x)=>"\u2022 "+x).join("\n");
$("in-reset").addEventListener("click",async()=>{let p;try{p=await api("/api/install/plan");}catch(e){toast(e.message,true);return;}
  if(!p.remove.length){toast(p.message);return;}
  if(await ask("Reset the install?","It removes:\n"+listed(p.remove)+"\n\nIt keeps:\n"+listed(p.keep),"Reset","red"))job($("in-reset"),"reset");});
const said=()=>"DMR_1701_Gateway __VERSION__, ";
$("logcopy").addEventListener("click",()=>copyTextToClipboard(said()+logs().find((x)=>x[0]===logWhich)[1]+" log\n"+logSliders+$("logtext").textContent,$("logcopy")));
for(const [id,title,list] of [["dmcopy","DM-1701","facts"],["vtcopy","Voice test","vtfacts"]])$(id).addEventListener("click",()=>copyTextToClipboard(said()+title+"\n"+[...$(list).children].map((x)=>[...x.children].map((y)=>y.textContent).join(": ")).join("\n"),$(id)));
for(const which of ["modes","all","echo"])$("log"+which).addEventListener("click",async()=>{const b=$("log"+which);b.disabled=true;try{copyTextToClipboard((await api("/api/log?which="+which)).text,b);}catch(e){toast(e.message,true);}b.disabled=false;});
$("resetcopy").addEventListener("click",()=>copyTextToClipboard(said()+"Reset\n"+out("reset").text.trim(),$("resetcopy")));
$("hhold").addEventListener("click",()=>holdHeard(!heardHeld));
$("upcheck").addEventListener("click",()=>upAct($("upcheck"),"check"));
$("upget").addEventListener("click",async()=>{fold("upall",false);if(await upAct($("upget"),"update"))upOpen=true;});
$("upcopy").addEventListener("click",()=>copyTextToClipboard(said()+"Install output\n"+out("update").text.trim(),$("upcopy")));
$("upfile").addEventListener("click",()=>$("upfin").click());
$("upfin").addEventListener("change",()=>{const f=$("upfin").files[0];if(!f)return;act($("upfile"),async()=>{try{if(f.size>5242880)throw new Error("That file is larger than 5 MB, so it is not a version of this page.");return await api(libUrl("upload",f.name),f);}finally{$("upfin").value="";}});});
$("sdtest").addEventListener("click",()=>act($("sdtest"),()=>api("/api/sdtest",{})));
$("vtest").addEventListener("click",()=>act($("vtest"),()=>api("/api/voicetest",{})));
$("ekeep").addEventListener("click",()=>act($("ekeep"),()=>api("/api/echocall",{})));
function powerCard(card){
  const body=el("div","body"),acts=el("div","acts");
  for(const [name,cls,what,title,text,yes] of [["Restart Pi","amber","reboot","Restart the Pi?","The hotspot and this page are off for a minute or two.","Restart"],["Shut down","red","shutdown","Shut the Pi down?","Wait for its light to stop before you pull the plug. To start it again, plug it back in.","Shut down"]]){
    const b=el("button","btn "+cls,name);b.type="button";
    b.addEventListener("click",async()=>{if(await ask(title,text+(unsaved()?" The favorites on the Edit tab are not saved yet.":""),yes,cls))act(b,()=>api("/api/power",{action:what,confirm:true}));});
    acts.append(b);
  }
  body.append(acts,el("p","hint","Each one asks first. The radio leaves hotspot mode about 20 seconds after the Pi stops."));
  if(card.matches(".pwrbar"))put(card,[el("h2","","Power"),acts]);else put(card,[el("h2","","Power"),body]);
}
document.querySelectorAll("[data-pwr]").forEach(powerCard);
$("logout").addEventListener("click",async()=>{try{await api("/api/logout",{});}catch(e){}showLogin();});
$("loginform").addEventListener("submit",async(e)=>{e.preventDefault();const b=$("login-btn");b.disabled=true;$("lerr").textContent="";try{await api("/api/login",{password:$("pw").value});$("pw").value="";await showApp();}catch(x){$("lerr").textContent=x.message;}b.disabled=false;});
document.addEventListener("visibilitychange",()=>{if(!document.hidden)tick();});
drawSizes();
(async()=>{try{const d=await api("/api/whoami");if(d.auth){await showApp();const at=location.hash.slice(1);if(at){history.replaceState(null,"","/");if(TABS.includes(at))show(at);}}else showLogin();}catch(e){showLogin();$("lerr").textContent=e.message;}})();
})();
</script>
</body>
</html>
"""


def _write_launcher():
    launcher_write(_LAUNCHER_PATH, _LAUNCHER_CODE)


def _systemctl(*args, timeout=120):
    try:
        return subprocess.run(["systemctl", *args], capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(["systemctl", *args], 1, "", "systemctl %s timed out" % " ".join(args))
    except OSError as exc:
        return subprocess.CompletedProcess(["systemctl", *args], 1, "", "systemctl %s: %s" % (" ".join(args), exc))


def _replace_link(path, target):
    tmp = "%s.%s.tmp" % (path, secrets.token_hex(4))
    os.symlink(target, tmp)
    os.replace(tmp, path)


def service_content(run_path):
    return """[Unit]
Description=DMR_1701_Gateway: the page that runs a DM-1701 DMR hotspot
After=network-online.target
Wants=network-online.target

[Service]
Type=notify
NotifyAccess=main
ExecStart=/usr/bin/python3 %s %s
Restart=always
RestartSec=3s
TimeoutStartSec=60
StandardOutput=journal
StandardError=journal

[Install]
WantedBy=multi-user.target
""" % (_LAUNCHER_PATH, run_path)


def install_service():
    if os.geteuid() != 0:
        print("Error: installing needs root. Run with sudo.")
        sys.exit(1)
    current = os.path.realpath(__file__)
    print("Installing %s v%s..." % (APP_NAME, VERSION))
    os.makedirs(INSTALL_DIR, mode=0o755, exist_ok=True)
    os.chmod(INSTALL_DIR, 0o755)
    dest = os.path.join(INSTALL_DIR, os.path.basename(current))
    if current != dest:
        tmp = "%s.%s.tmp" % (dest, secrets.token_hex(4))
        shutil.copy2(current, tmp)
        os.chmod(tmp, 0o755)
        os.replace(tmp, dest)
        print("  [+] Copied %s -> %s" % (os.path.basename(current), dest))
    os.chmod(dest, 0o755)
    _replace_link(INSTALL_BIN_PATH, dest)
    print("  [+] Symlinked %s -> %s" % (INSTALL_BIN_PATH, dest))
    _write_launcher()
    s = load_settings()
    if not os.path.exists(CONF_PATH):
        write_settings(s)
        print("  [+] Wrote %s" % CONF_PATH)
    atomic_write(SYSTEMD_SERVICE_PATH, service_content(INSTALL_BIN_PATH), mode=0o644)
    print("  [+] Wrote %s" % SYSTEMD_SERVICE_PATH)
    try:
        mark, msg = open_firewall_port(PORT)
    except (OSError, subprocess.TimeoutExpired) as exc:
        mark, msg = "!", "could not open the firewall port: %s" % exc
    print("  [%s] %s" % (mark, msg))
    for args in (("daemon-reload",), ("enable", SERVICE_NAME)):
        r = _systemctl(*args)
        if r.returncode != 0:
            print("  [!] systemctl %s failed: %s" % (" ".join(args), (r.stderr or r.stdout).strip()))
    r = _systemctl("restart", SERVICE_NAME)
    if r.returncode != 0:
        print("  [!] systemctl restart failed: %s" % (r.stderr or r.stdout).strip())
        sys.exit(1)
    print("  [+] %s enabled and started" % SERVICE_NAME)
    for name in os.listdir(INSTALL_DIR):
        old = os.path.join(INSTALL_DIR, name)
        if old != dest and name.endswith(".py") and os.path.isfile(old) and not os.path.islink(old):
            os.remove(old)
            print("  [-] Removed the previous version %s" % old)
    scheme = "https" if s["server"].get("https", True) else "http"
    print("Open %s://<node-address>:%d and log in with the root password." % (scheme, PORT))


def uninstall_service():
    if os.geteuid() != 0:
        print("Error: uninstalling needs root. Run with sudo.")
        sys.exit(1)
    print("Removing %s..." % APP_NAME)
    if job_now()["running"]:
        _systemctl("stop", JOB_UNIT + ".service")
    _systemctl("disable", "--now", SERVICE_NAME)
    for p in (SYSTEMD_SERVICE_PATH, INSTALL_BIN_PATH):
        if os.path.lexists(p):
            os.remove(p)
            print("  [-] Removed %s" % p)
    _systemctl("daemon-reload")
    remove_hotspot(lambda text: print("  [-] %s" % text))
    others_back(lambda text: print("  [-] %s" % text))
    for path in (INSTALL_DIR, STATE_DIR, RUN_DIR):
        if os.path.isdir(path):
            shutil.rmtree(path, ignore_errors=True)
            print("  [-] Removed %s" % path)
    launcher_remove(_LAUNCHER_PATH, _SYSTEMD_UNIT_DIR)
    print("  Settings kept in %s, with the network passwords. Delete the file if you don't need it." % CONF_PATH)
    print("  Debian packages the hotspot used are kept: %s" % ", ".join(PACKAGES))
    try:
        mark, msg = close_firewall_port(PORT)
    except (OSError, subprocess.TimeoutExpired) as exc:
        mark, msg = "!", "could not close the firewall port: %s" % exc
    print("  [%s] %s" % (mark, msg))


def run_server(port):
    global _TLS_NOTE
    roll_start()
    settings = settings_now()
    try:
        make_config_dir()
        os.makedirs(RUN_DIR, mode=0o755, exist_ok=True)
    except OSError as exc:
        log_event("Can't create a folder: %s" % exc, "warn")
    try:
        httpd = Server(("0.0.0.0", port), Handler)
    except OSError as exc:
        log_event("Cannot listen on port %d: %s" % (port, exc), "err")
        return 1
    https = settings["server"]["https"]
    tls_dir = (tls_node_dir(NODE_TLS_DIR, TLS_SOURCES, "dmrgate", log_event) if https else None) or TLS_DIR
    _TLS_NOTE = tls_start(httpd, https, tls_dir, "dmrgate", log_event)
    if _TLS_NOTE:
        log_event(_TLS_NOTE, "warn")
    scheme = "https" if httpd.ssl_ctx is not None else "http"
    tool_announce("dmrgate", port, scheme, VERSION)
    threading.Thread(target=keeper_loop, daemon=True, name="keeper").start()
    threading.Thread(target=heard_loop, daemon=True, name="heard").start()
    log_event("%s v%s on %s port %d" % (APP_NAME, VERSION, scheme, port), "ok")
    sd_notify("READY=1")

    def _on_term(signum, frame):
        threading.Thread(target=httpd.shutdown, name="shutdown", daemon=True).start()

    signal.signal(signal.SIGTERM, _on_term)
    try:
        httpd.serve_forever(poll_interval=0.5)
    except KeyboardInterrupt:
        pass
    finally:
        sd_notify("STOPPING=1")
        httpd.server_close()
    return 0


def main():
    parser = argparse.ArgumentParser(description="%s v%s: a DMR hotspot on a DM-1701 with RadioFoundry" % (APP_NAME, VERSION))
    parser.add_argument("--install", action="store_true", help="Install as a systemd service & start")
    parser.add_argument("--uninstall", action="store_true", help="Stop & remove the services and the hotspot programs")
    parser.add_argument("--hotspot", choices=("install", "update", "rebuild", "reset"),
                        help="Build, build again or reset the hotspot programs (what the page's Install card runs)")
    parser.add_argument("--swap", metavar="FILE", help="Install another version of this page, and go back if it does not start (what the page's Updates card runs)")
    parser.add_argument("--port", type=int, default=PORT, help="Port to listen on (default %d)" % PORT)
    parser.add_argument("--version", action="version", version="%s %s (%s)" % (APP_NAME, VERSION, DATE_STR))
    args = parser.parse_args()
    if args.install:
        install_service()
        print("The page's Install card then builds the hotspot programs.")
        return 0
    if args.uninstall:
        uninstall_service()
        return 0
    if args.hotspot:
        return hotspot_job(args.hotspot)
    if args.swap:
        return swap_job(args.swap)
    if not 1 <= args.port <= 65535:
        parser.error("--port must be 1 to 65535")
    return run_server(args.port)


if __name__ == "__main__":
    sys.exit(main())

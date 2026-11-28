# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 makrohard
"""W3 dry run orchestrator (offline: fake LoRaHAM daemon, no radio, no RF).

meshtasticd (transparent module, meshtastic/firmware PR #12299; podman) --TCP 127.0.0.1:BR--> bridge --unix--> fake daemon.
Steps: handshake; SET/read-back gate; TX path (frame decoded + decrypted at the fake); RX path (crafted
frame + a recorded ACK in, meshtasticd's client sees it); QueueStatus fill/drain; TX_RESULT
mapping; read-back mismatch keeps the gate shut; unplug -> link closed -> READY -> gate again.
Every step writes evidence into PROOF; checks.json holds PASS/FAIL per check with the evidence lines.
Usage: python w3run.py PROOF SCRATCH   (env: see run-w3.sh)
"""

import json
import os
import re
import socket
import subprocess
import sys
import time

PROOF, S = sys.argv[1], sys.argv[2]
E = os.environ
BR, API = int(E["W3_BR_PORT"]), int(E["W3_API_PORT"])
PODMAN = E["W3_PODMAN"].split()
IMAGE, CTR = E["W3_IMAGE"], E["W3_CTR"]
BRIDGE_PY, BRIDGE_SRC, MT_PY, LHPC_PY = E["W3_BRIDGE_PY"], E["W3_BRIDGE_SRC"], E["W3_MT_PY"], sys.executable
HERE = os.path.dirname(os.path.abspath(__file__))
if relative := [x for x in (BRIDGE_PY, MT_PY, PROOF, S) if not os.path.isabs(x)]:
    sys.exit(f"w3run: absolute paths only (run it through run-w3.sh): {relative}")
sys.path.insert(0, HERE)
import oracles  # noqa: E402  (from HERE)

PSK = "1PG7OiApB1nwvP+rz05pAQ=="  # the default channel key (AQ== expanded), LongFast hash 0x08
FD = f"{S}/fd"
W3_ROLE = E.get("W3_ROLE", "CLIENT_MUTE")
REGION = E.get("W3_REGION", "EU_868")
# LONG_FAST's frequency: the slot firmware takes from the hash of the channel name "LongFast" (RadioInterface.cpp
# resolveFrequencySlot): EU_868 has one slot, EU_433 four (djb2 % 4 + 1 = slot 4)
FREQ = {"EU_868": "869.525", "EU_433": "433.875"}[REGION]
checks: list[dict] = []
procs: list[subprocess.Popen] = []
T0 = time.time()


def say(msg):
    print(f"[{time.time() - T0:7.1f}s] {msg}", flush=True)


def check(cid, what, ok, evidence=""):
    r = {"id": cid, "what": what, "result": "PASS" if ok else "FAIL", "evidence": evidence}
    checks.append(r)
    say(f"{r['result']} {cid}: {what} | {str(evidence)[:200]}")
    return ok


def info(cid, what, evidence):
    checks.append({"id": cid, "what": what, "result": "INFO", "evidence": evidence})
    say(f"INFO {cid}: {what} | {str(evidence)[:200]}")


def bg(name, cmd, **kw):
    f = open(f"{PROOF}/{name}", "w")
    p = subprocess.Popen(cmd, stdout=f, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, **kw)
    procs.append(p)
    return p


def read(name):
    try:
        return open(f"{PROOF}/{name}", errors="replace").read()
    except FileNotFoundError:
        return ""


def lines(name, pat, since=0):
    return [ln for ln in read(name).splitlines()[since:] if re.search(pat, ln)]


def nlines(name):
    return len(read(name).splitlines())


def wait(name, pat, timeout, since=0):
    end = time.time() + timeout
    while time.time() < end:
        if found := lines(name, pat, since):
            return found
        time.sleep(0.25)
    return []


def ctl(**cmd):
    with socket.socket(socket.AF_UNIX) as s:
        s.connect(f"{FD}/ctl.sock")
        s.sendall((json.dumps(cmd) + "\n").encode())
        return json.loads(s.makefile().readline())


def fake_events(ev=None, since_t=0.0):
    out = []
    for ln in read("fake-daemon.jsonl").splitlines():
        e = json.loads(ln)
        if (ev is None or e["ev"] == ev) and e["t"] >= since_t:
            out.append(e)
    return out


def client(tag, *args, timeout=90):
    with open(f"{PROOF}/client-{tag}.jsonl", "w") as f:
        rc = subprocess.run([MT_PY, "-I", f"{HERE}/mtclient.py", str(API), *args], stdout=f, stderr=subprocess.STDOUT,
                            stdin=subprocess.DEVNULL, timeout=timeout).returncode
    return rc, [json.loads(x) for x in read(f"client-{tag}.jsonl").splitlines() if x.startswith("{")]


def port_up(port, timeout):
    end = time.time() + timeout
    while time.time() < end:
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", port)) == 0:
                return True
        time.sleep(0.5)
    return False


def mtd_log():
    # podman logs, re-read in full each time (the container keeps its log across restarts)
    r = subprocess.run([*PODMAN, "logs", CTR], capture_output=True, text=True)
    open(f"{PROOF}/meshtasticd.log", "w").write(r.stdout + r.stderr)


def mtd_wait(pat, timeout, since=0):
    end = time.time() + timeout
    while time.time() < end:
        mtd_log()
        if found := lines("meshtasticd.log", pat, since):
            return found
        time.sleep(1)
    return []


def text_frame(sender, pid, to, text, hop_limit, hop_start, channel=8):
    import base64

    from fake_daemon import HDR, ctr
    data = b"\x08\x01\x12" + bytes([len(text)]) + text.encode()  # Data{portnum: TEXT_MESSAGE_APP, payload}
    enc = ctr(base64.b64decode(PSK), pid, sender, data)
    return HDR.pack(to, sender, pid, hop_limit | (hop_start << 5), channel, 0, sender & 0xFF) + enc


def plain_text(hexstr):
    b = bytes.fromhex(hexstr)
    if len(b) > 4 and b[0] == 0x08 and b[1] == 0x01 and b[2] == 0x12:
        return b[4:4 + b[3]].decode(errors="replace")
    return None


def qs(since):
    return [tuple(map(int, m.groups())) for ln in lines("bridge.log", r"QueueStatus", since)
            if (m := re.search(r"res=(\d+) free=(\d+)/", ln))]


def main():
    os.makedirs(FD, exist_ok=True)
    os.makedirs(f"{S}/prefs", exist_ok=True)
    say(f"W3 dry run, proof {os.path.basename(PROOF)}")
    for port in (BR, API):
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", port)) == 0:
                check("S0", f"port {port} free", False, "in use: abort")
                return
    # S1 fake daemon
    bg("fake-daemon.out", [LHPC_PY, "-I", f"{HERE}/fake_daemon.py", FD, f"{PROOF}/fake-daemon.jsonl", "--chip", "SX1262",
                           "--psk-b64", PSK], cwd=HERE)
    for _ in range(40):
        if os.path.exists(f"{FD}/ctl.sock"):
            break
        time.sleep(0.25)
    # S2 bridge
    env = dict(E, PYTHONPATH=BRIDGE_SRC, PYTHONDONTWRITEBYTECODE="1")
    bg("bridge.log", [BRIDGE_PY, "-m", "loraham_mt", "--listen", f"127.0.0.1:{BR}", "--conf-socket", f"{FD}/conf.sock",
                      "--data-socket", f"{FD}/data.sock", "--max-power", "10"], env=env, cwd=S)
    check("S2", "bridge up on loopback, daemon opened (SET TXRESULT=1, GET STATUS)",
          bool(wait("bridge.log", r"daemon radio READY", 15)) and port_up(BR, 10),
          lines("bridge.log", r"listening|daemon radio"))
    # S3 meshtasticd
    r = subprocess.run([*PODMAN, "run", "-d", "--name", CTR, "--network", f"pasta:-T,{BR}", "-p", f"127.0.0.1:{API}:4403",
                        "-v", f"{PROOF}/config.yaml:/cfg/config.yaml:ro,Z", "-v", f"{S}/prefs:/var/lib/meshtasticd:Z",
                        IMAGE, "/usr/bin/meshtasticd", "-c", "/cfg/config.yaml"], capture_output=True, text=True)
    info("S3", "meshtasticd container start", (r.returncode, r.stdout.strip()[:12], r.stderr.strip()[-300:]))
    if r.returncode:
        return
    up = port_up(API, 60)
    conn = mtd_wait(r"Transparent radio: (connected|can't open)", 30)
    check("S3", "meshtasticd API up and its transparent link reaches the bridge through pasta -T", up and any(
        "connected" in x for x in conn), conn[:2])
    # S4 first boot: region UNSET -> no push (PR: "no LoRa region set"), gate shut
    wr = mtd_wait(r"no LoRa region set|ready", 30)
    check("S4a", "handshake done: want_config dump answered, region UNSET leaves the node as it is", any(
        "no LoRa region set" in x for x in wr), wr[:2])
    check("S4b", "no SET to the daemon and no positive free before a push", not [x for x in fake_events("conf")
          if x["rx"].startswith("SET MODE")] and all(f == 0 for _, f in qs(0)), qs(0)[:4])
    mtd_log()
    check("S4d", "every FromRadio of the handshake decodes at meshtasticd (no 'undecodable FromRadio')",
          not lines("meshtasticd.log", r"undecodable FromRadio"), lines("meshtasticd.log", r"undecodable FromRadio")[:2])
    rc, ev = client("info0", "info")
    info("S4c", "meshtasticd node + LoRa config before setradio", ev)
    # S5 live order (DEC-W3-D1 ROLE): role CLIENT_MUTE + tx_power, read back, THEN region
    t5 = time.time()
    b5 = nlines("bridge.log")
    rc, ev = client("setpre", "setpre", "10", W3_ROLE)
    info("S5", f"setpre role {W3_ROLE} + tx_power 10 (region UNSET)", (rc, ev))
    # a device-config write makes meshtasticd reboot itself (Power.cpp:1076-1077, portduino re-exec of argv[0])
    rb = mtd_wait(r"Rebooting", 15)
    at = next((k for k, ln in enumerate(read("meshtasticd.log").splitlines()) if "Rebooting" in ln), 0)
    back = mtd_wait(r"Portduino is starting", 30, at) if rb else []
    up = port_up(API, 60) and bool(mtd_wait(r"Transparent radio: .*left as it is", 30, at))
    check("S5b0", "the role write's self-reboot re-execs meshtasticd in the container (absolute argv[0]) and it is back",
          bool(rb) and bool(back) and up, (rb[:1], back[:1], lines("meshtasticd.log", r"execv")[:2]))
    if not up:  # no restart by the harness: the self-reboot is part of what is proven
        return
    time.sleep(5)  # let the bridge serve the new link and end the old one (newest wins)
    rc, ev = client("info-pre", "info")
    lo = next((e for e in ev if e["ev"] == "lora"), {})
    check("S5p", f"read back before region: role {W3_ROLE}, tx_power 10, region UNSET", lo.get("role") == W3_ROLE and
          lo.get("tx_power") == 10 and lo.get("region") == 0, lo)
    check("S5q", "nothing at the daemon before region (no SET, no frame)", not [x for x in fake_events("conf", t5)
          if x["rx"].startswith("SET MODE")] and not fake_events("tx", t5), len(fake_events("tx", t5)))
    rc, ev = client("setregion", "setregion")
    info("S5r0", f"setregion {REGION} LONG_FAST", (rc, ev))
    ready = mtd_wait(r"Transparent radio: .* ready", 40)
    sets = [x for x in fake_events("conf", t5) if x["rx"].startswith("SET MODE")]
    gets = [x for x in fake_events("conf", t5) if x["rx"] == "GET RADIO"]
    check("S5a", "meshtasticd reports the transparent radio ready", bool(ready), ready[:1])
    if not ready:  # no restart by the harness
        return
    check("S5b", f"daemon got the table SET ({REGION} LONG_FAST = {FREQ} MHz SF11 BW250 CR5 SYNC 0x2B PRE 16, "
          "POWER 10) and a GET RADIO read-back after it", bool(sets) and bool(gets) and gets[0]["t"] >= sets[0]["t"] and
          sets[0]["rx"] == f"SET MODE=LORA FREQ={FREQ} SF=11 BW=250 CR=5 SYNC=0x2B PREAMBLE=16 CRC=1 LDRO=AUTO POWER=10",
          [x["rx"] + " -> " + x["tx"] for x in (sets[:1] + gets[:1])])
    order = lines("bridge.log", r"QueueStatus|applied and read back", b5)
    check("S5c", "QueueStatus free>0 only after 'applied and read back' (log order)",
          oracles.free_only_after_applied(order), order[:6])
    rc, ev = client("info1", "info")
    me = next((e["num"] for e in ev if e["ev"] == "me"), None)
    info("S5d", "meshtasticd node + LoRa config after setradio (tx_power read back as applied)", ev)
    # S6 TX path
    t6 = time.time()
    b6 = nlines("bridge.log")
    # meshtasticd serves ONE API client: a second connection force-closes the first ("Force close previous
    # TCP connection"), so the listener lives only through S6+S7 and every other client runs after it ended
    lst = bg("client-listen.jsonl", [MT_PY, "-I", f"{HERE}/mtclient.py", str(API), "send", "w3 tx", "3", "3", "30"])
    wait("client-listen.jsonl", r'"k": 2', 40)
    time.sleep(4)
    sent = [json.loads(x) for x in read("client-listen.jsonl").splitlines() if x.startswith("{")]
    tx = fake_events("tx", t6)
    want = [e["text"] for e in sent if e["ev"] == "sent"]
    got = [plain_text(e["plain"]) for e in tx if e.get("plain")]
    check("S6a", "every text reached the daemon exactly once, decrypted with the channel key to the same text",
          oracles.each_text_once(want, got), {"sent": want, "decrypted": got})
    ok_hdr = all(e["to"] == "0xffffffff" and e["channel"] == 8 and int(e["fr"], 16) == me for e in tx if plain_text(
        e.get("plain", "")) in want) if me else False
    check("S6b", "16-byte header: to broadcast, from = meshtasticd's node, channel hash 0x08", ok_hdr,
          [{k: e[k] for k in ("id", "fr", "to", "hop_limit", "hop_start", "channel", "relay", "len")} for e in tx][:4])
    check("S6c", "each frame went out on the read-back settings (fake state at TX = the SET)", all(
        e["state"]["FREQ"] == FREQ and e["state"]["POWER"] == "10" and e["radio"] == "READY" for e in tx), len(tx))
    check("S6d", "TX_RESULT OK -> bridge 'TX ... TX_RESULT OK' + QueueStatus res=0 per frame", len(lines(
        "bridge.log", r"TX_RESULT OK", b6)) >= len(want) and sum(1 for r_, _ in qs(b6) if r_ == 0) >= len(want),
          lines("bridge.log", r"TX_RESULT", b6)[:4])
    # S7 RX path: crafted text from a fake peer, then a recorded routing ACK (synthetic node numbers, re-encrypted)
    b7 = nlines("bridge.log")
    rf = text_frame(0x0A0B0C0D, 0x5733A001, 0xFFFFFFFF, "w3 rx 00", hop_limit=2, hop_start=3)
    ctl(op="rx", hex=rf.hex(), rssi=-80.0, snr=7.5)
    time.sleep(3)
    ack = "0200dec00100dec0a75c3fe26308000108da96be7fe9c642ea24a0a740"
    ctl(op="rx", hex=ack, rssi=-41.0, snr=6.0)
    time.sleep(3)
    ctl(op="rx", hex="00" * 10, rssi=-90.0, snr=1.0)  # shorter than the header: dropped by the bridge
    time.sleep(2)
    check("S7a", "bridge passed the RX frames on with RSSI/SNR (and dropped the short one)", len(lines(
        "bridge.log", r"^.*RX 0x5733a001 from 0x0a0b0c0d", b7)) == 1 and bool(lines("bridge.log", r"RX 0xe23f5ca7", b7)) and
          bool(lines("bridge.log", r"RX 10 B dropped", b7)), lines("bridge.log", r"RX ", b7))
    mtd_log()
    check("S7b", "meshtasticd logged Lora RX for both with rxRSSI/rxSNR from the daemon", bool(lines(
        "meshtasticd.log", r"Lora RX \(id=0x5733a001 fr=0x0a0b0c0d.*rxSNR=7\.5 rxRSSI=-80")) and bool(lines(
        "meshtasticd.log", r"Lora RX \(id=0xe23f5ca7 fr=0xc0de0001")), lines("meshtasticd.log", r"Lora RX")[:3])
    lst.wait(timeout=90)
    rxs = [json.loads(x) for x in read("client-listen.jsonl").splitlines() if x.startswith("{")]
    hit = [e for e in rxs if e.get("ev") == "rx" and e.get("text") == "w3 rx 00"]
    check("S7c", "meshtasticd's API client got the crafted text from !0a0b0c0d with rssi -80 / snr 7.5", bool(hit) and
          hit[0]["fr"] == 0x0A0B0C0D and hit[0]["rssi"] == -80 and hit[0]["snr"] == 7.5, hit[:1])
    info("S7d", "API client events (rx)", [e for e in rxs if e.get("ev") == "rx"][:6])
    relayed = [{k: e[k] for k in ("id", "fr", "to", "hop_limit", "hop_start", "relay")} for e in fake_events("tx", t6)
               if me and int(e["fr"], 16) != me]
    if W3_ROLE == "CLIENT_MUTE":
        check("S7e", "CLIENT_MUTE: meshtasticd relayed none of the received frames (no third-party TX)", not relayed,
              relayed)
    else:
        info("S7e", "frames meshtasticd relayed (from != own node): flood rebroadcast", relayed)
    info("S7g", "own non-probe frames (NodeInfo etc.: count them in the live TX budget)",
         [{"id": e["id"], "to": e["to"], "port": bytes.fromhex(e["plain"])[1] if e.get("plain") else None, "len": e["len"]}
          for e in fake_events("tx", t6) if me and int(e["fr"], 16) == me and plain_text(e.get("plain", "")) is None])
    mtd_log()
    info("S7f", "API client force-closes (meshtasticd serves one API client; 0 expected per client run)",
         len(lines("meshtasticd.log", r"Force close previous TCP connection")))
    # S8 QueueStatus fill/drain: airtime stand-in 2.5 s per frame, 8 frames fast
    ctl(op="tx_delay", s=2.5)
    b8, t8 = nlines("bridge.log"), time.time()
    rc, ev = client("burst", "data", "8", "0.2", timeout=120)
    time.sleep(25)
    ctl(op="tx_delay", s=0)
    q = qs(b8)
    frees = [f for _, f in q]
    check("S8a", "free fell to 0 under the burst and came back to 4 (bridge logs every QueueStatus)",
          0 in frees and frees[-1] == 4 and frees.index(0) < len(frees) - 1, frees)
    sent8 = [e for e in ev if e["ev"] == "sent"]
    tx8 = fake_events("tx", t8)
    sent_ids, tx_ids = [e["id"] for e in sent8], [int(e["id"], 16) for e in tx8 if "id" in e]
    check("S8b", "no frame lost or doubled: each of the 8 burst packets reached the daemon once (by packet id)",
          oracles.burst_ids_once(sent_ids, tx_ids), {"sent": [f"0x{i:08x}" for i in sent_ids],
                                                     "tx": [f"0x{i:08x}" for i in tx_ids]})
    # S9 TX_RESULT mapping
    for status, code, name in ((3, 34, "RADIO_NOT_READY"), (4, 32, "RADIO_ERROR")):
        ctl(op="tx_status", v=status)
        b9 = nlines("bridge.log")
        client(f"txres{status}", "data", "1", "0")
        time.sleep(3)
        check(f"S9-{status}", f"TX_RESULT {name} -> QueueStatus res={code}, status named in the log", any(
            r_ == code for r_, _ in qs(b9)) and bool(lines("bridge.log", rf"TX_RESULT {name}", b9)),
              lines("bridge.log", r"TX_RESULT|QueueStatus", b9)[:3])
        mtd_log()
    ctl(op="tx_status", v=0)
    info("S9m", "meshtasticd side of the refusals", lines("meshtasticd.log", r"device refused")[-4:])
    # S10 unplug -> link closed -> READY -> SET + read-back -> gate open again
    b10, t10 = nlines("bridge.log"), time.time()
    m10 = nlines("meshtasticd.log")
    ctl(op="radio", state="UNPLUGGED")
    time.sleep(6)
    client("unplug-send", "data", "1", "0")  # meshtasticd may queue it; it must not reach the daemon now
    time.sleep(3)
    tx_down = list(fake_events("tx", t10))
    t_up = time.time()
    ctl(op="radio", state="READY")
    rdy = mtd_wait(r"Transparent radio: .* ready", 40, m10)
    time.sleep(3)
    check("S10a", "RADIO=UNPLUGGED: bridge closed the client link, meshtasticd saw it lost", bool(lines(
        "bridge.log", r"radio UNPLUGGED: closing the client link", b10)) and bool(lines(
        "meshtasticd.log", r"Transparent radio: lost", m10)), lines("bridge.log", r"UNPLUGGED|refused", b10)[:3])
    check("S10b", "no TX_PACKET while the radio was not READY", not tx_down, len(tx_down))
    sets10 = [x for x in fake_events("conf", t_up) if x["rx"].startswith("SET MODE")]
    check("S10c", "on READY: SET + read-back again, meshtasticd ready again", bool(sets10) and bool(rdy),
          ([x["rx"] for x in sets10[:1]], rdy[:1]))
    t10d = time.time()
    client("after-up", "send", "w3 up", "0", "1")
    time.sleep(4)
    check("S10d", "TX works again after the return", any(plain_text(e.get("plain", "")) == "w3 up 00"
                                                        for e in fake_events("tx", t10d)), len(fake_events("tx", t10d)))
    # S11 read-back mismatch: POWER reads 9 -> gate stays shut, nothing sent
    ctl(op="readback", override={"POWER": "9"})
    b11, m11 = nlines("bridge.log"), nlines("meshtasticd.log")
    ctl(op="radio", state="UNPLUGGED")
    time.sleep(4)
    ctl(op="radio", state="READY")
    time.sleep(8)
    t11s = time.time()
    client("mismatch-send", "data", "1", "0")
    time.sleep(4)
    mtd_log()
    check("S11a", "read-back POWER 9 != 10: bridge logs the difference and keeps free 0", bool(lines(
        "bridge.log", r"read-back .* differs in POWER", b11)) and all(f == 0 for _, f in qs(b11)), (
        lines("bridge.log", r"differs|refused|QueueStatus", b11)[:4]))
    check("S11b", "no TX_PACKET while the read-back differs", not fake_events("tx", t11s), len(fake_events("tx", t11s)))
    info("S11c", "meshtasticd side while the gate is shut", lines("meshtasticd.log", r"Transparent radio", m11)[-6:])
    ctl(op="readback", override={})
    ctl(op="radio", state="UNPLUGGED")
    time.sleep(4)
    ctl(op="radio", state="READY")
    rdy = mtd_wait(r"Transparent radio: .* ready", 40, nlines("meshtasticd.log"))
    t11e = time.time()
    client("recover-send", "send", "w3 rec", "0", "1")
    time.sleep(4)
    check("S11d", "read-back equal again: gate open, TX works", any(plain_text(e.get("plain", "")) == "w3 rec 00"
                                                                     for e in fake_events("tx", t11e)), rdy[:1])
    # S13 live preset change (plan T9): MEDIUM_FAST then back to LONG_FAST
    for preset, sf in (("MEDIUM_FAST", 9), ("LONG_FAST", 11)):
        t13, m13 = time.time(), nlines("meshtasticd.log")
        client(f"preset-{preset}", "setpreset", preset)
        rdy = mtd_wait(r"Transparent radio: .* ready", 40, m13)
        sets13 = [x["rx"] for x in fake_events("conf", t13) if x["rx"].startswith("SET MODE")]
        t13s = time.time()
        client(f"preset-{preset}-send", "send", f"w3 {preset.lower()}", "0", "1")
        time.sleep(4)
        txp = [e for e in fake_events("tx", t13s) if plain_text(e.get("plain", "")) == f"w3 {preset.lower()} 00"]
        check(f"S13-{preset}", f"preset {preset}: SET SF={sf} + read-back, ready, a text goes out on SF{sf}",
              bool(rdy) and any(f" SF={sf} " in x for x in sets13) and bool(txp) and txp[0]["state"]["SF"] == str(sf),
              (sets13[:1], [e["state"]["SF"] for e in txp], [e["channel"] for e in txp]))
    info("S12", "fake daemon counters", ctl(op="stats"))


try:
    main()
finally:
    mtd_log()
    subprocess.run([*PODMAN, "stop", "-t", "5", CTR], capture_output=True)
    subprocess.run([*PODMAN, "rm", "-f", CTR], capture_output=True)
    for p in procs:
        if p.poll() is None:
            p.terminate()
    for p in procs:
        try:
            p.wait(5)
        except subprocess.TimeoutExpired:
            p.kill()
    json.dump(checks, open(f"{PROOF}/checks.json", "w"), indent=1)
    n = {k: sum(1 for c in checks if c["result"] == k) for k in ("PASS", "FAIL", "INFO")}
    say(f"checks: {n}")

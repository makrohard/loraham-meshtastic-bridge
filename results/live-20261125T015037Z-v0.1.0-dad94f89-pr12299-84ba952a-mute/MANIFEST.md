# W3 LIVE MANIFEST — RUNSHEET-W3-LIVE-v3 c80b4740, GO 2026-11-25T01:5xZ (T7a only, T7b NO; bridge TX 10)
- bridge: v0.1.0, loraham_mt tree dad94f8969570d19d46cecbfe19bec2b04303b3a, protobufs b7fde64b
- image: localhost/mtd-pr12299:84ba952a id 69dc9bf409c7 (tar 43cbec3d)
- G2 before: 2.7.26.54e0d8d EU_868 LONG_FAST tx 10 node G2_NODE (G2_NODE)
- H before: no running keys; daemon@r4 stopped; box main 4078ef72 daemon 1.6.2 (BOX-MAIN-4078ef72 box check)
2026-11-25T01:50:37Z start
2026-11-25T01:50:39Z w3-start: 3.1 start daemon@r4 rc=0: 
2026-11-25T01:50:42Z w3-start: 3.1 GET STATUS: Traceback (most recent call last):
  File "<stdin>", line 2, in <module>
FileNotFoundError: [Errno 2] No such file or directory
2026-11-25T01:50:42Z w3-start: 3.1 GET RADIO: Traceback (most recent call last):
  File "<stdin>", line 2, in <module>
FileNotFoundError: [Errno 2] No such file or directory
2026-11-25T01:50:42Z w3-start: STOP: daemon r4 not READY
2026-11-25T01:51:00Z note: H daemon sockets measured at /tmp/lora{conf,f}-r4.sock (runsheet names /run/loraham; kit helper checks both) -> forward uses /tmp; daemon@r4 started 01:50:39Z (start grep empty, status: instance daemon@r4 running)
2026-11-25T01:51:00Z w3-start: 3.1 start daemon@r4 rc=0: 
2026-11-25T01:51:03Z w3-start: 3.1 GET STATUS: STATUS RADIO=READY TX=0 CAD=0 GETRSSI=0 TXRESULT=0 TXMODE=MANAGED TXQUEUE=1 TXQ=0 TXQDROP=0 TXQREJECT=0 TXQSTALE=0 TXQRESULTDROP=0 TXQDONE=0 TXQLAST=NONE TXQSEQ=0 CADWAIT=1500 CADIDLE=250 CADPOLL=50 CADTXAFTERTIMEOUT=0 CADMONITOR=0 CADRSSI=-90 RXREADY=1 HIGHPOWER=0 CHIPFAMILY=SX1262 OCP=100 USBWAIT=
2026-11-25T01:51:03Z w3-start: 3.1 GET RADIO: RADIO RADIO=READY MODE=LORA FREQ=869.525 SF=12 BW=125.0 CR=5 PREAMBLE=8 SYNC=0x12 CRC=1 LDRO=AUTO POWER=14
2026-11-25T01:51:04Z w3-start: 3.2 ssh forward up pid 2729027
2026-11-25T01:51:05Z w3-start: 3.3 bridge pid 2729080: 2026-11-25 02:51:04,592 INFO __main__: 0.1.0 listening on 127.0.0.1:24403 2026-11-25 02:51:04,595 INFO loraham_mt.daemon: daemon radio READY, chip family SX1262 
2026-11-25T01:51:05Z w3-start: 3.4 podman run rc=0 7c88150f72d5 image 69dc9bf409c7
2026-11-25T01:51:06Z w3-start: 3.4 API 24404 up after ~2 s; ver: S:B:37,2.8.3.84ba952,native,meshtastic/firmware
2026-11-25T01:56:36Z note: bridge pid = 2729082 (2729080 was its waiting parent subshell, ended); bridge code: loraham_mt tree dad94f8969570d19d46cecbfe19bec2b04303b3a (checked with git rev-parse)
2026-11-25T01:56:51Z w3: 3.5 setpre rc=0: {"ev": "set", "key": "tx_power", "value": 10, "t": 1795571807.966} {"ev": "rx", "fr": 855638017, "to": 855638017, "id": 3954374523, "port": "ROUTING_APP", "text": null, "snr": null, "rssi": null, "hop_limit": 3, "hop_start": null, "relay": null, "rou
2026-11-25T01:56:53Z w3: 3.5 self-reboot: Portduino starts 2, Rebooting 1
2026-11-25T01:56:59Z w3: 3.5 info: {"ev": "lora", "region": 0, "preset": 0, "tx_power": 10, "channel_num": 0, "transparent_mode": null, "role": "CLIENT_MUTE", "t": 1795571819.207}
2026-11-25T01:56:59Z w3: 3.5 bridge: new-client lines 1; SET lines 0; TX lines 0
2026-11-25T01:57:26Z w3: 3.6 setregion rc=0
2026-11-25T01:57:30Z w3: 3.6 info: {"ev": "me", "num": 3518428945, "id": "!d1b6f711", "t": 1795571849.857} {"ev": "lora", "region": 3, "preset": 0, "tx_power": 10, "channel_num": 0, "transparent_mode": null, "role": "CLIENT_MUTE", "t": 1795571849.857} 
2026-11-25T01:57:30Z w3: T1: undecodable 0; ready 1; bridge: 2026-11-25 02:57:22,881 INFO loraham_mt.node: applied and read back: SET MODE=LORA FREQ=869.525 SF=11 BW=250 CR=5 SYNC=0x2B PREAMBLE=16 CRC=1 LDRO=AUTO POWER=10; GET RADIO: RADIO RADIO=READY MODE=LORA FREQ=869.525 SF=11 BW=250.0 CR=5 PREAMBLE=16 SYNC=0x2B CRC=1 LDRO=AUTO POWER=10
2026-11-25T01:58:06Z w3: T2 send rc=0: 2 sent
2026-11-25T01:58:28Z w3: T2 G2 heard: 2 of 2 from !d1b6f711; bridge TX_RESULT OK 3
2026-11-25T01:58:41Z w3: T3 G2 sent: {"ev": "sent", "id": 589762967, "to": "^all", "text": "w3 live g2 t3 015838", "t": "01:58:40Z"}
2026-11-25T01:59:09Z w3: T3 meshtasticd rx: 
2026-11-25T01:59:09Z w3: T3 bridge RX line: 2026-11-25 02:58:05,921 INFO loraham_mt.node: RX 0xeedf1937 from 0xd1b6f711 to 0xffffffff 35 B rssi -52.0 snr 3.0
2026-11-25T01:59:59Z w3: T3 retry G2 sent (client held 20 s): {"ev": "sent", "id": 2253845903, "to": "^all", "text": "w3 live g2 t3b 015937", "t": "01:59:38Z"}
2026-11-25T02:00:13Z w3: T3 retry meshtasticd rx: 
2026-11-25T02:00:13Z w3: T3 retry bridge RX: 2026-11-25 02:58:05,921 INFO loraham_mt.node: RX 0xeedf1937 from 0xd1b6f711 to 0xffffffff 35 B rssi -52.0 snr 3.0
2026-11-25T02:01:06Z w3: T3 finding: daemon r4 log 'RX read error: -7, packet dropped' at 01:58:41.321Z + 01:59:39.787Z (= the 2 G2 texts; -7 = CRC mismatch); STATS RX=2 RXDROPS=2; G2 rebroadcasts (35 B) of mtd frames RX OK
2026-11-25T02:01:33Z w3: T3c G2 short text sent: {"ev": "sent", "id": 3628918940, "to": "^all", "text": "t3c", "t": "02:01:18Z"}
2026-11-25T02:01:47Z w3: T3c meshtasticd rx: {"ev": "rx", "fr": G2_NODE, "to": 4294967295, "id": 3628918940, "port": "TEXT_MESSAGE_APP", "text": "t3c", "snr": 3.0, "rssi": -54, "hop_limit": 3, "hop_start": 3, "relay": 216, "routing": null, "request_id": null, "t": 1795572079.622}
2026-11-23T22:42:32.546Z [868] RX read error: -7, packet dropped, drops=1
2026-11-25T01:58:41.321Z [868] RX read error: -7, packet dropped, drops=1
2026-11-25T01:59:39.787Z [868] RX read error: -7, packet dropped, drops=2
2026-11-25T02:02:55Z w3: T4a mtd->G2 DM: G2 rx ; ack at mtd: {"ev": "ack", "from": "!d1b6f711", "reason": "PKI_SEND_FAIL_PUBLIC_KEY", "request_id": 3458123482, "t": "02:02:15Z"}
2026-11-25T02:04:01Z w3: T4b G2->mtd DM: mtd rx ; ack at G2: {"ev": "ack", "from": "!G2_NODE", "reason": "MAX_RETRANSMIT", "request_id": 3066472308, "t": "02:03:30Z"}
2026-11-25T02:03:10.599Z [868] RX read error: -7, packet dropped, drops=3
2026-11-25T02:03:17.306Z [868] RX read error: -7, packet dropped, drops=4
2026-11-25T02:03:24.738Z [868] RX read error: -7, packet dropped, drops=5
2026-11-25T02:04:55Z w3: T6 data rc=0
2026-11-25T02:05:40Z w3: T6: TX_RESULT lines 8; free sequence: free=3/4 free=2/4 free=3/4 free=2/4 free=1/4 free=2/4 free=1/4 free=0/4 free=1/4 free=0/4 free=1/4 free=0/4 free=1/4 free=2/4 free=3/4 free=4/4 ; res32 0; G2 heard PRIVATE_APP 8
2026-11-25T02:05:57Z w3: T7a daemon@r4 stop rc=0: Next:   lhpc status daemon 
2026-11-25T02:06:19Z w3: T7a daemon@r4 start rc=0:   lhpc logs daemon   lhpc stack stop daemon@r4 
2026-11-25T02:06:31Z w3: T7a bridge: 3 closed, 0 reconnect, applied+read back 1; mtd: lost 6 ready 1; ssh fwd alive y
2026-11-25T02:07:20Z w3: T7a text after: G2 heard 1 of 1
2026-11-25T02:07:39Z w3: T9 mtd setpreset MEDIUM_FAST rc=0
2026-11-25T02:07:39Z w3: T9 bridge: .node: applied and read back: SET MODE=LORA FREQ=869.525 SF=9 BW=250 CR=5 SYNC=0x2B PREAMBLE=16 CRC=1 LDRO=AUTO POWER=10
2026-11-25T02:07:41Z w3: T9 G2 set MEDIUM_FAST rc=0
2026-11-25T02:08:09Z w3: T9 G2 read: lora.modem_preset: 4 lora.tx_power: 10 lora.region: 3 
2026-11-25T02:08:09Z w3: T9 GET RADIO: RADIO RADIO=READY MODE=LORA FREQ=869.525 SF=9 BW=250.0 CR=5 PREAMBLE=16 SYNC=0x2B CRC=1 LDRO=AUTO POWER=10
2026-11-25T02:09:10Z w3: T9 mtd->G2 SF9: G2 heard 1 "snr": 10.5, "rssi": -15
2026-11-25T02:10:01Z w3: T9 G2->mtd SF9: short rx 1 "snr": 9.75, "rssi": -51; long rx 1
2026-11-25T02:10:21Z w3: T9 back mtd LONG_FAST rc=0
2026-11-25T02:10:21Z w3: T9 back bridge: .node: applied and read back: SET MODE=LORA FREQ=869.525 SF=11 BW=250 CR=5 SYNC=0x2B PREAMBLE=16 CRC=1 LDRO=AUTO POWER=10
2026-11-25T02:10:23Z w3: T9 back G2 LONG_FAST rc=0
2026-11-25T02:10:51Z w3: G2 after: "firmwareVersion": "2.7.26.54e0d8d" "modemPreset": "LONG_FAST" "myNodeNum": G2_NODE "region": "EU_868" "txPower": 10 
2026-11-25T02:10:51Z w3: GET RADIO end: RADIO RADIO=READY MODE=LORA FREQ=869.525 SF=11 BW=250.0 CR=5 PREAMBLE=16 SYNC=0x2B CRC=1 LDRO=AUTO POWER=10
2026-11-25T02:11:33Z w3-restore: 6.1 container removed (1694 log lines; undecodable total 0)
2026-11-25T02:11:35Z w3-restore: 6.1 bridge stopped: gone
2026-11-25T02:11:37Z w3-restore: 6.2 ssh forward: gone; H ssh conns now: 1 (incl. this probe)
2026-11-25T02:11:41Z w3-restore: 6.3 daemon@r4 stop:  loraham-daemon stopped [service] band - tx disabled src binary, current 
2026-11-25T02:11:41Z w3-restore: 6.3 h-after running keys: [] (before: [])
2026-11-25T02:11:41Z w3-restore: 6.5 PineDio CH341: 3 x 1a86:5512 (before 3)
2026-11-25T02:11:41Z w3-restore: 6.1 bridge wt removed, prefs/scratch deleted
2026-11-25T02:12:00Z end; restore done (h-after = h-before, G2 = record, PineDio enumerated)
- scrubbed for publishing: local paths, host name and e-mail addresses replaced (tools/w3/scrub.py)

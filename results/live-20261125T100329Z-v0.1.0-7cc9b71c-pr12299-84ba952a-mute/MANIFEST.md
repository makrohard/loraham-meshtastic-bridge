# W3 FINAL MANIFEST — PLAN-W3-CRC7-DISCRIM-v2 v2.6 18f4b5cf + RUNSHEET-W3-LIVE-v3 c80b4740 (r4 -> r5), TX GO 11-25 ~10:1xZ
- bridge: v0.1.0, loraham_mt tree 7cc9b71c5336e0e8c24a6b5277c208940eb3d7b8 (git archive), protobufs b7fde64b (archive), 29 pb2 modules generated
- image: localhost/mtd-pr12299:84ba952a id 69dc9bf409c7
2026-11-25T10:03:43Z pre: DISK-STOP absent; lab lock holders []
2026-11-25T10:03:43Z pre: H running [] daemon loraham_daemon 1.7.1; r5 = 
2026-11-25T10:04:00Z pre: H r5 = meshstick-1262 868 serial=<r5 serial> (kit r9 HG GET HW row; as found STOPPED = C1 proof target: daemon@r5 stopped); no other r5 stack running
- G2 before: 2.7.26.54e0d8d EU_868 LONG_FAST tx 10 node G2_NODE (G2_NODE) (= W3 v3 record)
2026-11-25T10:04:13Z w3-start: 3.1 start daemon@r5 rc=0: 
2026-11-25T10:04:16Z w3-start: 3.1 GET STATUS: STATUS RADIO=READY TX=0 CAD=0 GETRSSI=0 TXRESULT=0 TXMODE=MANAGED TXQUEUE=1 TXQ=0 TXQDROP=0 TXQREJECT=0 TXQSTALE=0 TXQRESULTDROP=0 TXQDONE=0 TXQLAST=NONE TXQSEQ=0 CADWAIT=1500 CADIDLE=250 CADPOLL=50 CADTXAFTERTIMEOUT=0 CADMONITOR=0 CADRSSI=-90 RXREADY=1 HIGHPOWER=0 CHIPFAMILY=SX1262 OCP=100 USBWAIT=
2026-11-25T10:04:16Z w3-start: 3.1 GET RADIO: RADIO RADIO=READY MODE=LORA FREQ=869.525 SF=12 BW=125.0 CR=5 PREAMBLE=8 SYNC=0x12 CRC=1 LDRO=AUTO POWER=14
2026-11-25T10:04:17Z w3-start: 3.2 ssh forward up pid 3279241
2026-11-25T10:04:18Z w3-start: 3.3 bridge pid 3279266: 2026-11-25 11:04:17,480 INFO __main__: 0.1.0 listening on 127.0.0.1:24403 2026-11-25 11:04:17,481 INFO loraham_mt.daemon: daemon radio READY, chip family SX1262 
2026-11-25T10:04:18Z w3-start: 3.4 podman run rc=0 3eb4515105fe image 69dc9bf409c7
2026-11-25T10:04:18Z w3-start: 3.4 API 24404 up after ~2 s; ver: S:B:37,2.8.3.84ba952,native,meshtastic/firmware
2026-11-25T10:07:54Z w3: 3.5 setpre rc=0: {"ev": "me", "num": 855638017, "id": "!33000001", "t": 1795601268.898} {"ev": "set", "key": "role", "value": "CLIENT_MUTE", "t": 1795601268.898} {"ev": "rx", "fr": 855638017, "to": 4294967295, "id": 3921401711, "port": "TELEMETRY_APP", "text": null, "snr": null, "rssi": null, "hop_limit": 3, "hop_st
2026-11-25T10:07:56Z w3: 3.5 self-reboot: Portduino starts 2, Rebooting 1
2026-11-25T10:08:01Z w3: 3.5 info: {"ev": "lora", "region": 0, "preset": 0, "tx_power": 10, "channel_num": 0, "transparent_mode": null, "role": "CLIENT_MUTE", "t": 1795601281.147}
2026-11-25T10:08:01Z w3: 3.5 bridge: new-client lines 1; SET lines 0; TX lines 0
2026-11-25T10:08:14Z w3: 3.6 setregion rc=0
2026-11-25T10:08:21Z w3: 3.6 info: {"ev": "me", "num": 2802770832, "id": "!a70ee390", "t": 1795601300.891} {"ev": "lora", "region": 3, "preset": 0, "tx_power": 10, "channel_num": 0, "transparent_mode": null, "role": "CLIENT_MUTE", "t": 1795601300.891} 
2026-11-25T10:08:21Z w3: T1: undecodable 0; ready 1; bridge: 2026-11-25 11:08:11,037 INFO loraham_mt.node: applied and read back: SET MODE=LORA FREQ=869.525 SF=11 BW=250 CR=5 SYNC=0x2B PREAMBLE=16 CRC=1 LDRO=AUTO POWER=10
2026-11-25T10:08:21Z w3: T1 GET RADIO: RADIO RADIO=READY MODE=LORA FREQ=869.525 SF=11 BW=250.0 CR=5 PREAMBLE=16 SYNC=0x2B CRC=1 LDRO=AUTO POWER=10
2026-11-25T10:08:53Z w3: T2 send rc=0: 2 sent
2026-11-25T10:09:19Z w3: T2 G2 heard: 2 of 2 from "from": "!a70ee390" ; bridge TX_RESULT OK 3
2026-11-25T10:09:46Z w3: T3 G2 sent: {"ev": "sent", "id": 2217908711, "to": "^all", "text": "w3 final g2 t3 100943", "t": "10:09:45Z"}
2026-11-25T10:13:57Z w3: T3 mtd rx: 1 ("snr": 6.75, "rssi": -46); L1 mtd rx 10/10; G2 L1 sent 10
2026-11-25T10:13:57Z w3: T3/L1 STATS before: RX=3 RXDROPS=0  after: RX=14 RXDROPS=0 
2026-11-25T10:14:07Z w3: L1 daemon -7 lines since 10:04Z: 0
2026-11-25T10:16:38Z w3: T4a mtd->G2 DM: G2 rx 0 (pki ); ack at mtd: {"ev": "ack", "from": "!a70ee390", "reason": "PKI_SEND_FAIL_PUBLIC_KEY", "request_id": 3700649444, "t": "10:14:54Z"}
2026-11-25T10:17:09Z w3: T4 key: G2 sent its NodeInfo (wantResponse) to !a70ee390: {"ev": "nodeinfo-sent", "from": "!G2_NODE", "to": "!a70ee390", "pk": true, "id": 209717417, "t": "10:17:04Z"}
2026-11-25T10:19:37Z w3: T4a (after G2 NodeInfo 10:17:04Z) mtd->G2 DM: G2 rx 1 (pki "pki": true); ack at mtd: 
2026-11-25T10:19:48Z w3: T4a ACK: G2 ROUTING_APP errorReason NONE to mtd, request_id 3042221197 = sent id 3042221197 (bridge RX 11:17:55 29 B from G2_NODE); mt.py onResponse callback did not fire (ack-wait false) -> ACK taken from the received routing packet
2026-11-25T10:21:51Z w3: T4b G2->mtd DM: mtd rx 1; ack at G2:  | G2 routing rx for 689392803: "routing": "NONE"
2026-11-25T10:22:17Z w3: T6 data rc=0
2026-11-25T10:23:07Z w3: T6: TX_RESULT lines 8; free sequence: free=3/4 free=2/4 free=3/4 free=2/4 free=1/4 free=2/4 free=1/4 free=2/4 free=1/4 free=0/4 free=1/4 free=0/4 free=1/4 free=2/4 free=3/4 free=4/4 ; res32 0; G2 heard PRIVATE_APP 8
2026-11-25T10:23:22Z w3: T7a daemon@r5 stop rc=0: Next:   lhpc status daemon 
2026-11-25T10:23:44Z w3: T7a daemon@r5 start rc=0
2026-11-25T10:23:59Z w3: T7a bridge: 3 closed, 0 reconnect, applied+read back 1; mtd: lost 6 ready 1; ssh fwd alive y
2026-11-25T10:24:46Z w3: T7a text after: G2 heard 1 of 1
2026-11-25T10:25:02Z w3: T9 mtd setpreset MEDIUM_FAST rc=0
2026-11-25T10:25:07Z w3: T9 bridge: loraham_mt.node: applied and read back: SET MODE=LORA FREQ=869.525 SF=9 BW=250 CR=5 SYNC=0x2B PREAMBLE=16 CRC=1 LDRO=AUTO POWER=10
2026-11-25T10:25:09Z w3: T9 G2 set MEDIUM_FAST rc=0
2026-11-25T10:25:32Z w3: T9 G2 read: lora.modem_preset: 0 lora.tx_power: 10 lora.region: 3 
2026-11-25T10:25:32Z w3: T9 GET RADIO: RADIO RADIO=READY MODE=LORA FREQ=869.525 SF=9 BW=250.0 CR=5 PREAMBLE=16 SYNC=0x2B CRC=1 LDRO=AUTO POWER=10
2026-11-25T10:25:51Z w3: T9 note: first G2 set via mt.py was a no-op (mt.py has no setpreset; G2 read preset 0); redone with the meshtastic CLI as in W3 v3
2026-11-25T10:25:53Z w3: T9 G2 set MEDIUM_FAST rc=0: Connected to radio Set lora.modem_preset to MEDIUM_FAST Writing modified preferences to device Writing lora configuratio
2026-11-25T10:26:21Z w3: T9 G2 read: lora.modem_preset: 4 lora.tx_power: 10 lora.region: 3 
2026-11-25T10:27:20Z w3: T9 mtd->G2 SF9: G2 heard 1 "snr": 11.0, "rssi": -13
2026-11-25T10:28:06Z w3: T9 G2->mtd SF9: mtd rx 1 "snr": 10.75, "rssi": -46
2026-11-25T10:28:23Z w3: T9 back mtd LONG_FAST rc=0
2026-11-25T10:28:28Z w3: T9 back bridge: loraham_mt.node: applied and read back: SET MODE=LORA FREQ=869.525 SF=11 BW=250 CR=5 SYNC=0x2B PREAMBLE=16 CRC=1 LDRO=AUTO POWER=10
2026-11-25T10:28:31Z w3: T9 back G2 LONG_FAST rc=0
2026-11-25T10:28:58Z w3: G2 after: "firmwareVersion": "2.7.26.54e0d8d" "modemPreset": "LONG_FAST" "myNodeNum": G2_NODE "region": "EU_868" "txPower": 10 
2026-11-25T10:28:59Z w3: GET RADIO end: RADIO RADIO=READY MODE=LORA FREQ=869.525 SF=11 BW=250.0 CR=5 PREAMBLE=16 SYNC=0x2B CRC=1 LDRO=AUTO POWER=10
2026-11-25T10:29:12Z w3: T5: daemon r5 TX frames since 10:04Z: 16 | RX frames: 29 from 0xa70ee390 16 ; mtd 'Sent via transparent radio' lines 16; bridge TX lines 16; undecodable 0
2026-11-25T10:29:40Z w3-restore: 6.1 container removed (2056 log lines; undecodable total 0)
2026-11-25T10:29:42Z w3-restore: 6.1 bridge stopped: (pgrep -f self-match, false STILL-RUNNING; ps check below)
2026-11-25T10:29:43Z w3-restore: 6.2 ssh forward: gone; H ssh conns now: 1 (incl. this probe)
2026-11-25T10:29:45Z w3-restore: 6.3 daemon@r5 stop: Next:   lhpc status daemon 
2026-11-25T10:29:46Z w3-restore: 6.3 h-after running keys: [] (before: []) = C1 proof (r5 idle as found -> daemon@r5 stopped)
2026-11-25T10:29:46Z w3-restore: 6.5 Meshstick r5: 0 3  (by-id <r5 serial> / CH341 count)
2026-11-25T10:29:46Z w3-restore: 6.1 prefs/scratch deleted; G2 after = record (2.7.26 EU_868 LONG_FAST tx 10 node G2_NODE)
2026-11-25T10:29:46Z end; restore done
2026-11-25T10:30:03Z w3-restore: 6.1 bridge re-check with ps: no loraham_mt process, port 24403 not listening, container w3live absent -> gone
2026-11-25T10:30:26Z w3-restore: 6.5 H CH341 1a86:5512 x3 (= before: r3/r4/r5 sticks; the Meshstick has no /dev/serial/by-id entry, the earlier 0 is that, not a loss)
- scrubbed for publishing: local paths, host name and e-mail addresses replaced (tools/w3/scrub.py)

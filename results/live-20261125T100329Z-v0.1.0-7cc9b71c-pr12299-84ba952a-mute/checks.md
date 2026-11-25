# W3 LIVE checks at loraham_mt tree 7cc9b71c, radio r5 (2026-11-25 10:03-10:31Z; TX GO ~10:1xZ, PLAN-W3-CRC7-DISCRIM-v2 v2.6 18f4b5cf, RUNSHEET-W3-LIVE-v3 c80b4740 with r4 -> r5)
Evidence: this folder (MANIFEST.md, bridge.log, meshtasticd.log, client-*/g2-* jsonl, h-*, daemon-radio-*, T5-and-frames.txt, SHA256SUMS).
- Bridge v0.1.0, loraham_mt tree **7cc9b71c** checked (git archive, protobufs b7fde64b); image 84ba952a (69dc9bf409c7); box H daemon 1.7.1;
  receiver/transmitter H r5 Meshstick (meshstick-1262, TCXO), as found idle (C1: proof = daemon@r5 stopped after). G2 2.7.26 EU_868 LONG_FAST tx 10.
- Power: bridge --max-power 10, daemon GET RADIO POWER=10 at T1, after T7a, T9 and the end; G2 tx 10 as-is; nothing raised.

| T | result | evidence |
|---|---|---|
| T1 | **PASS** | 0 undecodable; "Transparent radio ... ready" 1; bridge + daemon read back LONG_FAST SF11 BW250 CR5 SYNC 0x2B PRE 16 POWER 10 |
| T2 | **PASS** | G2 heard 2/2 from mtd !a70ee390; TX_RESULT OK |
| T3 | **PASS** | G2 text -> mtd rx 1, snr 6.75 / rssi -46 (daemon values via the bridge) |
| L1 (CRC7) | 10/10 decoded, **0 x -7**, STATS RX 3->14, RXDROPS 0->0 | 10 x 70-71 B frames, median SNR **6.25**, median RSSI -46 (r4 in W3 v3: -52, CRC -7 on > 35 B) |
| T4 | **PASS** | first try PKI_SEND_FAIL_PUBLIC_KEY (mtd had no G2 key; the G2 already held mtd's from its own NodeInfo) -> G2 sent its NodeInfo to mtd (wantResponse) 10:17:04Z (plan N2, < 5 min) -> T4a mtd->G2 DM rx (pki true), ACK = G2 ROUTING_APP NONE request_id 3042221197 at mtd (mt.py onResponse did not fire; ACK from the received routing packet); T4b G2->mtd DM rx 1, ACK routing NONE at the G2 |
| T5 | **PASS** | 16 daemon r5 TX frames, all from 0xa70ee390 (header bytes 4-7) = 16 bridge TX = 16 mtd "Sent via transparent radio"; the bridge's own node never on air |
| T6 | **PASS** | 8 TX_RESULT, free 3..0..4/4, res32 0, G2 heard 8 PRIVATE_APP |
| T7a | **PASS** | daemon@r5 stop 20 s start: bridge closed 3, applied + read back again (SF11 POWER 10), mtd lost -> ready, ssh forward alive, text after heard 1/1 |
| T7b | NOT RUN (out of this run's scope) | stated limit "USB unplug path proven dry only (S10a-d)" |
| T9 | **PASS** | MEDIUM_FAST: bridge SF9 read back, G2 preset 4 (set via the meshtastic CLI; a first mt.py call was a no-op, recorded), SF9 text each way (G2 snr 11.0, mtd snr 10.75); back LONG_FAST SF11; G2 after = record |
| T10-refusal | not run (as v3) | - |
- **W3 verdict: PASS at r5** (T1-T6, T7a, T9 all PASS; T7b stated limit).
- **CRC7 verdict per the fixed rule: INCONCLUSIVE (record-only)** — L1 10/10 with 0 x -7 at r5, but median SNR 6.25 is below the rule's >= 7 for
  "R4 RECEIVER LIMIT" (and above the 4-6 band named as inconclusive). The -7 seen on r4 at > 35 B did not occur on r5 at 70 B. r5 distance to the
  G2: as found, not moved (not measured).
- Restore: container removed (undecodable total 0), bridge gone (ps), ssh forward gone (H ssh 1 = the probe), daemon@r5 stopped, H running []
  = before, CH341 x3 as before; G2 = record; scratch deleted.

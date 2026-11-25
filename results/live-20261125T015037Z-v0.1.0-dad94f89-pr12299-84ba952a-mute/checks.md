# W3 LIVE checks (RUNSHEET-W3-LIVE-v3 c80b4740; bridge v0.1.0, loraham_mt tree dad94f8969570d19d46cecbfe19bec2b04303b3a; image 84ba952a 69dc9bf409c7)
| T | result | evidence |
|---|---|---|
| T1 handshake + gate | PASS | 0 undecodable (meshtasticd.log); "127.0.0.1:24403 ready"; bridge applied+read back SET ... SF=11 BW=250 ... POWER=10; GET RADIO POWER=10 FREQ=869.525 SF=11 BW=250.0 (daemon-radio-1.txt) |
| T2 bcast mtd -> G2 | PASS | g2-t2-listen.jsonl 2/2 from !d1b6f711; bridge TX_RESULT OK + QueueStatus res=0 |
| T3 bcast G2 -> mtd | FAIL (short frames only) | 25 B "t3c" RX at mtd rssi -54 snr 3.0 = daemon values (client-t3c-listen.jsonl); the 2 longer texts (~45 B) dropped by the daemon "RX read error: -7" (CRC mismatch) 01:58:41Z, 01:59:39Z (h-r4-rflog.txt) |
| T4 DM + ACK both ways | FAIL | mtd->G2: PKI_SEND_FAIL_PUBLIC_KEY (G2 NodeInfo never decoded at r4); G2->mtd: MAX_RETRANSMIT, 3 CRC drops 02:03:10/17/24Z |
| T5 bridge node never on air | PASS | 13 daemon TX frames, all from 0xd1b6f711, 0 from 0x4C484D54 (T5-and-frames.txt); G2 --nodes: no 0x4C484D54. Stated limit: no independent RX radio |
| T6 burst -> queue full | PASS | free 3,2,..,0,..,4; 8 TX_RESULT; G2 heard 8 PRIVATE_APP; res32 0 (bridge-t6.txt) |
| T7a radio return | PASS | daemon@r4 stop 02:05:57Z / start 02:06:19Z: bridge CONF/DATA closed -> READY -> applied+read back; mtd lost -> connected -> ready; ssh forward survived; text after heard by G2 (g2-t7a-listen.jsonl) |
| T7b replug | NOT RUN (out of this run's scope) | stated limit: USB unplug path proven dry only (S10a-d) |
| T9 preset change | PASS | SF=9 applied+read back; mtd->G2 text (snr 10.5); G2->mtd short + 50 B long text RX (snr 9.75/7.5), G2 98 B NodeInfo RX at SF9; back SF=11; G2 read back = record (g2-info-after.txt) |
| T10-refusal | not run (runsheet) | - |
Mechanism data (per frame, T5-and-frames.txt): all RX at SF11/BW250 snr 3.0-4.25 (rssi -52..-54); at SF9/BW250 snr 7.5-9.75. 6 CRC drops (-7), all G2-originated frames at SF11, the daemon logs no length/rssi/snr/freq error for a dropped frame. RX OK at SF11 only up to 35 B. TX count: daemon 13 = meshtasticd "Sent via transparent radio" 13 (+ G2 own TX not counted). Power: set 10 everywhere, never raised; daemon boot value 14 (default, not set by us) replaced by the bridge SET POWER=10.

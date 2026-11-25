# Measured results

One folder per proof run: `results/<kind>-<UTC start>-v<version>-<loraham_mt tree>-<meshtasticd image>/`, where
`kind` is `dry` (offline: a fake LoRaHAM daemon on loopback, no radio, no RF) or `live` (a LoRaHAM daemon radio on
air, with a Meshtastic device as the peer).

| file | content |
|---|---|
| `MANIFEST.md` | what ran: bridge commit, protobufs commit, meshtasticd image id and `--version`, daemon version and radio, the commands, ports, start and end (UTC) |
| `config.yaml` | the meshtasticd config of the run |
| `checks.json` | one entry per check: `id`, `what`, `result` (`PASS`, `FAIL` or `INFO`) and the log lines that are its evidence |
| `run.out` | the run's console, one line per check |
| `bridge.log` | the bridge at `INFO`: every `QueueStatus`, TX and RX frame, set and read-back |
| `meshtasticd.log` | meshtasticd at `debug` |
| `daemon.log` / `fake-daemon.jsonl` | the daemon side: every `SET`, `GET RADIO` and frame (live: the daemon's log; dry: the fake's record, TX decrypted with the channel key) |
| `client-*.jsonl` | each meshtasticd API client step (info, set, send, listen) |
| `SHA256SUMS` | sha256 of every other file in the folder |

Check a folder: `cd results/<run> && sha256sum -c SHA256SUMS`.
The bridge code of a run is named by version and by the git tree hash of `loraham_mt/` (first 8 hex in the folder
name, in full in `MANIFEST.md`); compare it with `git rev-parse HEAD:loraham_mt`.

A `FAIL` stays in `checks.json` as measured, also when its cause is outside the bridge.

## Runs

| run | bridge | meshtasticd | result |
|---|---|---|---|
| [dry-20261125T042545Z-v0.1.0-7cc9b71c-pr12299-84ba952a-mute](dry-20261125T042545Z-v0.1.0-7cc9b71c-pr12299-84ba952a-mute/) | v0.1.0 7cc9b71c | PR #12299 head 84ba952a | 32 PASS, 0 FAIL, 11 INFO |
| [dry-20261125T042855Z-v0.1.0-7cc9b71c-pr12299-f5-54f49c9-mute](dry-20261125T042855Z-v0.1.0-7cc9b71c-pr12299-f5-54f49c9-mute/) | v0.1.0 7cc9b71c | 84ba952a + F5 patch 54f49c9 | 32 PASS, 0 FAIL, 11 INFO |
| [live-20261125T100329Z-v0.1.0-7cc9b71c-pr12299-84ba952a-mute](live-20261125T100329Z-v0.1.0-7cc9b71c-pr12299-84ba952a-mute/) | v0.1.0 7cc9b71c | PR #12299 head 84ba952a | T1-T6 T7a T9 PASS, T7b not run |
| [live-20261125T015037Z-v0.1.0-dad94f89-pr12299-84ba952a-mute](live-20261125T015037Z-v0.1.0-dad94f89-pr12299-84ba952a-mute/) | earlier tree dad94f89 | PR #12299 head 84ba952a | T1 T2 T5 T6 T7a T9 PASS, T3 T4 FAIL, T7b not run |

All runs use role CLIENT_MUTE and the live order (role and `tx_power` first and read back, then the region).

Both live runs (`checks.md` in each folder): meshtasticd and the bridge on a PC, the LoRaHAM daemon on an SX1262 at
868 MHz, a Meshtastic device (firmware 2.7.26) as the peer, EU_868 LONG_FAST, tx_power 10.

**The live run at this tree** (`live-20261125T100329Z`, daemon 1.7.1, radio r5: a Meshstick with a TCXO) passes
T1 to T6, T7a and T9. Ten 70-71 B frames from the Meshtastic device at SF11 all reached the bridge with no CRC error
(median SNR 6.25, RSSI -46). T4 needed the device's NodeInfo at meshtasticd first (the first DM ended
`PKI_SEND_FAIL_PUBLIC_KEY`, meshtasticd had no key for the device yet); after it, the DM and its ACK went both ways.

**The earlier live run** (`live-20261125T015037Z`) ran an **earlier tree** of the bridge code (`loraham_mt` tree
dad94f89, before the apply, TX-result and CRC read-back fixes), daemon 1.6.2, radio r4 (PineDio USB).
**T3 and T4 FAIL there, most likely a limit of that radio:** frames from the Meshtastic device longer than about
35 B at SF11 arrived at the PineDio with a CRC error (the daemon reports `RX read error: -7`) and never reached the
bridge (6 drops, `T5-and-frames.txt`); 25 B and 35 B frames got through (SNR 3.0 to 4.25), and at SF9 (T9) 50 B and
98 B frames got through. On r5 the same frame sizes got through (above). The two radios also differ in SNR, so the
run on r5 does not prove the cause: most likely the PineDio's receiver at SF11, not a daemon or bridge defect.

Stated limits of both live runs: T5 has no independent receiver; T7b (USB replug) was not run, the unplug path is
proven by the dry run only.
Left out of the published copies: the device's full `--info` (it lists other stations' nodes heard on air, with
names and positions); its own values are in `MANIFEST.md` (G2 before/after). In the `h-r4-rflog.txt` /
`h-r5-rflog.txt` RF logs each frame keeps its 16 B header as fields, not its payload (a NodeInfo on the default
channel key holds the owner's name and MAC). The device's owner name, public key and node number (`G2_NODE`) and the
radio's USB serial are replaced.

# loraham-meshtastic-bridge

A transparent-mode Meshtastic node on the LoRaHAM daemon's radio. meshtasticd with
`Lora: Module: transparent` (meshtastic/firmware PR #12299) connects to it as it would to a node
running `LoRaConfig.transparent_mode`; the bridge puts the frames on any radio the daemon drives
(USB sticks included) instead of a chip on SPI. Routing, encryption, airtime and relay timing stay
in meshtasticd. Nothing of the bridge's own goes on air.

## Install

```sh
git clone <this repo> && cd loraham-meshtastic-bridge
python3 -m venv .venv && .venv/bin/pip install .
```

Needs a meshtasticd with the transparent module: meshtastic/firmware `develop` at or after `0e5bebdd` (#12299).
The protobuf code in `loraham_mt/pb` is committed; see [Tests](#tests) for regenerating it.

## Usage

```sh
.venv/bin/loraham-meshtastic-bridge --listen 127.0.0.1:4403 \
    --conf-socket /run/loraham/loraconf868.sock --data-socket /run/loraham/lora868f.sock --max-power 10
```

| option | default | meaning |
|---|---|---|
| `--listen` | `127.0.0.1:4403` | loopback `host:port` meshtasticd connects to; any other address is refused (the link carries the node's admin) |
| `--conf-socket` | `/run/loraham/loraconf868.sock` | the daemon's CONF socket (`SET`, `GET RADIO`, `RADIO=` events) |
| `--data-socket` | `/run/loraham/lora868f.sock` | the daemon's framed DATA socket (`TX_PACKET`, `TX_RESULT`, received frames) |
| `--max-power` | `10` | `tx_power` ceiling in dBm, 1 to 17 |
| `--node-num` | `0x4C484D54` | the bridge's own node number, seen only by meshtasticd, never on air |
| `--log-level` | `INFO` | `INFO` logs every `QueueStatus`, TX and RX frame |

meshtasticd's config:

```yaml
Lora:
  Module: transparent
  TransparentDevice: "127.0.0.1:4403"
```

The default `--listen` port 4403 is also meshtasticd's default API port (`APIPort`), and both run on one host: give
one of them another port, as LoRaHAM Pi Control does (it passes `--listen` for each radio).

**Launch requirement:** start meshtasticd by its absolute path (`/usr/bin/meshtasticd`). A device-config write
(role, for example) makes it reboot itself by re-executing its `argv[0]`, and a relative name fails there.

A new client connection replaces an older one: the bridge serves the **newest client** and closes the previous one,
as the device's API server does. Order for a new node: role and `tx_power`, read back, then the region (with region
`UNSET` nothing is sent to the daemon).

## What it does

| meshtasticd sends | the bridge |
|---|---|
| `want_config_id` | `my_info`, `metadata` (its own version string, never a Meshtastic one), the LoRa config, `config_complete_id`, a `QueueStatus` |
| admin `set_config(lora)` | one daemon `SET MODE=LORA FREQ SF BW CR SYNC=0x2B PREAMBLE=16 CRC=1 LDRO=AUTO POWER`, then `GET RADIO`; a setting outside the table, a daemon refusal or a read-back that differs keeps the previous config whole |
| admin `get_config_request(LORA_CONFIG)` | the config in effect (the applied `tx_power`) |
| an encrypted `MeshPacket` | one `TX_PACKET` (16-byte radio header + ciphertext); its `TX_RESULT` comes back as `QueueStatus` |
| — | a received frame goes to meshtasticd as an encrypted `MeshPacket` with the daemon's RSSI/SNR |

Supported settings: regions `EU_868` (its seven modem presets) and `EU_433` (the ten standard presets),
their default frequency slots, the preset's coding rate. Power is clamped down, never raised: `tx_power` 0 or
above the limit becomes the limit, the lower of `--max-power` (at most 17 dBm) and the region's (`EU_433` 10 dBm,
`EU_868` 27 dBm); below the radio's floor the config is taken but nothing is sent.

**TX gate.** `QueueStatus.free` stays 0 and no `TX_PACKET` is written until the daemon answered the
`SET` with `OK`, `GET RADIO` reads every key back equal and `RADIO=READY`, with no `RADIO` change
in between. A radio that is not `READY` closes the client link (meshtasticd reconnects); on `READY`
the config is set and read back again before the gate opens. meshtasticd's push is translated
through the table, never passed on.

**One config writer.** While the bridge runs it must be the only client that changes this daemon
radio's settings. This is an operating rule, not enforced: the daemon announces no setting change,
so another client's `SET` after the read-back is not seen, and frames would go out on that client's
settings until the next push, replug or daemon reconnect sets and reads back the table again.

## Measured results

Each proof run is one folder under `results/` with every log, the checks with their evidence, and a `SHA256SUMS`
over all files; the layout is in [results/README.md](results/README.md).

### Reproduce the dry run

`tools/w3/` runs meshtasticd (an image with the transparent module, in podman), this bridge and a fake LoRaHAM daemon
on loopback: handshake, the SET/read-back gate, TX and RX paths, `QueueStatus`, `TX_RESULT` mapping, unplug and
replug, a read-back mismatch, a live preset change, and meshtasticd's self-reboot after a role write. No radio, no RF.

```sh
W3_IMAGE=<meshtasticd image> W3_PY=<python with cryptography> W3_BRIDGE_PY=$PWD/.venv/bin/python \
W3_MT_PY=<python with meshtastic> tools/w3/run-w3.sh <outdir>
.venv/bin/python tools/w3/scrub.py <outdir>/dry-<run> results/dry-<run>    # the copy for publishing
```

`fake_daemon.py` answers as the LoRaHAM daemon does (CONF text, framed DATA) and decrypts every TX frame with the
channel key, so each sent text is checked byte for byte. `mtclient.py` is the meshtasticd API client. `run-w3.sh`
lists every environment setting.

## Tests

```sh
git submodule update --init && .venv/bin/pip install -e '.[dev]' && .venv/bin/python -m pytest -q
```

Protobufs: meshtastic/protobufs pinned as a submodule (`b7fde64b`, which carries
`transparent_mode`, protobufs#975); the `.proto` files are used unchanged. `loraham_mt/pb` is generated from it and
committed; after a submodule bump regenerate it, CI checks that the committed code equals the output:

```sh
git submodule update --init && tools/gen-protos.sh .venv/bin/python
```

## License

GPL-3.0-or-later (see LICENSE), as the LoRaHAM daemon; the generated protobuf code derives from
meshtastic/protobufs, which is GPL-3.0.

# 0.1.3
- A client that does not read is closed at 1 MiB of unsent data; a replaced link drops its leftover
  messages.

# 0.1.2
- Region `EU_433` (433.0-434.0 MHz, the ten standard presets, 10 dBm region limit) beside `EU_868`.

# 0.1.1
- The protobuf code (`loraham_mt/pb`) is committed: an install needs no grpcio-tools and no generate step.

# 0.1.0
- First release: a transparent-mode Meshtastic node on the LoRaHAM daemon's radio, region `EU_868`.

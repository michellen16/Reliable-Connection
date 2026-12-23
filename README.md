# Reliable-Connection

A TCP-like reliable file transfer protocol built from scratch over a deliberately unreliable, bandwidth-constrained simulated link (arbitrary loss, delay, and a window limited to two in-flight packets at a time).

## Overview

`hw5.py` implements `send()` and `recv()` — the only two functions in the project — which together form a sliding-window, ACK-based protocol that reliably and efficiently transfers arbitrary file data over a raw socket that can silently drop, delay, or constrain packets.

The rest of the repo (`server.py`, `sender.py`, `receiver.py`, `tester.py`) simulates the lossy link and drives `send`/`recv` against it so the protocol can be tested under controlled loss rates and latency.

## Protocol design (`hw5.py`)

Every packet starts with a 5-byte header (`!BI`: 1-byte type, 4-byte sequence number), followed by up to `MAX_PACKET`-sized payload chunks. Four packet types are used: `DATA`, `ACK`, `FIN`, `FINACK`.

**Sending:**
- The file is split into fixed-size chunks, each assigned a sequence number.
- A sliding window of size 2 (matching the link's buffer constraint) keeps at most two unacknowledged packets in flight at once.
- The retransmission timeout (RTO) is computed adaptively using the standard **EWMA RTT estimation** (`estimated RTT + 4 × deviation`), updated from ACK round-trip samples — but only from packets that weren't retransmitted, to avoid Karn's algorithm ambiguity. RTO backs off (×1.5, capped) on repeated timeouts and is bounded between a minimum and maximum value.
- Unacknowledged packets are retransmitted individually once their timeout expires, not the whole window, to avoid wasting bandwidth.
- Once all chunks are acknowledged, the sender initiates teardown with a `FIN`/`FINACK` handshake, retried up to 8 times in case the final handshake packets themselves are lost.

**Receiving:**
- Incoming `DATA` packets are ACKed individually by sequence number.
- Out-of-order packets are buffered (keyed by sequence number) and only written to the output file once all preceding sequence numbers have arrived, preserving correct byte order despite reordering or loss.
- On receiving `FIN`, the receiver replies with `FINACK` and lingers briefly to catch and re-acknowledge a retransmitted `FIN` (in case its own `FINACK` was lost) before closing.

This mirrors real TCP mechanics: cumulative ACKs, adaptive RTO via EWMA, selective retransmission, and a FIN/FINACK closing handshake.

## Files

- `hw5.py` — **the actual solution**: the `send`/`recv` protocol implementation described above
- `server.py` — simulates the lossy/delayed/bandwidth-constrained link between sender and receiver (configurable loss rate, delay, buffer size)
- `sender.py` / `receiver.py` — thin wrappers that connect to the simulated link and invoke `send`/`recv`
- `tester.py` — test harness: spins up the server + sender + receiver, transfers a file under specified conditions, and reports success/throughput
- `test_data.txt` — sample file used for testing transfers

## Running it

Transfer `test_data.txt` with 20% packet loss and 100ms latency:
```bash
python3 tester.py --file test_data.txt --loss 0.2 --delay 0.1
```

Useful flags: `-r/--receive <path>` to inspect the received output, `-v/--verbose` for detailed packet-level logging, `-s/--summary` for a one-line pass/fail result. Run `python3 tester.py --help` for the full list.

## Context

This was built as coursework in CS 450 on transport-layer reliability — implementing congestion/flow-aware windowing, adaptive timeout estimation, and ordered reassembly over an unreliable channel, the same core problems TCP itself solves.

"""
Where solution code to HW5 should be written.  No other files should
be modified.
"""

import socket
import io
import time
import typing
import struct
import homework5
import homework5.logging

def send(sock: socket.socket, data: bytes):
    """
    Implementation of the sending logic for sending data over a slow,
    lossy, constrained network.

    Args:
        sock -- A socket object, constructed and initialized to communicate
                over a simulated lossy network.
        data -- A bytes object, containing the data to send over the network.
    """

    # Naive implementation where we chunk the data to be sent into
    # packets as large as the network will allow, and then send them
    # over the network, pausing half a second between sends to let the
    # network "rest" :)

    DATA = 0
    ACK = 1
    FIN = 2
    FINACK = 3
    HDR = struct.Struct("!BI")
    PAYLOAD = homework5.MAX_PACKET - HDR.size
    WINDOW = 2
    MIN_RTO = 0.04
    MAX_RTO = 3.0

    chunks = [data[i:i + PAYLOAD] for i in range(0, len(data), PAYLOAD)]
    n = len(chunks)

    est_rtt = 0.5
    dev_rtt = 0.25
    rto = 1.0
    acked = [False] * n
    sent_at = {}
    retx = set()
    base = 0

    def transmit(seq):
        sock.send(HDR.pack(DATA, seq) + chunks[seq])
        sent_at[seq] = time.time()

    while base < n:
        for seq in range(base, min(base + WINDOW, n)):
            if not acked[seq] and seq not in sent_at:
                transmit(seq)

        now = time.time()
        deadline = min(sent_at[s] for s in sent_at) + rto
        sock.settimeout(max(deadline - now, 0.001))

        try:
            pkt = sock.recv(homework5.MAX_PACKET)
        except (socket.timeout, OSError):
            pkt = None

        if pkt and len(pkt) >= HDR.size:
            typ, seq = HDR.unpack(pkt[:HDR.size])

            if typ == ACK and 0 <= seq < n and not acked[seq]:
                acked[seq] = True

                if seq in sent_at:
                    if seq not in retx:
                        sample = time.time() - sent_at[seq]
                        dev_rtt = 0.75 * dev_rtt + 0.25 * abs(sample - est_rtt)
                        est_rtt = 0.875 * est_rtt + 0.125 * sample
                        rto = min(max(est_rtt + 4 * dev_rtt, MIN_RTO), MAX_RTO)

                    del sent_at[seq]

                while base < n and acked[base]:
                    base += 1

            continue

        now = time.time()
        expired = [s for s, t in sent_at.items() if now - t >= rto]

        if expired:
            rto = min(rto * 1.5, MAX_RTO)

            for s in sorted(expired):
                retx.add(s)
                transmit(s)

    fin_pkt = HDR.pack(FIN, 0)

    for _ in range(8):
        sock.send(fin_pkt)
        end = time.time() + max(rto, 0.1)

        while True:
            remaining = end - time.time()

            if remaining <= 0:
                break
            sock.settimeout(remaining)

            try:
                pkt = sock.recv(homework5.MAX_PACKET)
            except (socket.timeout, OSError):
                break

            if len(pkt) >= HDR.size and HDR.unpack(pkt[:HDR.size])[0] == FINACK:
                return

def recv(sock: socket.socket, dest: io.BufferedIOBase) -> int:
    """
    Implementation of the receiving logic for receiving data over a slow,
    lossy, constrained network.

    Args:
        sock -- A socket object, constructed and initialized to communicate
                over a simulated lossy network.

    Return:
        The number of bytes written to the destination.
    """
    DATA = 0
    ACK = 1
    FIN = 2
    FINACK = 3
    HDR = struct.Struct("!BI")

    # Naive solution, where we continually read data off the socket
    # until we don't receive any more data, and then return.
    num_bytes = 0
    expected = 0
    buffered = {}
    sock.settimeout(60)

    while True:
        try:
            pkt = sock.recv(homework5.MAX_PACKET)
        except (socket.timeout, OSError):
            break

        if len(pkt) < HDR.size:
            continue

        typ, seq = HDR.unpack(pkt[:HDR.size])

        if typ == DATA:
            sock.send(HDR.pack(ACK, seq))

            if seq >= expected and seq not in buffered:
                buffered[seq] = pkt[HDR.size:]

                while expected in buffered:
                    chunk = buffered.pop(expected)
                    dest.write(chunk)
                    num_bytes += len(chunk)
                    expected += 1

                dest.flush()
        elif typ == FIN:
            sock.send(HDR.pack(FINACK, 0))
            linger_end = time.time() + 0.6

            while True:
                remaining = linger_end - time.time()

                if remaining <= 0:
                    break

                sock.settimeout(remaining)

                try:
                    p = sock.recv(homework5.MAX_PACKET)
                except (socket.timeout, OSError):
                    break

                if len(p) >= HDR.size and HDR.unpack(p[:HDR.size])[0] == FIN:
                    try:
                        sock.send(HDR.pack(FINACK, 0))
                    except OSError:
                        break

            break

    dest.flush()
    return num_bytes

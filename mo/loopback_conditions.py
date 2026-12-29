# SPDX-License-Identifier: GPL-3.0-or-later
"""Simulate ordinary network delay and packet loss between the two local test clients."""
from contextlib import ExitStack, contextmanager
from heapq import heappop, heappush
import math
import random
import select
import socket
import threading
import time


def _group_frame(data):
    # MO5D (36), packet CRC (4), packed CommHeaderType (14), FRAMEINFO
    # (14), then MEGAMISSION with a unit count (0 reuses a cached group).
    if (len(data) < 36 + 57 or data[:4] != b'MO5D' or data[40:43] != b'\x04\xaa\x00'
            or data[54] != 28 or data[68] != 4 or data[69] == 1):
        return -1
    return int.from_bytes(data[57:61], 'little') - data[67]


@contextmanager
def delayed_match(ports, reorder_load=False, outage=0):
    """Allow only traffic from and to the two game processes on localhost."""
    if not math.isfinite(outage) or outage < 0:
        raise ValueError('Outage must be a finite, nonnegative number of seconds')
    clients = [('127.0.0.1', p) for p in ports]
    with ExitStack() as stack:
        sockets = [stack.enter_context(socket.socket(socket.AF_INET, socket.SOCK_DGRAM))
                   for _ in clients]
        for s in sockets:
            s.bind(('127.0.0.1', 0))
        endpoints = {port: s.getsockname()[1] for port, s in zip(ports, sockets)}
        stopped = threading.Event()
        received, sent, dropped = [0, 0], [0, 0], [0, 0]
        delay_sum = [0.0, 0.0]
        reordered = [0, 0]
        errors = []
        lost = [0, 0]
        interrupted = None
        resume = replay = ack = 0.0

        def simulate():
            nonlocal interrupted, resume, replay, ack
            pending = []
            held = [None, None]
            late_updates = set()
            jitter = [random.Random(p) for p in ports]
            try:
                while not stopped.is_set():
                    now = time.monotonic()
                    while pending and pending[0][0] <= now:
                        _, i, serial, data, start = heappop(pending)
                        if sockets[1-i].sendto(data, clients[1-i]) != len(data):
                            raise OSError('Incomplete loopback datagram')
                        # A scheduled progress update can still be lost on shutdown.
                        # Count only packets actually sent after their completion update.
                        if (i, serial) in late_updates:
                            late_updates.remove((i, serial))
                            reordered[i] += 1
                        if interrupted and start >= resume:
                            if i == 0 and not replay and data == interrupted:
                                replay = time.monotonic()
                            if (i == 1 and replay and not ack and start >= replay
                                    and len(data) == 54 and data[:36] == interrupted[:36]
                                    and data[40:43] == b'\x04\xaa\x02'
                                    and data[44:48] == interrupted[44:48]):
                                ack = time.monotonic()
                        sent[i] += 1
                        delay_sum[i] += time.monotonic() - start
                    timeout = max(0, min(.05, pending[0][0] - now)) if pending else .05
                    for s in select.select(sockets, [], [], timeout)[0]:
                        data, src = s.recvfrom(2048)
                        i = sockets.index(s)
                        if src != clients[i]:
                            continue
                        start = time.monotonic()
                        received[i] += 1
                        if outage and interrupted is None and i == 0 and _group_frame(data) >= 860:
                            interrupted = data
                            resume = start + outage
                            print(f'Outage starting at Alpha group frame {_group_frame(data)}, '
                                  f'packet {int.from_bytes(data[44:48], "little")}, '
                                  f'blocking both directions for {outage:g} s', flush=True)
                            # Lose in-flight traffic too. Never replay a held
                            # copy on behalf of either game's reliability layer.
                            for _, source, *_ in pending + [entry for entry in held if entry]:
                                lost[source] += 1
                                dropped[source] += 1
                            pending.clear()
                            late_updates.clear()
                            held = [None, None]
                        if start < resume:
                            lost[i] += 1
                            dropped[i] += 1
                            continue
                        if received[i] % 100 == 0:
                            dropped[i] += 1
                            continue
                        due = start + jitter[i].uniform(.032, .048)
                        # Hold one unreliable map progress update until the
                        # next one, then deliver the last one behind 100%.
                        # Preserve every datagram byte and its original sender.
                        if (reorder_load and len(data) == 36 + 71 and
                                data[:4] == b'MO5D' and data[40:42] == b'\x36\x12'):
                            if data[42] == 1:
                                if held[i] is not None:
                                    heappush(pending, held[i])
                                held[i] = (due, i, received[i], data, start)
                                continue
                            if data[42] == 0 and held[i] is not None:
                                late_updates.add((i, held[i][2]))
                                heappush(pending, (due + .012, *held[i][1:]))
                                held[i] = None
                        heappush(pending, (due, i, received[i], data, start))
            except Exception as exc:
                errors.append(exc)

        worker = threading.Thread(target=simulate, daemon=True)
        worker.start()
        try:
            yield endpoints
        finally:
            stopped.set()
            worker.join()
            if errors:
                raise errors[0]
            for i, name in enumerate(('Alpha', 'Bravo')):
                avg = delay_sum[i] * 1000 / max(1, sent[i])
                print(f'Simulated {name} outbound, sent {sent[i]}, periodic drops {dropped[i]-lost[i]}, '
                      f'mean local delay {avg:.1f} ms')
                if reorder_load:
                    print(f'Reordered {name} loading updates {reordered[i]}')
            if outage:
                print(f'Simulated outages {int(interrupted is not None)}, '
                      f'outage drops Alpha {lost[0]}, Bravo {lost[1]}')
        if outage:
            if not interrupted or not all(lost):
                raise AssertionError('Expected a group order and a two-way outage')
            if not replay or not ack:
                raise AssertionError('Missing identical Alpha retransmission or matching Bravo ACK')
            print(f'PASS outage {outage:g} s, Alpha packet {int.from_bytes(interrupted[44:48], "little")} '
                  f'retransmitted unchanged after {replay-resume:.3f} s, Bravo ACK after {ack-resume:.3f} s')
        if not all(total > blocked for total, blocked in zip(dropped, lost)):
            raise AssertionError('Expected periodic packet loss outside the outage in both directions')
        if reorder_load and not all(reordered):
            raise AssertionError('Expected a reordered progress message in each direction')

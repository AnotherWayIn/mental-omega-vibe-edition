# SPDX-License-Identifier: GPL-3.0-or-later
"""Read paired network traces. Writes only to stdout.

    python3 -B mo/vibe39/diagnostics/network_draws.py \
        mo/vibe39/fast-final.log mo/vibe39/paired-final.log

The report's first line points to Alpha/run.log and Bravo/run.log. Use each
process's SDL time for durations, never the absolute difference between peers.
The Metal serial joins a submit to the asynchronous presentedTime callback.
Rates use distinct positive Metal times. The four final simulation tags are
excluded from full-run display rates to allow callback drain (as in verify.py).

Alpha's completed draw/drawn pair identifies the latest tactical pass when
mo-present begins. Reusing a pass can still change a cursor, HUD or overlay.
A stale tag means the latest completed battlefield belongs to an older tick,
not proof of bad pixels or simulation drift. Multiple passes in one tick are
normal at 20 Hz. Bravo's dummy renderer can emit TWO drawn tags without a draw
for one repaint. Count its distinct present intervals with drawn activity as
evidence only. Extra passes beyond the local repaint budget are consistent
with peer wait (MO_LanPeerRepaint), not an exact measurement of network delay.
mo-step orders precedes the test harness and start follows it. The interval
between consecutive orders includes rendering, pacing and lockstep service.
"""
from __future__ import annotations

import argparse
from bisect import bisect_right
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
import re
from statistics import mean

SECOND = 1_000_000_000
MS = 1_000_000
ROW = re.compile(r'^(?:\d+ )?(mo-step|mo-present|mo-between|mo-metal-submit|mo-metal-shown) (.*)$')


@dataclass
class Present:
    tick: int
    begin: int
    swap: int
    end: int
    serial: int | None
    submitted: int | None  # CACurrentMediaTime ns
    scene: tuple | None = None  # (tick, pass within tick, completion in SDL ns)
    new: bool = False
    between: bool = False
    shown: int | None = None


class Trace:
    def __init__(self, path):
        self.name = path.parent.name
        self.orders, self.starts = {}, {}
        self.draws, self.ends, self.passes = Counter(), Counter(), Counter()
        self.present = []
        self.unpaired = 0
        self.rates = set()
        self.extra = []
        pending, callbacks = [], defaultdict(list)
        opened = scene = latest_tick = None
        last_swap = latest_end = 0
        for line in path.read_text(errors='replace').splitlines():
            if line.startswith('mo-lan: frame '):
                match = re.search(r'target (\d+)', line)
                if match:
                    self.rates.add(int(match[1]))
                if 'extra draws ' in line:
                    self.extra.append(int(line.split('extra draws ')[1]))
            row = ROW.match(line)
            if not row:
                continue
            kind, fields = row[1], row[2].split()
            n = int(fields[0])
            if kind == 'mo-step':
                phase, t = fields[1], int(fields[2])
                if phase in ('orders', 'start'):
                    times = self.orders if phase == 'orders' else self.starts
                    if n in times:
                        raise ValueError(f'{self.name}: duplicate {phase} at {n}')
                    times[n] = t
                elif phase == 'draw':
                    self.draws[n] += 1
                    self.unpaired += int(opened is not None)
                    opened = n, t
                elif phase == 'drawn':
                    self.ends[n] += 1
                    latest_end, latest_tick = t, n
                    if opened and opened[0] == n and opened[1] <= t:
                        self.passes[n] += 1
                        scene = n, self.passes[n], t
                    else:
                        self.unpaired += 1
                        scene = None
                    opened = None
            elif kind == 'mo-metal-submit':
                pending.append((n, int(fields[1]), int(fields[2])))
            elif kind == 'mo-metal-shown':
                callbacks[n].append(int(fields[1]))
            else:
                between = kind == 'mo-between'
                if between:
                    begin = swap = last_swap
                    end = int(fields[1])
                else:
                    begin, _, _, swap, end = map(int, fields[1:])
                # Present may block. Match only submissions within this SDL
                # call. Ignore menus, orphan submissions and ambiguous pairs.
                matched = [(k, host) for k, t, host in pending if max(last_swap, swap) <= t <= end]
                serial, host = matched[0] if len(matched) == 1 else (None, None)
                pending.clear()
                current = scene if scene and scene[2] <= begin and not between else None
                # A focus return can flush an older scene under today's tag.
                # It is not an additional peer-wait repaint for this tick.
                new = latest_tick == n and last_swap < latest_end <= begin
                self.present.append(Present(n, begin, swap, end, serial, host, current, new, between))
                last_swap = end
        self.unpaired += int(opened is not None)
        for p in self.present:
            if p.serial is not None and len(callbacks[p.serial]) == 1:
                p.shown = callbacks[p.serial][0]


def pace(label, samples):
    """Samples are (tick, time_ns). Count complete rolling windows (t, t+1s]."""
    if len(samples) < 2:
        print(f'  {label}: insufficient samples')
        return
    ts = [stamp for _, stamp in samples]
    if any(y <= x for x, y in zip(ts, ts[1:])):
        raise ValueError(f'{label}: timestamps out of order')
    gap, at = max((b-a, samples[i][0]) for i, (a, b) in enumerate(zip(ts, ts[1:])))
    slow = min(((bisect_right(ts, t+SECOND)-i-1, samples[i][0])
                for i, t in enumerate(ts) if t+SECOND <= ts[-1]), default=None)
    floor = f'{slow[0]} after tick {slow[1]}' if slow else 'under 1s'
    print(f'  {label}: {len(ts)} samples, mean {(len(ts)-1)*SECOND/(ts[-1]-ts[0]):.3f}/s, '
          f'min single interval {SECOND/gap:.2f}/s ({gap/MS:.3f} ms after tick {at}), '
          f'slowest full second {floor}')


def distribution(counts, ticks):
    return dict(sorted(Counter(counts[n] for n in ticks).items()))


def segment(a, b, lo, hi, end, rate, rapid):
    # Inclusive tags. Include the next step solely to time the last interval.
    ticks = range(lo, hi+1)
    times = range(lo, min(hi+1, end)+1)
    print(f'Ticks {lo}..{hi}' + (' (rapid placement)' if lo == 650 else ''))
    for peer in (a, b):
        pace(peer.name+' simulation', [(n, peer.starts[n]) for n in times])
        pace(peer.name+' orders', [(n, peer.orders[n]) for n in times])
        harness = [(peer.starts[n]-peer.orders[n], n) for n in ticks]
        worst, tick = max(harness)
        print(f'  {peer.name} orders to start: mean {mean(t for t, _ in harness)/MS:.3f} ms, '
              f'max {worst/MS:.3f} ms at {tick}')
    # Distinguish normal per-refresh repaints within a simulation tick from
    # possible peer waits. The clock allows 1 primary + 2 extras at 20/s.
    for peer in (a, b):
        active = [p for p in peer.present if p.tick in ticks and not p.between]
        counts = Counter(p.tick for p in active)
        evidence = peer.passes if peer is a else Counter(p.tick for p in active if p.new)
        print(f'  {peer.name} histograms (events: ticks) draw {distribution(peer.draws,ticks)}, '
              f'drawn {distribution(peer.ends,ticks)}, SDL {distribution(counts,ticks)}, '
              f'{"paired passes" if peer is a else "SDL with drawn activity"} {distribution(evidence,ticks)}')
        if rate in (20, 60):
            waits = [n for n in ticks if evidence[n] > 60//rate]
            print(f'  {peer.name} possible peer-wait repaints beyond {60//rate}/tick: {len(waits)} ticks '
                  f'{waits[:12]}')
            for n in waits[:5]:
                offsets = [(p.begin-peer.starts[n])/MS for p in active if p.tick == n and p.new]
                print(f'    tick {n}: new-pass present starts in ms from tick start '
                      + ', '.join(f'{value:.3f}' for value in offsets))
    shown_rows = [p for p in a.present if lo <= p.tick <= min(hi, end-4)]
    positive = [(p.shown, p.tick) for p in shown_rows if p.shown]
    distinct = sorted(dict(positive).items())
    print(f'  Alpha display through {min(hi,end-4)}: {len(shown_rows)} SDL, '
          f'{sum(p.between for p in shown_rows)} midpoint, '
          f'{sum(p.serial is None for p in shown_rows)} unmatched, '
          f'{sum(p.serial is not None and p.shown is None for p in shown_rows)} missing/ambiguous callback, '
          f'{sum(p.shown == 0 for p in shown_rows)} skipped, '
          f'{len(positive)-len(distinct)} duplicate times, '
          f'{sum(y[0]<x[0] for x,y in zip(positive,positive[1:]))} reversed')
    pace('Alpha Metal display', [(tick, stamp) for stamp, tick in distinct])
    repeats, stale = [], []
    for previous, p in zip(a.present, a.present[1:]):
        if p.tick not in ticks or not p.scene:
            continue
        if previous.scene == p.scene:
            repeats.append((previous, p))
        if p.scene[0] < p.tick:
            stale.append(p)
    quick = [(x, y) for x, y in repeats if 0 <= y.begin-x.end <= rapid]
    print(f'  Alpha repeated pass {len(repeats)}, rapid (≤{rapid/MS:g} ms) {len(quick)}, '
          f'stale tags {len(stale)}, unknown source '
          f'{sum(not p.scene and not p.between and p.tick in ticks for p in a.present)}')
    if quick:
        durations = [(p.end-p.swap)/MS for _, p in quick]
        print(f'  Rapid repeat swap to return: mean {mean(durations):.3f} ms, '
              f'max {max(durations):.3f} ms, total {sum(durations):.3f} ms')


def events(a, b, end, rapid):
    print('Alpha repeated or stale battlefield events (SDL and Metal timestamps in ns, durations in ms)')
    print('  tick scene.pass previousReturn begin return gap swap serial shown shownGap '
          'submitToShown AlphaOrderGap BravoOrderGap flags')
    for prev, p in zip(a.present, a.present[1:]):
        if not 1 <= p.tick <= end or not p.scene:
            continue
        gap = p.begin-prev.end
        flags = []
        if prev.scene == p.scene:
            flags.append('rapid' if 0 <= gap <= rapid else 'repeat')
        if p.scene[0] < p.tick:
            flags.append('stale')
        if not flags:
            continue
        # A pre-orders redraw tagged n lengthens the n-1 -> n interval.
        tick = p.tick
        if p.begin < a.orders[tick]:
            flags.append('pre-orders')
            tick -= 1
        def order_gap(trace):
            stamps = trace.orders
            return f'{(stamps[tick+1]-stamps[tick])/MS:.3f}' if tick in stamps and tick+1 in stamps else '-'
        print(f'  {p.tick} {p.scene[0]}.{p.scene[1]} {prev.end} {p.begin} {p.end} '
              f'{gap/MS:.3f} {(p.end-p.swap)/MS:.3f}', p.serial, p.shown,
              f'{(p.shown-prev.shown)/MS:.3f}' if p.shown and prev.shown else '-',
              f'{(p.shown-p.submitted)/MS:.3f}' if p.shown else '-',
              order_gap(a), order_gap(b), ','.join(flags))


def report(path, rapid):
    text = path.read_text()
    root = Path(text.splitlines()[0])
    match = re.search(r'^shared frames (\d+) last \[(\d+)\] first mismatch None$', text, re.M)
    if not match or int(match[1]) != int(match[2])+1:
        raise ValueError(f'{path.name}: expected a completed contiguous paired report')
    end = int(match[2])
    a, b = (Trace(root/name/'run.log') for name in ('Alpha', 'Bravo'))
    if a.rates != b.rates or len(a.rates) != 1:
        raise ValueError(f'{path.name}: expected one common negotiated target')
    rate = next(iter(a.rates))
    print(f'\n{path.name} — {rate} ticks/s, common simulation tags 1..{end}')
    for peer in (a, b):
        if any(n not in peer.orders or n not in peer.starts for n in range(1, end+1)):
            raise ValueError(f'{peer.name}: missing orders/start tag')
        print(f'{peer.name} mo-lan extra draws per completed reporting window: {peer.extra}')
    if not a.passes or not any(p.shown for p in a.present if 1 <= p.tick <= end):
        raise ValueError('Alpha requires visible draw/drawn pairs and Metal timing')
    print(f'Alpha unmatched draw/drawn markers: {a.unpaired}. Bravo dummy drawn markers can occur twice per repaint.')
    segment(a, b, 1, end, end, rate, rapid)
    if end >= 851:
        segment(a, b, 650, 850, end, rate, rapid)
    events(a, b, end, rapid)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('reports', nargs='+', type=Path)
    parser.add_argument('--rapid-ms', type=float, default=2, help='max earlier SDL return to next begin (default 2)')
    args = parser.parse_args()
    for path in args.reports:
        report(path, round(args.rapid_ms*MS))

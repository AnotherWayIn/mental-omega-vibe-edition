# SPDX-License-Identifier: GPL-3.0-or-later
"""Lightweight observation of only the two isolated match processes on macOS."""
import ctypes as c
import re
from threading import Event, Thread
import time

from .clock_watch import memory_pressure


# Public rusage_info_v2 fields after the 16-byte image UUID. Record neither
# the UUID nor the PID. Timestamps are relative to this test only.
class Usage(c.Structure):
    _fields_ = [('uuid', c.c_uint8*16)]+[(s,c.c_uint64) for s in (
        'user system idle interrupts pageins wired resident footprint start exit '
        'child_user child_sys child_idle child_interrupts child_pages elapsed read written'
    ).split()]


class Observe:
    def __init__(self, clients, logs, destination):
        lib=c.CDLL(None)
        self.stats=lib.proc_pid_rusage
        self.stats.argtypes=[c.c_int,c.c_int,c.POINTER(Usage)]
        clock=(c.c_uint32*2)()
        if lib.mach_timebase_info(c.byref(clock)) or not clock[1]:
            raise RuntimeError('Cannot read Mach clock ratio')
        self.scale=clock[0]/clock[1]/1e6
        self.path=destination
        self.rows=[]
        self.stop=Event()
        self.origin=time.monotonic()
        self.peers=[(name,child,logs[name]) for name,(child,_,_) in clients.items()]
        self.thread=Thread(target=self._run,daemon=True)
        self.thread.start()

    def _run(self):
        progress=re.compile(rb'^(mo-step|mo-present|crc) (\d+) (\w+)',re.M)
        while not self.stop.wait(.05):
            pressure=memory_pressure()
            for name,child,log in self.peers:
                u=Usage()
                if child.poll() is not None or self.stats(child.pid,2,c.byref(u)) or u.exit:
                    continue
                step,phase=-1,'startup'
                for event in progress.finditer(log.data[-2048:]):
                    step=int(event[2])
                    phase=(event[3] if event[1]==b'mo-step' else event[1]).decode('ascii')
                self.rows.append((round(time.monotonic()-self.origin,4),name,step,phase,
                    pressure,u.footprint,u.resident,u.pageins,u.read,u.written,
                    round(u.user*self.scale,3),round(u.system*self.scale,3)))

    def finish(self):
        self.stop.set()
        self.thread.join()
        with self.path.open('x') as dest:
            print('seconds peer tick latest pressure footprint resident pageins read written user_ms system_ms',
                  file=dest)
            for row in self.rows:
                print(*row,file=dest)

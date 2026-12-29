# SPDX-License-Identifier: GPL-3.0-or-later
"""Hand real input scripts to a pair of local game clients together."""
from contextlib import ExitStack
import errno, os, time


def sync_loopback_inputs(clients,guest_first,deadline):
    """Release real input scripts only once both SDL readers have arrived.

    Launches can be tens of seconds apart on a cold Mac. The games load
    scripts before their menus appear, so neither client's dialog timers
    run while the other process is still launching. No process suspension
    or extra clicks are needed.
    """
    def poll(waiting_for):
        for name,(proc,_,_) in clients.items():
            if proc.poll() is not None:
                raise RuntimeError(f'{name} exited while waiting for {waiting_for}')
        if time.monotonic()>=deadline:
            raise TimeoutError(f'Loopback startup timed out waiting for {waiting_for}')
        time.sleep(.05)

    with ExitStack() as stack:
        send={}
        for name,(_,fifo,_) in clients.items():
            while True:
                try:
                    fd=os.open(fifo,os.O_WRONLY|os.O_NONBLOCK)
                except OSError as e:
                    if e.errno!=errno.ENXIO:raise
                    poll(name+' script reader')
                else:
                    stream=stack.enter_context(os.fdopen(fd,'wb'))
                    os.set_blocking(fd,True)
                    send[name]=stream
                    break

        def release(name):
            send[name].write(clients[name][2].read_bytes())
            send[name].close()  # EOF starts the client's menu

        release('Bravo')
        if guest_first:
            # Wait for a real menu click and the actual Network dialog,
            # not an estimate of how long the guest takes to initialize.
            guest_log=clients['Bravo'][2].with_name('run.log')
            with guest_log.open('rb') as f:
                seen=b''
                while b'GUI:Lobby' not in seen:
                    poll('Bravo Network lobby')
                    seen=seen[-256:]+f.read()
            print('Guest reached Network before host input was released',flush=True)
        release('Alpha')

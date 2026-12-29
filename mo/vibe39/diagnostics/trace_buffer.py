# SPDX-License-Identifier: GPL-3.0-or-later
"""Keep diagnostic writes off the disk while a timed match is running.

The subprocess still emits its complete log, with its original timestamps.
The caller closes the writer after spawn and calls finish after child exit.
"""
import socket
import threading


class TraceBuffer:
    def __init__(self, path, limit=128 << 20):
        self.path = path
        self.limit = limit
        self.data = bytearray()
        self.error = None
        self.reader, self.writer = socket.socketpair()
        for sock,opt in ((self.reader,socket.SO_RCVBUF),(self.writer,socket.SO_SNDBUF)):
            try:
                sock.setsockopt(socket.SOL_SOCKET,opt,512 << 10)
            except OSError:
                pass  # The operating system's default size also works.
        self.task = threading.Thread(target=self._read, name='local match trace', daemon=True)
        self.task.start()

    def _read(self):
        try:
            with self.reader:
                while chunk := self.reader.recv(65536):
                    if len(self.data) + len(chunk) > self.limit:
                        self.error = RuntimeError(f'Local trace exceeded {self.limit} bytes')
                    elif self.error is None:
                        self.data.extend(chunk)
        except Exception as exc:
            self.error = exc

    def tail(self):
        return bytes(self.data[-65536:]).decode(errors='replace')

    def menu_ready(self):
        return b'mo-window: windowed' in self.data and b'dialog shown #1 ' in self.data

    def finish(self):
        self.writer.close()
        self.task.join(timeout=10)
        if self.task.is_alive():
            raise RuntimeError('Game output did not reach EOF')
        if self.error is not None:
            raise self.error
        with self.path.open('xb') as f:
            f.write(self.data)
        return len(self.data)

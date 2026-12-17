"""In-memory binary streams. Text and filesystem streams are not implemented."""
from operator import index


class BytesIO:
    def __init__(self, initial_bytes=b""):
        self._data = self._bytes(initial_bytes)
        self._pos = 0

    @staticmethod
    def _bytes(data):
        if not isinstance(data, bytes):
            raise TypeError("a bytes-like object is required")
        return data

    @property
    def closed(self):
        return self._data is None

    def close(self):
        self._data = None

    def _check_open(self):
        if self.closed:
            raise ValueError("I/O operation on closed file.")

    def __enter__(self):
        self._check_open()
        return self

    def __exit__(self, *args):
        self.close()

    def getvalue(self):
        self._check_open()
        return self._data

    def tell(self):
        self._check_open()
        return self._pos

    def seek(self, offset, whence=0):
        self._check_open()
        offset, whence = index(offset), index(whence)
        if whence == 0:
            if offset < 0:
                raise ValueError("negative seek value")
            self._pos = offset
        elif whence == 1:
            self._pos = max(0, self._pos + offset)
        elif whence == 2:
            self._pos = max(0, len(self._data) + offset)
        else:
            raise ValueError("invalid whence")
        return self._pos

    def read(self, size=-1):
        self._check_open()
        size = -1 if size is None else index(size)
        end = None if size < 0 else self._pos + size
        data = self._data[self._pos:end]
        self._pos += len(data)
        return data

    def write(self, data):
        self._check_open()
        data = self._bytes(data)
        if data:
            start = self._pos
            padding = b"\x00" * max(0, start - len(self._data))
            self._pos += len(data)
            self._data = self._data[:start] + padding + data + self._data[self._pos:]
        return len(data)

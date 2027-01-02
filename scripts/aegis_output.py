"""Publish a complete private output without replacing any existing path."""
import os
from tempfile import NamedTemporaryFile


def save(path, packet):
    with NamedTemporaryFile(dir=path.parent) as tmp:
        tmp.write(packet)
        tmp.flush()
        os.fsync(tmp.fileno())
        os.link(tmp.name, path)

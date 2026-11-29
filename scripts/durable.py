# -*- coding: utf-8 -*-
"""FLOKTRON · durable.py — replace a file so that a power cut leaves the old one or the new one, never an empty one.

Every state file of FLOKTRON is written to «<name>.tmp» first and then put in place with os.replace (atomic). Atomic
is not yet durable: after a sudden power cut the system may not have written the new bytes to disk, and the file can
come back empty. replace() first flushes the new file to the disk, then swaps it in, then flushes the folder entry.
Standard library only; on Windows the folder flush is skipped (the system does not allow it)."""
import os


def fsync_file(path):
    """Push a closed file's bytes to the disk. Windows flushes only a handle opened for writing."""
    mode = os.O_RDWR if os.name == "nt" else os.O_RDONLY
    fd = os.open(path, mode | getattr(os, "O_BINARY", 0))
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def fsync_dir(path):
    if os.name == "nt":
        return
    try:
        fd = os.open(os.path.dirname(os.path.abspath(path)) or ".", os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(fd)
    except OSError:
        pass
    finally:
        os.close(fd)


def replace(tmp, path):
    """os.replace(tmp, path), durable: the new bytes are on the disk before the swap, the swap is on the disk after it."""
    try:
        fsync_file(tmp)
    except OSError:
        pass  # a disk or system that refuses the flush: the save still happens, as before 0.53
    os.replace(tmp, path)
    fsync_dir(path)

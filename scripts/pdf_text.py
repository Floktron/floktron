# -*- coding: utf-8 -*-
"""FLOKTRON · pdf_text.py — the text of a PDF that somebody handed in, read by a separate short program (used by scripts/lost_receipt.py).

A PDF is a small program of its own: a file of 100 KB can keep a reader busy for a minute. So the pages of FLOKTRON never read it
themselves: this file is started once per PDF, gets the bytes through stdin and gives the text back through stdout.
    read(data) → text, "" when it could not be read (no pypdf, a broken file, a limit reached); Busy — another PDF is being read
Limits of one reading: PAGES pages, CHARS characters, TIMEOUT s, about MEM_MB of memory (macOS, Linux). One at a time for the whole program.
The reader gets no key, no setting and no address of the company in its environment, and nothing is written to the disk."""
import io
import os
import subprocess  # nosec B404 — only this same file is started, with a fixed command line
import sys
import threading

PAGES = 5
CHARS = 40000
TIMEOUT = 12
WAIT = 10                              # how long a reading waits for the one before it
MEM_MB = 512
ENV = ("PATH", "HOME", "LANG", "SYSTEMROOT", "WINDIR", "USERPROFILE", "APPDATA", "LOCALAPPDATA", "PYTHONPATH", "PYTHONHOME", "VIRTUAL_ENV")
_ONE = threading.Lock()


class Busy(Exception):
    """Another PDF is still being read — try again in a minute."""


def read(data):
    if not _ONE.acquire(timeout=WAIT):
        raise Busy
    try:
        env = {k: os.environ[k] for k in ENV if k in os.environ}
        p = subprocess.run([sys.executable, "-B", os.path.abspath(__file__)], input=data, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,   # nosec B603 — a fixed command, the PDF goes through stdin
                           env=env, timeout=TIMEOUT)
        return p.stdout.decode("utf-8", "replace")[:CHARS] if p.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError):      # also TimeoutExpired: subprocess has already stopped the reader
        return ""
    finally:
        _ONE.release()


# ------------------------------------------------------------ the reader itself (the separate program)
def _limits():
    try:
        import resource
    except ImportError:                                # Windows: the time limit only
        return
    for what, n in (("RLIMIT_AS", MEM_MB * 2 ** 20), ("RLIMIT_CPU", TIMEOUT), ("RLIMIT_CORE", 0)):
        try:
            resource.setrlimit(getattr(resource, what), (n, n))
        except (AttributeError, ValueError, OSError):  # macOS does not take the memory limit — _watch() keeps it
            pass
    try:
        os.nice(10)
    except OSError:
        pass
    threading.Thread(target=_watch, args=(resource,), daemon=True).start()


def _watch(resource):
    import time
    unit = 1 if sys.platform == "darwin" else 1024     # ru_maxrss: bytes on macOS, KB on Linux
    top = lambda: resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * unit  # noqa: E731
    base = top()                                       # Linux starts the count with the size of the program that started this one
    while top() < base + MEM_MB * 2 ** 20:
        time.sleep(0.1)
    os._exit(3)


def main():
    _limits()
    try:
        from pypdf import PdfReader
        out, n = [], 0
        for i, page in enumerate(PdfReader(io.BytesIO(sys.stdin.buffer.read())).pages):
            if i >= PAGES or n >= CHARS:
                break
            out.append(page.extract_text() or "")
            n += len(out[-1])
    except Exception:  # noqa: BLE001 — no pypdf or an unreadable PDF; MemoryError too
        return 1
    sys.stdout.buffer.write("\n".join(out)[:CHARS].encode("utf-8", "replace"))
    sys.stdout.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Crash-safe ledger: an append-only JSON Lines file, one expense per line.

How a crash can hurt us, and why it is contained:

* append() writes one complete line with a single os.write() on an
  O_APPEND descriptor, then fsyncs. Because only one write ever happens per
  record, a crash can leave at most one truncated line at the very end.
  Every earlier line was finished and fsynced before.
* A line is only complete when it ends in "\\n". A last line without the
  newline is treated as torn, even if it happens to parse.
* load() therefore forgives a bad LAST line (it reports a TornTail) but
  treats a bad line anywhere else as real corruption and raises.
* save_all() and quarantine() never edit the ledger in place. They write a
  temporary file next to it, fsync it, and os.replace() it over the old one.
  Readers see either the old file or the new file, never a mix.
"""

import contextlib
import fcntl
import json
import os
import tempfile
from dataclasses import dataclass
from typing import Iterable

from spending.model import Expense


class LedgerError(Exception):
    """The ledger is damaged somewhere other than its final line."""

    def __init__(self, line_no: int, reason: str) -> None:
        """Remember which line is bad and why."""
        super().__init__(f"line {line_no}: {reason}")
        self.line_no = line_no
        self.reason = reason


@dataclass(frozen=True)
class TornTail:
    """Report of an unusable final line, most likely from an interrupted save."""

    line_no: int
    raw: str
    reason: str


@dataclass(frozen=True)
class LoadResult:
    """Everything load() found: the good records and an optional torn tail."""

    expenses: list[Expense]
    torn: TornTail | None


@dataclass(frozen=True)
class _Scan:
    """Internal result of scanning the file bytes."""

    expenses: list[Expense]
    torn: TornTail | None
    torn_offset: int  # byte offset where the torn line starts (len(data) if none)


def _encode_line(expense: Expense) -> bytes:
    """Serialise one expense as a UTF-8 JSON line ending in a newline."""
    text = json.dumps(expense.to_dict(), ensure_ascii=False, separators=(",", ":"))
    return (text + "\n").encode("utf-8")


def _parse_line(raw: bytes) -> Expense:
    """Decode and parse one line, raising ValueError/TypeError on any problem."""
    text = raw.decode("utf-8")
    return Expense.from_dict(json.loads(text))


def _fsync_dir(directory: str) -> None:
    """Flush a directory entry to disk (needed after create/rename on POSIX)."""
    if os.name == "nt":  # Windows cannot open directories this way.
        return
    fd = os.open(directory, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


@contextlib.contextmanager
def _locked(path: str):
    """Hold an exclusive lock on a stable sibling file for the whole operation.

    The lock is on "<path>.lock", not on the ledger itself: os.replace swaps the
    ledger's inode, so a lock held on the old file would not stop a second
    writer from appending to the new one.
    """
    lock_path = path + ".lock"
    fd = os.open(lock_path, os.O_WRONLY | os.O_CREAT, 0o666)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        fcntl.flock(fd, fcntl.LOCK_UN)
        os.close(fd)


def _default_mode() -> int:
    """Return the mode a newly created file gets: 0o666 minus the umask."""
    # os.umask can only be read by setting it, so set and restore at once.
    umask = os.umask(0)
    os.umask(umask)
    return 0o666 & ~umask


def _write_all(fd: int, data: bytes) -> None:
    """Write every byte of data to fd, looping over short writes."""
    view = memoryview(data)
    while view:
        written = os.write(fd, view)
        view = view[written:]


def atomic_write_bytes(path: str, data: bytes) -> None:
    """Replace path with data atomically: temp file, fsync, os.replace.

    The temp file lives in the same directory so os.replace() is a rename
    on one filesystem. On any error the temp file is removed. An existing
    file keeps its mode, and a new file gets the normal default mode
    (mkstemp would otherwise leave it at 0o600).
    """
    directory = os.path.dirname(os.path.abspath(path))
    try:
        mode = os.stat(path).st_mode & 0o777
    except FileNotFoundError:
        mode = _default_mode()

    fd, tmp_path = tempfile.mkstemp(
        dir=directory, prefix="." + os.path.basename(path) + ".", suffix=".tmp"
    )
    try:
        try:
            _write_all(fd, data)
            os.fsync(fd)
        finally:
            os.close(fd)
        os.chmod(tmp_path, mode)
        os.replace(tmp_path, path)
    except BaseException:
        try:
            os.unlink(tmp_path)
        except FileNotFoundError:
            pass
        raise
    _fsync_dir(directory)


def _scan(data: bytes) -> _Scan:
    """Parse ledger bytes, separating good records from a torn final line.

    Blank lines are skipped. The last non-blank line may be bad (torn);
    any other bad line raises LedgerError with its 1-based line number.
    """
    # Find (line_no, start_offset, raw_bytes, has_newline) for non-blank lines.
    lines: list[tuple[int, int, bytes, bool]] = []
    offset = 0
    line_no = 0
    while offset < len(data):
        line_no += 1
        end = data.find(b"\n", offset)
        has_newline = end != -1
        if not has_newline:
            end = len(data)
        raw = data[offset:end]
        if raw.strip():
            lines.append((line_no, offset, raw, has_newline))
        offset = end + 1

    expenses: list[Expense] = []
    torn: TornTail | None = None
    torn_offset = len(data)

    for index, (number, start, raw, has_newline) in enumerate(lines):
        is_last = index == len(lines) - 1
        try:
            expense = _parse_line(raw)
            if not has_newline:
                raise ValueError("line has no trailing newline (the write was interrupted)")
        except (ValueError, TypeError) as exc:
            reason = str(exc) or type(exc).__name__
            if not is_last:
                raise LedgerError(number, reason) from exc
            torn = TornTail(
                line_no=number,
                raw=raw.decode("utf-8", errors="replace"),
                reason=reason,
            )
            torn_offset = start
            break
        expenses.append(expense)

    return _Scan(expenses=expenses, torn=torn, torn_offset=torn_offset)


def _read_bytes(path: str) -> bytes:
    """Read the ledger file, treating a missing file as empty."""
    try:
        with open(path, "rb") as handle:
            return handle.read()
    except FileNotFoundError:
        return b""


def load(path: str) -> LoadResult:
    """Load every expense from the ledger.

    A missing file is an empty ledger. A bad final line is returned as a
    TornTail rather than raised. A bad line elsewhere raises LedgerError.
    """
    scan = _scan(_read_bytes(path))
    return LoadResult(expenses=scan.expenses, torn=scan.torn)


def append(path: str, expense: Expense) -> None:
    """Append one expense as a single line: one os.write, then os.fsync.

    Refuses (LedgerError) if the file already ends in an unusable line. Writing
    after it would glue the new record onto the damaged one and bury the damage
    in the middle of the file, where a later load has to call it corruption.
    Call quarantine() first.
    """
    line = _encode_line(expense)
    with _locked(path):
        data = _read_bytes(path)
        scan = _scan(data)
        if scan.torn is not None:
            raise LedgerError(
                scan.torn.line_no,
                "ledger ends in an unfinished line; run quarantine() before appending",
            )
        existed = bool(data)
        fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o666)
        try:
            written = os.write(fd, line)
            if written != len(line):
                # Not expected for regular files; never retry and risk a split line.
                raise OSError(f"short write: {written} of {len(line)} bytes")
            os.fsync(fd)
        finally:
            os.close(fd)
        if not existed:
            _fsync_dir(os.path.dirname(os.path.abspath(path)))


def save_all(path: str, expenses: Iterable[Expense]) -> None:
    """Rewrite the whole ledger atomically with exactly these expenses."""
    data = b"".join(_encode_line(expense) for expense in expenses)
    with _locked(path):
        atomic_write_bytes(path, data)


def quarantine(path: str) -> TornTail | None:
    """Move a torn final line into "<path>.torn" and rewrite the ledger cleanly.

    The torn bytes are appended to the sidecar first and fsynced. Only then
    is the ledger replaced atomically with everything before the torn line.
    If a crash lands between the two steps, the worst outcome is a duplicate
    in the sidecar, never lost text. Returns the TornTail, or None if the
    ledger was already clean.
    """
    with _locked(path):
        return _quarantine_locked(path)


def _quarantine_locked(path: str) -> TornTail | None:
    """The body of quarantine(), run while holding the lock."""
    data = _read_bytes(path)
    scan = _scan(data)
    if scan.torn is None:
        return None

    torn_bytes = data[scan.torn_offset:]
    if not torn_bytes.endswith(b"\n"):
        torn_bytes += b"\n"
    sidecar = path + ".torn"
    existed = os.path.exists(sidecar)
    fd = os.open(sidecar, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o666)
    try:
        _write_all(fd, torn_bytes)
        os.fsync(fd)
    finally:
        os.close(fd)
    if not existed:
        # The sidecar's directory entry must be on disk before the ledger is
        # replaced, or a power loss could leave the cleaned ledger with no
        # record of what was removed.
        _fsync_dir(os.path.dirname(os.path.abspath(sidecar)))

    atomic_write_bytes(path, data[: scan.torn_offset])
    return scan.torn

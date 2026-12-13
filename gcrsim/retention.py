"""Storage for the retained contents (trace-back): in memory, or in an SQLite file.

The simulator keeps the accepted content of every step when a derivation may be needed later. In memory this is a dict from the
step number to the list of contents (one list of strings per component). ``SqliteRetention`` has the same interface but keeps
the contents in a database file, one row per string; one step is loaded only when the trace-back reads it. It does not shrink
the history of seen strings, which stays in memory.

The table is ``strings(step, comp, idx, s)``: the string number ``idx`` (from 0, in content order) of component ``comp``
(from 0) at step ``step``. ``lexeme(code, name)`` maps the internal characters of multi-character symbols to their names and
``meta(key, value)`` holds the number of components.
"""

from __future__ import annotations

import os
import sqlite3
from typing import Iterator, List, Optional
from urllib.parse import quote

from .errors import GcrsimError
from .output import silence_stdout

# the tables that ``--retain-file`` creates; a database without them is not a retention file
RETENTION_TABLES = ("strings", "lexeme", "meta")


def _connect(path: str, *, read_only: bool) -> "sqlite3.Connection":
    """Open a retention file; a missing file, a directory or a database without the retention tables is a ``GcrsimError``
    naming the file (never a bare ``sqlite3`` exception, which would end the program with a traceback). ``read_only``
    opens it ``mode=ro`` (the readers); otherwise ``mode=rw``, so an existing file is written and a missing one is not
    created empty."""
    if os.path.isdir(path):
        raise GcrsimError("%s is a directory, not a retention file: give the file that --retain-file wrote" % path)
    if not os.path.exists(path):
        raise GcrsimError("retention file not found: %s (it is the file that gcrsim --retain-file writes)" % path)
    try:
        # quote the path: a name with '?' or '#' would otherwise end the URI and land on another file or mode
        db = sqlite3.connect("file:%s?mode=%s" % (quote(os.path.abspath(path)), "ro" if read_only else "rw"), uri=True)
        tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    except sqlite3.Error as exc:
        raise GcrsimError("cannot read the retention file %s: %s" % (path, exc)) from None
    missing = [name for name in RETENTION_TABLES if name not in tables]
    if missing:
        db.close()
        raise GcrsimError(
            "%s is not a retention file: %s missing (its tables are: %s); a retention file is the database that "
            "gcrsim --retain-file writes"
            % (path, "the table %s is" % missing[0] if len(missing) == 1 else "the tables %s are" % ", ".join(missing),
               ", ".join(sorted(tables)) or "none"))
    return db


def _read_only(path: str) -> "sqlite3.Connection":
    """Open a retention file for reading (see ``_connect``)."""
    return _connect(path, read_only=True)


def _ncomp(db: "sqlite3.Connection", path: str) -> int:
    """The number of components stored in the file (0 when the file holds no step yet)."""
    row = db.execute("SELECT value FROM meta WHERE key = 'ncomp'").fetchone()
    return row[0] if row else 0


def _check_component(component: Optional[int], ncomp: int, path: str) -> None:
    """Refuse a ``--component`` outside the components the file holds: it would print nothing and exit 0."""
    if component is not None and not (1 <= component <= ncomp):
        raise GcrsimError("--component %d is not in the file: %s has %d component%s (1..%d)"
                          % (component, path, ncomp, "" if ncomp == 1 else "s", ncomp))


def refuse_protected(destination: str, protected: "List[Optional[str]]") -> None:
    """A retention file is emptied (deleted) when it is opened: refuse a destination that is the model or a configuration or filter
    file in use (``GcrsimError``, status 2)."""
    dest = os.path.realpath(destination)
    for other in protected:
        if not other or not os.path.exists(other):
            continue
        same = os.path.realpath(other) == dest
        if not same and os.path.exists(destination):
            try:
                same = os.path.samefile(other, destination)
            except OSError:
                same = False
        if same:
            raise GcrsimError("--retain-file %s is the file %s, which would be deleted: choose another file" % (destination, other))


class SqliteRetention:
    """A mapping ``step -> list of contents`` stored in an SQLite database (the file is created empty on opening)."""

    def __init__(self, path: str):
        self.path = path
        if os.path.isdir(path):
            raise GcrsimError("--retain-file %s is a directory: give a file name" % path)
        try:
            if os.path.exists(path):
                os.remove(path)
            self._db = sqlite3.connect(path)
            self._db.execute(
                "CREATE TABLE strings (step INTEGER NOT NULL, comp INTEGER NOT NULL, idx INTEGER NOT NULL, s TEXT NOT NULL, "
                "PRIMARY KEY (step, comp, idx)) WITHOUT ROWID"
            )
            self._db.execute("CREATE TABLE lexeme (code TEXT PRIMARY KEY, name TEXT)")
            self._db.execute("CREATE TABLE meta (key TEXT PRIMARY KEY, value INTEGER)")
        except (OSError, sqlite3.Error) as exc:
            raise GcrsimError("cannot write the retention file %s: %s (choose a file in a directory that exists and is "
                              "writable)" % (path, exc)) from None
        self._steps: set = set()
        self._ncomp: Optional[int] = None
        self._indexed = False

    @classmethod
    def open(cls, path: str) -> "SqliteRetention":
        """An existing retention file (it is not emptied)."""
        self = cls.__new__(cls)
        self.path = path
        self._db = _connect(path, read_only=False)
        self._steps = {r[0] for r in self._db.execute("SELECT DISTINCT step FROM strings")}
        self._ncomp = _ncomp(self._db, path)
        self._indexed = False
        return self

    def set_lexicon(self, lexicon) -> None:
        """Store the lexemes so that a dump can show the real symbol names."""
        with self._db:
            self._db.executemany("INSERT OR REPLACE INTO lexeme VALUES (?, ?)", list(lexicon.names().items()))

    def __setitem__(self, step: int, contents: List[List[str]]) -> None:
        if self._ncomp is None:
            self._ncomp = len(contents)
            with self._db:
                self._db.execute("INSERT OR REPLACE INTO meta VALUES ('ncomp', ?)", (self._ncomp,))
        rows = [(step, comp, i, s) for comp, content in enumerate(contents) for i, s in enumerate(content)]
        with self._db:
            self._db.executemany("INSERT OR REPLACE INTO strings VALUES (?, ?, ?, ?)", rows)
        self._steps.add(step)

    def __getitem__(self, step: int) -> List[List[str]]:
        if step not in self._steps:
            raise KeyError(step)
        out: List[List[str]] = [[] for _ in range(self._ncomp or 0)]
        for comp, s in self._db.execute("SELECT comp, s FROM strings WHERE step = ? ORDER BY comp, idx", (step,)):
            out[comp].append(s)
        return out

    def get(self, step: int, default: Optional[List[List[str]]] = None) -> Optional[List[List[str]]]:
        return self[step] if step in self._steps else default

    def first_step(self, component: int, string: str) -> Optional[int]:
        """The earliest step whose content holds ``string`` in ``component`` (an index is built on first use)."""
        if not self._indexed:
            with self._db:
                self._db.execute("CREATE INDEX IF NOT EXISTS by_string ON strings (comp, s)")
            self._indexed = True
        row = self._db.execute("SELECT MIN(step) FROM strings WHERE comp = ? AND s = ?", (component, string)).fetchone()
        return row[0]

    def __contains__(self, step: object) -> bool:
        return step in self._steps

    def __iter__(self) -> Iterator[int]:
        return iter(sorted(self._steps))

    def __len__(self) -> int:
        return len(self._steps)

    def close(self) -> None:
        self._db.close()

    @property
    def ncomp(self) -> int:
        """The number of components stored in the file (0 when the file holds no step yet)."""
        return self._ncomp or 0


def dump(path: str, step: Optional[int] = None, component: Optional[int] = None, write=print) -> int:
    """Print the retained contents of a file written with ``--retain-file`` (real symbol names); returns an exit status."""
    db = _read_only(path)
    names = dict(db.execute("SELECT code, name FROM lexeme").fetchall())
    ncomp = _ncomp(db, path)
    _check_component(component, ncomp, path)

    def show(text: str) -> str:
        return "".join(names.get(ch, ch) for ch in text)

    steps = [r[0] for r in db.execute("SELECT DISTINCT step FROM strings ORDER BY step")]
    if step is None:
        write("%s: %d steps retained" % (path, len(steps)))
        for k in steps:
            counts = [0] * ncomp
            for comp, n in db.execute("SELECT comp, COUNT(*) FROM strings WHERE step = ? GROUP BY comp", (k,)):
                counts[comp] = n
            write("  step %d: strings per component %s" % (k, counts))
        return 0
    if step not in steps:
        write("step %d is not in the file" % step)
        return 2
    for comp in range(ncomp):
        if component is not None and comp + 1 != component:
            continue
        write("Component %d:" % (comp + 1))
        for (s,) in db.execute("SELECT s FROM strings WHERE step = ? AND comp = ? ORDER BY idx", (step, comp)):
            write(show(s))
    return 0


def _encode_by_table(db: sqlite3.Connection, text: str) -> str:
    """Replace the multi-character symbols of ``text`` by their internal characters (longest name first)."""
    table = sorted(((name, code) for code, name in db.execute("SELECT code, name FROM lexeme")), key=lambda t: (-len(t[0]), t[0]))
    out, i = [], 0
    while i < len(text):
        for name, code in table:
            if text.startswith(name, i):
                out.append(code)
                i += len(name)
                break
        else:
            out.append(text[i])
            i += 1
    return "".join(out)


def find(path: str, string: str, component: Optional[int] = None, write=print) -> int:
    """Print every step and component of the file that holds ``string`` (real symbol names); returns an exit status."""
    db = _read_only(path)
    ncomp = _ncomp(db, path)
    _check_component(component, ncomp, path)
    encoded = _encode_by_table(db, string)
    rows = db.execute("SELECT step, comp FROM strings WHERE s = ? ORDER BY step, comp", (encoded,)).fetchall()
    rows = [(k, c) for k, c in rows if component is None or c + 1 == component]
    if not rows:
        if component is None:
            write("%r is not in the file" % string)
        else:
            elsewhere = [c + 1 for (c,) in
                         db.execute("SELECT DISTINCT comp FROM strings WHERE s = ? ORDER BY comp", (encoded,))]
            hint = "" if not elsewhere else " (it is in component %s)" % ", ".join(str(c) for c in elsewhere)
            write("%r is not in component %d of the file%s" % (string, component, hint))
        return 2
    for k, c in rows:
        write("step %d, component %d" % (k, c + 1))
    return 0


def trace(path: str, model_path: str, string: str, component: int, write=print) -> int:
    """Print the derivation of ``string`` from the contents in a retention file; needs the model whose run wrote the file."""
    from .engine import Simulator, format_derivation
    from .measures import chain_measures
    from .errors import TraceError
    from .model import parse_model_file
    from .settings import settings_for_model

    model = parse_model_file(model_path)
    store = SqliteRetention.open(path)
    _check_component(component, store.ncomp, path)
    sim = Simulator(model, settings_for_model(model), write=lambda t: None, retain=True, retain_store=store)
    sim.step_no = max(store) if len(store) else 0
    try:
        steps = sim.trace(string, component - 1)
    except TraceError as exc:
        write("cannot trace: %s" % exc)
        return 2
    write("Trace of %r (component %d):" % (string, component))
    measures = chain_measures(model, steps, sim.lexicon.encode(string), component - 1)
    write(format_derivation(steps, None, measures).rstrip("\n"))
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    import argparse
    import sys

    p = argparse.ArgumentParser(prog="gcrsim-retention", description="Show a retention file written with --retain-file.")
    p.add_argument("file", nargs="?", metavar="FILE", help="the retention file (without it this help is shown)")
    p.add_argument("--step", type=int, help="print the strings of this step (default: a summary of all steps)")
    p.add_argument("--component", type=int, help="only this component (1-based; default 1 for --trace)")
    p.add_argument("--find", metavar="STRING", help="list the steps and components that hold this string")
    p.add_argument("--trace", metavar="STRING", help="print the derivation of this string (needs --model)")
    p.add_argument("--model", metavar="MODEL", help="the model file of the run that wrote FILE (for --trace)")
    args = p.parse_args(argv)
    if args.file is None:
        p.print_help()
        return 2
    # a problem with the file or with an argument is reported with the documented status, never as a traceback
    try:
        if args.find is not None:
            return find(args.file, args.find, args.component)
        if args.trace is not None:
            if not args.model:
                p.error("--trace needs --model")
            return trace(args.file, args.model, args.trace, args.component or 1)
        return dump(args.file, args.step, args.component)
    except GcrsimError as exc:
        sys.stderr.write("gcrsim-retention: %s\n" % exc)
        return exc.exit_code
    except KeyboardInterrupt:
        sys.stderr.write("gcrsim-retention: interrupted\n")
        return 130
    except BrokenPipeError:  # a reader that closed first (gcrsim-retention r.db | head): status 1, no traceback
        silence_stdout()
        return 1

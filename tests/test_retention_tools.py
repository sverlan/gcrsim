"""The auxiliary commands report a bad file or a bad option with the documented status, not with a traceback.

``docs/cli.md`` lists the exit statuses: 2 is an error in the model, a setting or the arguments (the message names the
file), 4 a mark with a failing label, and 1 is not among them. A retention file that cannot be written, a file that is
not a retention file and a negative limit used to end the program with a Python traceback and status 1, and an unknown
mark label made ``--fail-on-mark`` silently do nothing while the run looked green.
"""

import sqlite3
import subprocess
import sys

import pytest

from conftest import CLI_ENV, CONVERT, RETENTION, run_py, write_model

# component 1 rewrites and sends the string to component 2, which rewrites it in place
MODEL = """[axioms]
1 = ["S"]

[rules.1]
S -> a S, 2

[rules.2]
S -> S b, 2
"""

MARKED = """[axioms]
1 = ["S"]

[model.components.2.marks]
terminal = '\\A[b]*\\Z'

[rules.1]
S -> b, 2
"""


def retention(*args, cwd):
    """Run ``gcrsim-retention`` in ``cwd``."""
    return subprocess.run([*RETENTION, *args], cwd=str(cwd), env=CLI_ENV, capture_output=True, text=True)


def a_retention_file(tmp_path, steps=2):
    """Write a retention file with a run of MODEL and return its name."""
    write_model(tmp_path / "m.txt", MODEL)
    r = run_py(["m.txt", str(steps), "--trace-marks", "--retain-file", "r.db"], tmp_path)
    assert r.returncode == 0, r.stderr
    return "r.db"


# -- the file the reader gets ---------------------------------------------------------------


def test_a_missing_retention_file_is_a_status_2_message(tmp_path):
    r = retention("nope.db", cwd=tmp_path)
    assert r.returncode == 2, r.stderr
    assert "retention file not found: nope.db" in r.stderr
    assert "Traceback" not in r.stderr and "sqlite3" not in r.stderr


def test_a_database_without_the_retention_tables_names_the_tables_it_has(tmp_path):
    db = sqlite3.connect(tmp_path / "other.db")
    db.execute("CREATE TABLE notes (x TEXT)")
    db.commit()
    db.close()
    for args in (("other.db",), ("other.db", "--find", "S"), ("other.db", "--step", "1")):
        r = retention(*args, cwd=tmp_path)
        assert r.returncode == 2, r.stderr
        assert "other.db is not a retention file" in r.stderr
        assert "its tables are: notes" in r.stderr
        assert "Traceback" not in r.stderr


def test_a_file_that_is_not_a_database_at_all_is_a_status_2_message(tmp_path):
    (tmp_path / "notes.db").write_text("this is not a database\n", encoding="utf-8")
    r = retention("notes.db", cwd=tmp_path)
    assert r.returncode == 2, r.stderr
    assert "cannot read the retention file notes.db" in r.stderr
    assert "Traceback" not in r.stderr


# -- the file a run writes ------------------------------------------------------------------


def test_a_retain_file_that_cannot_be_written_is_a_status_2_message(tmp_path):
    write_model(tmp_path / "m.txt", MODEL)
    r = run_py(["m.txt", "2", "--trace-marks", "--retain-file", "missing/dir/r.db"], tmp_path)
    assert r.returncode == 2, r.stderr
    assert "cannot write the retention file missing/dir/r.db" in r.stderr
    assert "Traceback" not in r.stderr


def test_a_retain_file_that_is_a_directory_is_a_status_2_message(tmp_path):
    write_model(tmp_path / "m.txt", MODEL)
    r = run_py(["m.txt", "2", "--trace-marks", "--retain-file", "."], tmp_path)
    assert r.returncode == 2, r.stderr
    assert "--retain-file . is a directory" in r.stderr
    assert "Traceback" not in r.stderr


# -- the options of the reader --------------------------------------------------------------


def test_a_component_outside_the_file_is_refused_instead_of_printing_nothing(tmp_path):
    name = a_retention_file(tmp_path)
    for component in ("0", "9"):
        r = retention(name, "--step", "1", "--component", component, cwd=tmp_path)
        assert r.returncode == 2, (component, r.stderr)
        assert "--component %s is not in the file" % component in r.stderr
        assert "has 2 components (1..2)" in r.stderr
    # the components the file holds still print
    assert retention(name, "--step", "1", "--component", "2", cwd=tmp_path).returncode == 0


def test_find_names_the_component_it_searched_and_where_the_string_is(tmp_path):
    name = a_retention_file(tmp_path)
    everywhere = retention(name, "--find", "aS", cwd=tmp_path)
    assert everywhere.returncode == 0, everywhere.stderr
    assert "step 1, component 2" in everywhere.stdout
    # S is an axiom of component 1 only, so asking for it in component 2 says where it is
    r = retention(name, "--find", "S", "--component", "2", cwd=tmp_path)
    assert r.returncode == 2
    assert "'S' is not in component 2 of the file (it is in component 1)" in r.stdout
    assert retention(name, "--find", "S", "--component", "1", cwd=tmp_path).returncode == 0

"""The options of a run refuse a value that can never mean anything.

A negative limit used to stop the run at step 0 with "limit max-history=-5 reached" (status 3: a limit that fired), although the
search and the language listing refuse the same value as a mistake in the arguments; and a mark label that no marks table
declares made ``--fail-on-mark`` match nothing, so a check that never fires looked green.
"""

import pytest

from conftest import run_py, write_model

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


# -- the limits of a run --------------------------------------------------------------------


@pytest.mark.parametrize("option", ["--max-step-candidates", "--max-history", "--max-step-accepted",
                                    "--max-retained", "--max-marks"])
def test_a_negative_limit_is_a_usage_error_naming_the_option(option, tmp_path):
    write_model(tmp_path / "m.txt", MODEL)
    r = run_py(["m.txt", "3", option, "-2"], tmp_path)
    assert r.returncode == 2, r.stderr
    assert "%s must be a nonnegative integer, not -2" % option in r.stderr
    assert "Traceback" not in r.stderr


def test_zero_is_still_a_limit(tmp_path):
    write_model(tmp_path / "m.txt", MODEL)
    r = run_py(["m.txt", "3", "--max-history", "0"], tmp_path)
    assert r.returncode == 3
    assert "limit max-history=0 reached" in r.stderr


# -- mark labels ----------------------------------------------------------------------------


def test_an_unknown_mark_label_is_refused_and_the_labels_are_named(tmp_path):
    write_model(tmp_path / "m.txt", MARKED)
    for option in ("--fail-on-mark", "--trace-mark-label", "--stop-on-mark-label"):
        r = run_py(["m.txt", "3", option, "termnal"], tmp_path)
        assert r.returncode == 2, (option, r.stderr)
        assert "%s 'termnal' is not a mark label of this model" % option in r.stderr
        assert "the labels are: terminal" in r.stderr


def test_a_model_without_marks_says_that_the_label_can_never_be_used(tmp_path):
    write_model(tmp_path / "m.txt", MODEL)
    r = run_py(["m.txt", "3", "--fail-on-mark", "unexpected"], tmp_path)
    assert r.returncode == 2, r.stderr
    assert "this model declares no marks" in r.stderr


def test_the_declared_label_and_the_wildcard_still_fire(tmp_path):
    write_model(tmp_path / "m.txt", MARKED)
    for label in ("terminal", "*"):
        r = run_py(["m.txt", "3", "--fail-on-mark", label], tmp_path)
        assert r.returncode == 4, (label, r.stderr)
        assert "label(s) terminal" in r.stderr


def test_a_python_filter_may_mark_any_label(tmp_path):
    """``ctx.mark`` takes the label at run time, so the labels are not checked with a filter in use."""
    write_model(tmp_path / "m.txt", MODEL)
    (tmp_path / "c.py").write_text("components = {1: {'marks': {'mine': r'\\A[abS]*\\Z'}}}\n")
    r = run_py(["m.txt", "3", "--python-filter", "c.py", "--fail-on-mark", "nosuchlabel"], tmp_path)
    assert r.returncode == 0, r.stderr

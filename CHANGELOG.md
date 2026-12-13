# Changelog

All notable changes of each released version are listed here, newest first. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the versions follow [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Fixed

* A retention file that cannot be written (`--retain-file` naming a directory or a missing directory) is a message with status 2,
  not a Python traceback with status 1.
* `gcrsim-retention` answers a missing file, a file that is not an SQLite database and a database without the retention tables with
  status 2 and a message that names the file and the tables it has, instead of a traceback; `--component` outside `1..N` is refused
  instead of printing nothing, and `--find STRING --component C` says which component holds the string.
* A negative `--max-step-candidates`, `--max-history`, `--max-step-accepted`, `--max-marks` or `--max-retained` is an error in the
  arguments (status 2, naming the option), as the search and the language listing already answered it, instead of stopping the run
  at step 0 with "limit max-history=-5 reached".
* A `--fail-on-mark`, `--stop-on-mark-label` or `--trace-mark-label` label that no marks table declares is refused (status 2, the
  labels are listed), instead of silently matching nothing while the run looked green.
* `gcrsim-convert -o` to a path it cannot write answers with status 2 and a message, and a closed pipe on its standard output leaves
  no traceback.

## [0.3.1]

### Added

* An agent skill for AI coding tools, printed by `gcrsim --print-skill`.

### Fixed

* Section names of a model are case-insensitive in every word (`[SYMBOLS.CLASSES]`), as documented.
* A section header with a quoted name (`[model.components.1.marks."My.Label"]`) after a rules block is a header, not a rule.

## [0.3.0]

### Added

* List terminal words with `--language` or `gcrsim.language`, with counts and a completeness outcome.
* The `--format jsonl` header names the declared terminals (`terminals`, or `null`).
* Describe a model with `--describe` or `gcrsim.describe`: rules by kind, insertion-deletion size, symbol roles and control graph, without running it.
* Ranges: `[symbols.ranges]` and `{:X}`, `{:X+1}` in symbols, axioms and rule lines expand one line into many (`max_expanded_rules` limits them).

### Changed

* `{:` now starts a range reference (axioms and symbols included); `\{:` never does, so a regular expression writes a literal `{:` as `\{:`.

## [0.2.0]

### Added

* `--mode` selects the operation; `run` stays the default.
* `word_sep` (a setting; `--word-sep` for `--trace` and replay) separates the symbols of a typed word, as `print_sep` does when printing.
* Replay (`gcrsim MODEL --replay FILE`, or `gcrsim.replay` in Python): checks that a sequence of forms is a derivation of the model.
* Search (`gcrsim MODEL --search WORD`, or `gcrsim.search` in Python): a breadth-first search for a word that prints a shortest derivation, prunes by the terminals when that is sound, and ends with an explicit outcome (found, not found within its bounds, inconclusive; exit status 0, 6, 3).
* `--max-time T` (a limit of the elapsed time, in seconds or with the suffix `s`, `m`, `h`) in run, replay and search.
* The setting `terminals` in `[symbols]` declares the terminal symbols (used by the search; run and replay ignore it).
* Structured derivations: a step of `Simulator.trace` has the symbols of the string, the rule (kind, operands) and the edited part; `--format jsonl` writes a traced derivation as data, one object per step.
* Rule names: a clause `; name: NAME` on a rule line; the name is shown in traces, replay, search notes and the measures, and is the `name` of the rule in `--format jsonl` and in Python. The rule's text is its `notation` (`rule_notation` of a step). (`; name:` after the target is now a clause.)
* Measures of a derivation (steps, longest form, rule use, symbols created and deleted, non-terminals, forms per component): printed after every derivation, `measures` in `--format jsonl`, and `gcrsim.measure`, `Measures` in Python.

### Changed

* The message about a Perl configuration points to `docs/migration.md`.
* **Breaking:** in Python, `Rule.text` is `Rule.notation`.
* **Breaking:** the `--format jsonl` output changed: words are arrays of symbols (with a `_string` form as printed), one schema for every operation (`derivation` and `derivation_step` objects, `mode` in the header, `status` and `steps` in every `end`).

### Fixed

* With `print_sep` and multi-character symbols, headings, step numbers, rule texts and messages are no longer split by the separator.
* `--retain-file` refuses the model, a configuration file or the filter file as its destination (it could overwrite them).

## [0.1.1]

### Changed

* `gcrsim`, `gcrsim-convert` and `gcrsim-retention` started without their file argument show their help (exit status 2); `gcrsim` no
  longer asks for the name of the model.
* A missing model file is reported as `cannot read the model FILE: no such file`, in place of `Bad input filename: FILE !`.
* The message about a Perl configuration names the program `gcrsim`.
* The first model of the README is saved and run from its own file; the examples folder is not part of the installed package.
* The release workflow no longer sets up a cache in the upload job, which has no checkout (this removes a warning).

## [0.1.0]

First release of the Python version of gcrsim. It continues the [Perl simulator](https://github.com/sverlan/gcrsim-perl) with a
new, declarative model notation; models of the Perl version can be converted with `gcrsim-convert`
([docs/migration.md](docs/migration.md)).

### Added

* **The simulator.** Graph-controlled string rewriting: numbered components that hold strings, rules that rewrite a string and send
  the result to a component, insertion-deletion systems (`ins`, `del`, `sub`), plain rules `x->y`, regular-expression rules
  `re(...)`, and `send()`; conditions on a rule (`;permit:`, `;forbid:`, `;permit-any:`), classes of symbols, multi-character symbols,
  and the alphabet. The meaning of a step is in [docs/semantics.md](docs/semantics.md), and the exact specification of the plain
  fragment in [SPEC.md](SPEC.md).
* **The model file.** A TOML document with the rules in their own blocks: `[symbols]`, `[model]`, `[run]`, `[axioms]`, `[rules]`,
  `[rules.N]` ([docs/model-syntax.md](docs/model-syntax.md), [docs/configuration.md](docs/configuration.md)).
* **Filters and marks.** Per-component filters (`forbid`, `require`, `max_count` with symbols, classes and patterns), marks with
  expected strings or expected patterns, and derivations of marked strings
  ([docs/marks-and-derivations.md](docs/marks-and-derivations.md)).
* **Python.** A Python file (`--python-filter`) with a filter function `keep`, functions in the filters and marks of the components,
  and `pure(...)` for the functions that `--streaming` can use; the importable package `gcrsim`
  ([docs/python.md](docs/python.md)).
* **The command line.** Output formats `text`, `perl`, `csv` and `jsonl`, a step-by-step mode (`-i`), `--progress`, `--streaming`,
  limits on the size of a step, retention of the steps in memory or in a file, and `--cross-check`, which checks the plain
  fragment against a reference interpreter ([docs/cli.md](docs/cli.md), [docs/interactive.md](docs/interactive.md),
  [docs/checking.md](docs/checking.md)).
* **Tools.** `gcrsim-convert` (models of the Perl version to the new notation) and `gcrsim-retention` (summaries of kept steps).
* **Examples.** A cookbook with one small model for each kind of grammar, examples of single features, models with a Python file,
  and the research models in [`examples/`](examples/) ([docs/grammars.md](docs/grammars.md),
  [docs/grammar-types.md](docs/grammar-types.md)).

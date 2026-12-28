# /dev/dull · Wruff failure samples

Lint samples for [Wruff](../../README.md), the /dev/dull Ruff wrapper.

These files are deliberately broken lint inputs. Do not import or execute them,
and do not apply automatic fixes: their violations are the test data. The
existing `invalid_syntax.py` sample is preserved.

Run from the repository root using a working installed Wruff:

```sh
wruff packages/wruff/tests/failures -o TEST-wruff-examples.xml -- --isolated
```

Expected with Ruff 0.15.1: exit code **1**, **13** file testcases, **11** failures
and **2** passes. `passing.py` and the opt-in `long_line.py` pass the default
rules. Every other Python file fails. Each failed file has a single JUnit
failure containing all of its raw Ruff diagnostics. Paths are listed on stdout
using pytest-style `PASSED` or `FAILED` statuses and progress percentages. A
separate `FAILURES` section lists every diagnostic code, message and location
for failed files. Statuses are green or red in an interactive terminal.
The XML report retains the complete raw diagnostic objects.

| File | Expected diagnostic |
| --- | --- |
| `invalid_syntax.py` | `invalid-syntax`: unexpected indentation |
| `unused_import.py` | `F401`: unused import |
| `undefined_name.py` | `F821`: undefined name |
| `unused_variable.py` | `F841`: unused local variable |
| `redefined_function.py` | `F811`: function redefinition |
| `undefined_export.py` | `F822`: undefined export |
| `duplicate_dictionary_key.py` | `F601`: duplicate dictionary key |
| `empty_f_string.py` | `F541`: f-string without placeholders |
| `bare_except.py` | `E722`: bare exception handler |
| `late_import.py` | `E402`: import after executable statements |
| `multiple_violations.py` | Two `F401` diagnostics, plus `F821` and `F841` |
| `passing.py` | No violations under default rules |
| `long_line.py` | `E501` only when the caller enables it |

Enable the optional line-length check:

<!-- pyml disable line-length -->
```sh
wruff packages/wruff/tests/failures -o TEST-wruff-examples.xml -- --isolated --extend-select E501
```
<!-- pyml enable line-length -->

Expected: **12** failed files and **1** passing file. The caller can change the
threshold with `--config 'line-length=120'`; Wruff sets no lint policy itself.

Verify caller-owned exclusions:

<!-- pyml disable line-length -->
```sh
wruff packages/wruff/tests/failures -o TEST-wruff-examples.xml -- --isolated --exclude invalid_syntax.py
```
<!-- pyml enable line-length -->

The excluded file should have no testcase. Verify fix prevention with:

```sh
wruff packages/wruff/tests/failures -o TEST-wruff-examples.xml -- --isolated --fix
```

Expected: exit code **2**, all **13** files marked skipped, plus one tooling-error
testcase explaining that `--fix` is rejected. Source files must remain unchanged.

`--isolated` is an explicit caller choice here, making these examples independent
of local Ruff configuration. To exercise your own project's configuration, omit
it. Rule selections or Ruff version changes can change the expected counts.

## Automated integration patterns

`packages/wruff/tests/integration/test_failure_patterns.py` copies these samples to a temporary
folder and invokes real Ruff and Wruff with the same caller options. It verifies:

- Zero diagnostics produce one passing file testcase.
- A single diagnostic produces one failed file testcase.
- Multiple diagnostics remain grouped under one failed file testcase, preserving
  Ruff's complete JSON objects, including codes, messages and locations.
- Ignoring a rule can turn a failing sample into a pass; enabling E501 can turn
  `long_line.py` into a failure.
- Scanning the entire collection produces 13 file results, 11 failures, 2 passes
  and 15 diagnostics under the pinned CI Ruff version (0.15.1).
- Source bytes remain unchanged.

Run these patterns independently:

```sh
python -m pytest packages/wruff/tests/integration/test_failure_patterns.py
```

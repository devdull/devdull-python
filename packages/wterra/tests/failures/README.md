# /dev/dull · Wterra samples

These are deliberately failing Terraform inputs for
[Wterra](../../README.md). Do not apply automatic formatting or fixes.
Run from the workspace root with Terraform and TFLint installed:

```sh
uv run wterra packages/wterra/tests/failures
```

- `passing`: formatted module and variable file with no default TFLint findings.
- `formatting`: `.tf` and `.tfvars` formatting failures.
- `lint`: an unused variable reported by TFLint.
- `syntax`: an unclosed configuration block reported as a file failure.

Every input file has one JUnit testcase in `TEST-wterra.xml`. Multiple
formatting/lint/syntax diagnostics remain grouped under that file. Rule selection
and tool versions can change the lint findings. All source bytes must remain
unchanged.

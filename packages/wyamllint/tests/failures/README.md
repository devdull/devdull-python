# Wyamllint failure samples

These YAML files are deliberately invalid or contain lint violations. The
integration tests copy them before scanning, so the checked-in samples remain
unchanged.

Run them from the repository root:

```sh
wyamllint packages/wyamllint/tests/failures
```

With the included sample set, yamllint reports one passing file and three
failing files (duplicate key, syntax error and trailing spaces). The wrapper
writes one JUnit testcase for every file selected by yamllint's configuration.

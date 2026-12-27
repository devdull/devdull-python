# /dev/dull · Wjson samples

These are intentional JSON validation inputs for [Wjson](../../README.md).
Run from the workspace root:

```sh
uv run wjson packages/wjson/tests/failures
uv run wjson --fail-on-duplicate-keys packages/wjson/tests/failures
uv run wjson --duplicate-keys allow packages/wjson/tests/failures
```

| File | Default result |
| --- | --- |
| `valid.json` | Pass |
| `duplicate_keys.json` | Pass with two warnings; fail in duplicate-key error mode |
| `invalid_syntax.json` | Fail: trailing comma |
| `non_json_constants.json` | Fail: three non-JSON constant values |

The default run produces four file testcases: two passes and two failures.
Duplicate-key error mode produces one pass and three failures. All diagnostics
remain grouped per file. Warning details are retained in JUnit `system-out`;
failures retain their structured diagnostics. Source bytes remain unchanged.

The `allow` policy keeps the default pass/fail counts, with duplicate-key warnings
explicitly noting that enforcement was skipped. The JSON-validation testcase still
passes for `duplicate_keys.json`, and its JUnit `system-out` retains the reason.

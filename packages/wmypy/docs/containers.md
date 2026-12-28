# /dev/dull · Containers

The suite image includes all ten wrappers and their backends, including Terraform,
TFLint and Checkov. Python 3.11, 3.12, 3.13 and 3.14 each have a separate image.
The default command is `devdull run --output-dir /reports`, scanning `/workspace`
with the usual tool defaults and producing separate JUnit XML reports.

## Build and run locally

From the repository root:

```sh
docker build --build-arg PYTHON_VERSION=3.11 \
  --build-arg SUITE_VERSION=0.1.0 -t dev-dull:py3.11 .
```

From the project you want to check, on macOS or Linux:

```sh
mkdir -p ../dull-reports
docker run --rm --user "$(id -u):$(id -g)" \
  --mount "type=bind,src=$(pwd),dst=/workspace,readonly" \
  --mount "type=bind,src=$(cd ../dull-reports && pwd),dst=/reports" \
  dev-dull:py3.11
```

PowerShell, from the project directory:

```powershell
$reports = New-Item -ItemType Directory -Force ../dull-reports
docker run --rm `
  --mount "type=bind,src=$($PWD.Path),dst=/workspace,readonly" `
  --mount "type=bind,src=$($reports.FullName),dst=/reports" `
  dev-dull:py3.11
```

Create the reports directory first and keep it outside the scanned project.
The image runs as a non-root user; `--user` on Linux/macOS gives report files
your local ownership. The project mount is read-only and reports go into the
writable `/reports` mount. Use an absolute host path for either mount if needed.

Reports include:

- `TEST-wruff.xml`, `TEST-wjson.xml`, `TEST-wterraform.xml`
- `TEST-wyamllint.xml`, `TEST-wbandit.xml`, `TEST-wpymarkdown.xml`
- `TEST-wcodespell.xml`, `TEST-wpysentry.xml`, `TEST-wcheckov.xml`
- `TEST-wpylint.xml`, `TEST-wmypy.xml`, `TEST-wtomllint.xml`

Existing report files are replaced on subsequent runs. The container exits
**0** for success,
**1** for findings and **2** for unavailable tools or execution errors.

To select checkers, append a replacement command to the same `docker run`:

```text
dev-dull:py3.11 run wruff wjson wterraform --output-dir /reports --jobs 1
```

To inspect capabilities without scanning:

```sh
docker run --rm dev-dull:py3.11 list --json
```

For standalone options, replace the entry point and supply the wrapper's report
path explicitly. For example, from the project directory:

```sh
docker run --rm --user "$(id -u):$(id -g)" --entrypoint wruff \
  --mount "type=bind,src=$(pwd),dst=/workspace,readonly" \
  --mount "type=bind,src=$(cd ../dull-reports && pwd),dst=/reports" \
  dev-dull:py3.11 . --ignore F841 -o /reports/TEST-wruff.xml
```

Configuration files in the mounted project are discovered normally. Wpysentry
requires a supported Python dependency project and network access to its audit
sources; a missing project or an incomplete audit is reported as a tooling error.
TFLint's bundled Terraform rules are included. Project-specific provider plugins
must be supplied separately, for example through a mounted plugin directory and
`TFLINT_PLUGIN_DIR`; the image does not run `tflint --init` against the project.
Only package sources and build metadata enter the build context. The runtime
contains installed packages rather than editable checkouts or development tools.
Bundled third-party tools retain their own licences.

## CI and GitHub Container Registry

The [CI workflow](../.github/workflows/ci.yml) builds and smoke-tests an image for
each Python version after the test matrix passes. It checks a read-only project
mount, host-written JUnit reports and a failing scan's exit status. These smoke
scans cover nine checkers without requiring a live dependency audit service.
All ten checkers' declared dependencies are checked during the image build.

Every successful build uploads a Linux AMD64 Docker archive alongside the wheel
artifacts. For example:

```sh
docker load --input dev-dull-v0.1.0-py3.11-linux-amd64.tar.gz
```

A manual workflow run with `create_release: true` also publishes Linux AMD64 and
ARM64 images to GHCR and attaches the AMD64 archives to the GitHub release.
Publishing uses the workflow's `GITHUB_TOKEN` with `packages: write`.
For this repository, all images use the `ghcr.io/dullcheck/` prefix. Python
3.11 receives these equivalent references:

| Reference | Meaning |
| --- | --- |
| `wuff-dev:v0.1.0-py3.11` | Release and Python version in the tag |
| `wuff-dev:py3.11` | Most recent Python 3.11 release |
| `wuff-dev-py3.11:v0.1.0` | Python version in the image name |
| `wuff-dev-py3.11:latest` | Most recent release of that named image |

After publishing, replace `dev-dull:py3.11` in the run examples with a GHCR
reference. Repository owners control package visibility in GitHub; make the
packages public for anonymous pulls, or authenticate with `docker login ghcr.io`
for private access. Forks publish under their own lower-case repository name.
Normal pushes and pull requests build and test without publishing images.

## Change Log

### 1.0.0-rc.1

- Initial release candidate

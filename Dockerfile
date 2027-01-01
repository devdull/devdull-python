# syntax=docker/dockerfile:1
ARG PYTHON_VERSION=3.14
ARG UV_VERSION=0.13.10
FROM ghcr.io/astral-sh/uv:${UV_VERSION} AS uv

FROM python:${PYTHON_VERSION}-slim-bookworm AS build
ARG TARGETARCH
ARG TERRAFORM_VERSION=1.17.2
ARG TFLINT_VERSION=0.66.0
ARG CHECKOV_VERSION=3.4.18
ENV UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_COMPILE_BYTECODE=1
COPY --from=uv /uv /usr/local/bin/uv
RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates curl unzip \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /tmp/native-tools
RUN case "$TARGETARCH" in amd64|arm64) ;; *) exit 1 ;; esac \
    && curl -fsSLO "https://releases.hashicorp.com/terraform/${TERRAFORM_VERSION}/terraform_${TERRAFORM_VERSION}_linux_${TARGETARCH}.zip" \
    && curl -fsSLO "https://releases.hashicorp.com/terraform/${TERRAFORM_VERSION}/terraform_${TERRAFORM_VERSION}_SHA256SUMS" \
    && grep " terraform_${TERRAFORM_VERSION}_linux_${TARGETARCH}.zip$" "terraform_${TERRAFORM_VERSION}_SHA256SUMS" | sha256sum --check --strict \
    && unzip "terraform_${TERRAFORM_VERSION}_linux_${TARGETARCH}.zip" terraform -d /usr/local/bin \
    && mkdir -p /usr/share/licenses/terraform /usr/share/licenses/tflint \
    && unzip "terraform_${TERRAFORM_VERSION}_linux_${TARGETARCH}.zip" LICENSE.txt -d /usr/share/licenses/terraform \
    && curl -fsSL -o tflint.zip "https://github.com/terraform-linters/tflint/releases/download/v${TFLINT_VERSION}/tflint_linux_${TARGETARCH}.zip" \
    && curl -fsSL -o checksums.txt "https://github.com/terraform-linters/tflint/releases/download/v${TFLINT_VERSION}/checksums.txt" \
    && grep " tflint_linux_${TARGETARCH}.zip$" checksums.txt | sed 's/tflint_linux_.*\.zip$/tflint.zip/' | sha256sum --check --strict \
    && unzip tflint.zip tflint -d /usr/local/bin \
    && curl -fsSL -o /usr/share/licenses/tflint/LICENSE "https://raw.githubusercontent.com/terraform-linters/tflint/v${TFLINT_VERSION}/LICENSE"
RUN UV_PYTHON_DOWNLOADS=automatic UV_PYTHON_INSTALL_DIR=/opt/checkov-python \
    UV_TOOL_DIR=/opt/checkov-tools UV_TOOL_BIN_DIR=/usr/local/bin \
    uv tool install --managed-python --python 3.13 "checkov==${CHECKOV_VERSION}"
WORKDIR /build
COPY pyproject.toml uv.lock LICENSE ./
COPY packages/ ./packages/
RUN uv sync --frozen --all-packages --no-dev --no-editable

FROM python:${PYTHON_VERSION}-slim-bookworm AS runtime
ARG PYTHON_VERSION
ARG SUITE_VERSION=development
LABEL org.opencontainers.image.title="/dev/dull suite" \
      org.opencontainers.image.description="Read-only code audits with per-file JUnit reports" \
      org.opencontainers.image.licenses="MIT" \
      org.opencontainers.image.source="https://github.com/dullcheck/wuff-dev" \
      org.opencontainers.image.version="${SUITE_VERSION}-py${PYTHON_VERSION}"
RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates diffutils git \
    && rm -rf /var/lib/apt/lists/* \
    && mkdir -p /workspace /reports \
    && chown 65532:65532 /workspace /reports
COPY --from=build /opt/venv /opt/venv
COPY --from=build /usr/local/bin/terraform /usr/local/bin/terraform
COPY --from=build /usr/local/bin/tflint /usr/local/bin/tflint
COPY --from=build /opt/checkov-python /opt/checkov-python
COPY --from=build /opt/checkov-tools /opt/checkov-tools
RUN ln -s /opt/checkov-tools/checkov/bin/checkov /usr/local/bin/checkov
COPY --from=build /usr/share/licenses/ /usr/share/licenses/
COPY LICENSE /usr/share/licenses/dev-dull/LICENSE
ENV PATH="/opt/venv/bin:${PATH}" \
    PYTHONUTF8=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    CHECKPOINT_DISABLE=1 \
    RUFF_CACHE_DIR=/tmp/ruff-cache \
    XDG_CACHE_HOME=/tmp/cache \
    HOME=/tmp
RUN python -c "from devdull.orchestrator.discovery import discover; tools = discover(); assert tools and all(not tool.problem for tool in tools), tools" \
    && terraform --version \
    && tflint --version \
    && checkov --version
WORKDIR /workspace
USER 65532:65532
ENTRYPOINT ["devdull-python"]
CMD ["--check", "--output-dir", "/reports"]

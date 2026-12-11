# syntax=docker/dockerfile:1

# Omni is the upstream Hermes Agent image plus the command-line tools Omni uses.
# Upstream's entrypoint, supervisor and runtime user are kept as they are.
# CI passes the digest it tested, so the published image never uses an untested base.
ARG HERMES_IMAGE=nousresearch/hermes-agent:latest
FROM ${HERMES_IMAGE}

ARG TARGETARCH
SHELL ["/bin/bash", "-o", "pipefail", "-c"]

# GitHub CLI and Google Cloud CLI come from their vendors' apt repositories.
RUN apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates curl gnupg jq \
 && install -d -m 0755 /etc/apt/keyrings \
 && curl -fsSL https://cli.github.com/packages/githubcli-archive-keyring.gpg \
      -o /etc/apt/keyrings/githubcli-archive-keyring.gpg \
 && chmod go+r /etc/apt/keyrings/githubcli-archive-keyring.gpg \
 && echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/githubcli-archive-keyring.gpg] https://cli.github.com/packages stable main" \
      > /etc/apt/sources.list.d/github-cli.list \
 && curl -fsSL https://packages.cloud.google.com/apt/doc/apt-key.gpg \
      | gpg --dearmor -o /etc/apt/keyrings/cloud.google.gpg \
 && echo "deb [signed-by=/etc/apt/keyrings/cloud.google.gpg] https://packages.cloud.google.com/apt cloud-sdk main" \
      > /etc/apt/sources.list.d/google-cloud-sdk.list \
 && apt-get update \
 && apt-get install -y --no-install-recommends gh google-cloud-cli \
 && rm -rf /var/lib/apt/lists/*

# Google Workspace CLI: Google's manual install. Google publishes no versioned URL
# and no checksum, so the weekly rebuild is what picks up a new release.
RUN case "${TARGETARCH}" in \
      amd64) gwscli_platform=linux ;; \
      arm64) gwscli_platform=linux_arm64 ;; \
      *) echo "unsupported architecture: ${TARGETARCH}" >&2; exit 1 ;; \
    esac \
 && curl -fsSL "https://dl.google.com/workspace-cli/${gwscli_platform}/gwscli" -o /usr/local/bin/gwscli \
 && chmod 0755 /usr/local/bin/gwscli \
 && install -d /usr/local/share/doc/gwscli \
 && curl -fsSL https://dl.google.com/workspace-cli/README.md -o /usr/local/share/doc/gwscli/README.md \
 && curl -fsSL https://dl.google.com/workspace-cli/NOTICES.txt -o /usr/local/share/doc/gwscli/NOTICES.txt

# Coder CLI: upstream's install script, which installs the latest stable release.
RUN curl -fsSL https://coder.com/install.sh | sh

# Oracle Cloud CLI: Oracle's installer, which builds its own virtualenv under /opt/oci-cli.
RUN curl -fsSL https://raw.githubusercontent.com/oracle/oci-cli/master/scripts/install/install.sh -o /tmp/install-oci-cli.sh \
 && bash /tmp/install-oci-cli.sh --accept-all-defaults \
      --install-dir /opt/oci-cli --exec-dir /usr/local/bin --script-dir /opt/oci-cli/scripts \
 && rm -f /tmp/install-oci-cli.sh

# Cloudflare CLI: upstream's npm install. The image's own npm prefix is not on PATH,
# so --prefix puts the cf command in /usr/local/bin. npm skips the install script of
# workerd, the local Workers runtime, which only `cf dev` needs.
RUN npm install --global --prefix /usr/local cf \
 && npm cache clean --force

# The Omni app plugin: iPhone notifications through Apple's push service, and jobs scheduled
# from app chats delivered to Bot Chat. Hermes loads a platform plugin from /opt/hermes/plugins
# without `hermes plugins enable`. Its one dependency goes into Hermes's own environment, so
# Hermes builds no separate plugin environment on the data volume. Keep the version range
# equal to python_dependencies in plugins/omni-push/plugin.yaml.
COPY plugins/omni-push /opt/hermes/plugins/omni-push
RUN /opt/hermes/tools/uv-*/uv pip install --python /opt/hermes/.venv/bin/python --no-cache "kalyke-apns>=1.5,<1.6"

# Omni's own skills sit beside Hermes's bundled skills. Hermes copies bundled skills to the data
# volume on every start and updates a copy when the image's version changes, unless it was edited
# there. managed/config.yaml cannot list an image folder in skills.external_dirs instead, because
# Hermes reads skill settings only from the config.yaml on the volume.
COPY skills/gwscli-accounts /opt/hermes/skills/productivity/gwscli-accounts

# uv and uvx ship in the upstream image but are not on PATH. Link them into /usr/local/bin,
# as upstream links its own node, npm and rg.
RUN ln -s /opt/hermes/tools/uv-*/uv /opt/hermes/tools/uv-*/uvx /usr/local/bin/

# Tools Omni installs for itself go to the data volume, the only place an image update keeps.
# Each variable is its installer's documented setting; /opt/data/.local/bin is already on Omni's PATH.
# uv tools run on uv's own Python on the volume, so a new Python in the image cannot break them.
ENV NPM_CONFIG_PREFIX=/opt/data/.local \
    UV_TOOL_DIR=/opt/data/.local/share/uv/tools \
    UV_TOOL_BIN_DIR=/opt/data/.local/bin \
    UV_PYTHON_PREFERENCE=only-managed \
    UV_PYTHON_INSTALL_DIR=/opt/data/.local/share/uv/python \
    PIPX_HOME=/opt/data/.local/share/pipx \
    PIPX_BIN_DIR=/opt/data/.local/bin \
    GOBIN=/opt/data/.local/bin \
    CARGO_INSTALL_ROOT=/opt/data/.local

# Settings the repository owns. Hermes reads /etc/hermes/config.yaml as its managed
# scope: these keys win over the config file on the data volume.
COPY --chmod=0644 managed/config.yaml /etc/hermes/config.yaml

# Upstream copies this file to the data volume on first boot only, when the volume
# has no SOUL.md yet.
COPY --chmod=0644 SOUL.md /opt/hermes/docker/SOUL.md

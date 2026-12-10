# Omni-Agent

Omni is a personal assistant built on [Hermes Agent](https://github.com/NousResearch/hermes-agent). This repository packages it as one container image and one docker compose snippet.

The host installs nothing. It adds the snippet to its compose file and a few keys to its `.env`, and Watchtower replaces the container whenever a new image is published.

## What is in the repository

| File | Purpose |
|---|---|
| `Dockerfile` | Extends the upstream `nousresearch/hermes-agent` image with the command-line tools Omni uses. |
| `managed/config.yaml` | The settings this repository owns. The image installs it as Hermes's managed scope, so these keys win over the config file on the data volume. |
| `SOUL.md` | Omni's permanent instructions. Hermes copies it to the data volume on first boot. |
| `docker-compose.snippet.yml` | The service definition the host appends to its compose file. |
| `tests/smoke-test.sh` | Builds the image, boots it and checks the behaviour described below. |
| `.github/workflows/build.yaml` | Builds for amd64 and arm64, runs the smoke test, then publishes `ghcr.io/nyc-design/omni-agent`. |

The image adds `gh`, `jq`, `gcloud`, `gwscli` (Google's Workspace CLI), `coder` and `oci`. The upstream image already has git, curl, ripgrep, Node, uv, Chromium and ffmpeg. No credential is built into the image.

## Deploying

### Requirements on the host

- Docker Compose with Traefik (an `le` certificate resolver on the `websecure` entrypoint) and Watchtower in label mode.
- Tailscale. Omni is reachable only from the tailnet, because Hermes allows username/password sign-in on a VPN but not on the public internet.
- An OpenAI-compatible inference endpoint and a key for it.

### Host `.env` keys

| Key | Example | Meaning |
|---|---|---|
| `OMNI_HOST` | `omni.example.com` | Hostname of the Webapp. Its DNS record points at the host's Tailscale address. |
| `OMNI_LLM_BASE_URL` | `https://llm.example.com/v1` | Inference endpoint, ending in `/v1`. |
| `OMNI_LLM_API_KEY` | | A key used only by Omni, so its usage can be told apart. |
| `OMNI_MODEL` | `omni` | Optional. Model or routing-combo name. Defaults to `omni`. |
| `OMNI_TRUSTED_PROXY` | `172.18.0.0/16` | Subnet of the Docker network that Traefik and Omni share. |
| `OMNI_WEBAPP_USERNAME` | `owner` | Sign-in name. |
| `OMNI_WEBAPP_PASSWORD` | | Sign-in password. Generate with `openssl rand -base64 24`. |
| `OMNI_WEBAPP_SESSION_SECRET` | | Signs sign-in sessions. Generate with `openssl rand -base64 32`. |
| `OMNI_TIMEZONE` | `Europe/Berlin` | IANA timezone. Schedules such as "every day at 8" are read in it. |
| `OMNI_CLOUDFLARE_API_TOKEN` | | Optional. A Cloudflare API token; see [Cloudflare](#cloudflare). |

Find the subnet for `OMNI_TRUSTED_PROXY` with `docker network inspect <network> --format '{{(index .IPAM.Config 0).Subnet}}'`.

Compose expands `$` inside `.env` values. Put a value that contains `$` in single quotes.

### First start

1. Create the data directory: `sudo mkdir -p /opt/coder-stack/omni-data`. The container gives it to its own unprivileged user on start.
2. Add the keys above to the host `.env`.
3. Append `docker-compose.snippet.yml` to the host compose file and run `docker compose up -d omni`.
4. Open `https://<OMNI_HOST>` from a device on the tailnet and sign in.

The first boot takes about a minute, because Hermes installs its bundled skills onto the empty volume.

### Signing the tools in

Each tool keeps its sign-in in its usual place under the home directory. Hermes runs tools with `HOME=/opt/data/home`, which is on the data volume, so a sign-in is done once and survives every update. Run each sign-in as the `hermes` user with that home:

```bash
docker exec -it -u hermes -e HOME=/opt/data/home omni gh auth login
docker exec -it -u hermes -e HOME=/opt/data/home omni gcloud auth login --no-launch-browser
docker exec -it -u hermes -e HOME=/opt/data/home omni gwscli auth login --bundle=readonly
docker exec -it -u hermes -e HOME=/opt/data/home omni coder login https://<coder host>
docker exec -it -u hermes -e HOME=/opt/data/home omni oci setup config
```

`gwscli` first needs an OAuth client: see `/usr/local/share/doc/gwscli/README.md` in the container. Start with the read-only bundle. Google's scope for creating Gmail drafts also allows sending, so "draft but never send" rests on Omni's own rule to ask first, not on Google.

A token for one of these tools does not belong in the compose file. Hermes removes the names it knows, `GH_TOKEN` among them, from the environment of the commands Omni runs, so `gh` would not see it. Sign the tool in instead.

### Cloudflare

Omni reaches Cloudflare through Cloudflare's own hosted MCP server (`https://mcp.cloudflare.com/mcp`), which covers the whole Cloudflare API. `managed/config.yaml` registers the server, and `OMNI_CLOUDFLARE_API_TOKEN` in the host `.env` is the token it sends.

The token's permissions are Omni's permissions, so create a narrow one in the Cloudflare dashboard under My Profile, API Tokens. For DNS only, the "Edit zone DNS" template limited to the one zone is enough. Do not turn on Client IP Address Filtering for the token, because Cloudflare's MCP server does not accept such tokens.

Without the key Omni starts normally and has no Cloudflare access.

### Secrets

Secrets reach the container as environment variables from the host `.env`. Hermes removes its own secret names from the environment of every command Omni runs, and the snippet uses those names (`HERMES_MODEL_API_KEY`, `HERMES_PROVIDER_CLOUDFLARE_API_KEY`) for that reason. The smoke test checks that neither appears.

This stops a secret from turning up in the output of `env` or being inherited by a script. It is not a wall. Omni's commands run as the same user as Hermes, so a command that sets out to read the Hermes process's environment can. Give Omni only tokens whose full permissions you accept it using.

## What survives a restart

Everything Omni must keep is in one directory: `/opt/data` in the container, which is `/opt/coder-stack/omni-data` on the host. It holds memory, sessions, skills, scheduled jobs and their notepads, `SOUL.md`, `config.yaml`, plugins and the tool sign-ins.

The directory is a bind mount, so `docker compose down -v` does not delete it. Replacing the container, which is what Watchtower does, leaves it untouched. The smoke test checks exactly this: it removes the container, starts a new one on the same volume, and looks for a scheduled job, a memory file, a config change, a tool credential and an edit to `SOUL.md`.

Never run two Omni containers on the same data directory.

### Backup

The data directory lives on one disk. `docker exec omni hermes backup` writes a consistent zip archive while Omni is running, and `-o <path>` chooses where. Copy the archive off the host; an automatic off-host backup is not set up yet.

## Changing how Omni behaves

There are three places, and each has one owner.

**`managed/config.yaml` belongs to this repository.** It pins the inference endpoint, the Webapp, the timezone, agent-created schedules, the rules for unattended runs, Tool Search and the Cloudflare MCP server. Change it with a pull request. `hermes config set` refuses these keys, and `docker exec omni hermes config` lists them.

**`/opt/data/config.yaml` belongs to Omni and its owner.** Every key that the managed file does not pin can be changed there, from the Webapp or with `hermes config set`.

**`SOUL.md` is seeded once.** After the first boot the copy on the volume is the one in use, and an image update does not overwrite it, so Omni and its owner can refine it. To take the repository's version again, delete `/opt/coder-stack/omni-data/SOUL.md` and restart the container.

### MCP servers

Omni or its owner adds an MCP server with `hermes mcp add`, which writes to `/opt/data/config.yaml`. Only a server that every deployment should have, such as Cloudflare, belongs in `managed/config.yaml`.

MCP tools do not fill the prompt. Hermes's Tool Search (`tools.tool_search.enabled: "on"`, pinned in `managed/config.yaml`) leaves the descriptions of MCP and plugin tools out of each request. The model gets three small tools instead, to search for a tool, read its description and call it. A short list of tool names is still included; `tools.tool_search.listing_max_tokens` (default 4000) caps its size and can be lowered on the volume.

## Updates

A push to `main` and a weekly scheduled run each build the image on native amd64 and arm64 runners. The smoke test must pass before anything is published. The weekly run rebuilds every layer, which is how a new Hermes release or tool version arrives; it publishes on exactly the upstream digest the test ran against. Hermes migrates the config file on the volume itself when its format changes, and keeps a backup.

When the container is stopped, Hermes gives a chat turn in progress 60 seconds to finish (`agent.restart_drain_timeout`), and the snippet's `stop_grace_period` allows 90. Watchtower has its own stop timeout, `WATCHTOWER_TIMEOUT`. If the host's Watchtower uses a shorter one, an update can still cut a turn short.

Create one-time scheduled jobs with catch-up on, as `SOUL.md` tells Omni to. Hermes drops a one-time job that is more than two minutes late, and an update at the wrong moment would otherwise lose it.

To roll back, set the image tag in the compose file to an earlier `sha-<commit>` tag.

## Inference

Omni talks to any OpenAI-compatible endpoint. `OMNI_MODEL` is sent as the model name with every request, so a router that selects a routing rule by name can be given a rule called `omni`.

If the endpoint is a proxy that compresses context and leaves retrieval markers in it, give Omni that proxy's retrieval tool as an MCP server, or point `OMNI_LLM_BASE_URL` at the router behind the proxy.

## Development

```bash
tests/smoke-test.sh                               # build, then test
OMNI_TEST_IMAGE=omni-agent:dev tests/smoke-test.sh   # test an image you already built
```

The test needs Docker. It takes about three minutes once the image is built, uses throwaway values and never contacts an inference endpoint.

A tool belongs in the `Dockerfile` when Omni uses it regularly and it needs a system install. Omni runs everything else with `npx` or `uvx`.

This repository is public. Keep hostnames, names, addresses and every other personal detail in the host `.env`, not here.

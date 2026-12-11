# Omni-Agent

Omni is a personal assistant built on [Hermes Agent](https://github.com/NousResearch/hermes-agent). This repository packages it as one container image and one docker compose snippet.

The host installs nothing. It adds the snippet to its compose file with its own values, and Watchtower replaces the container whenever a new image is published.

## What is in the repository

| File | Purpose |
|---|---|
| `Dockerfile` | Extends the upstream `nousresearch/hermes-agent` image with the command-line tools Omni uses. |
| `managed/config.yaml` | The settings this repository owns. The image installs it as Hermes's managed scope, so these keys win over the config file on the data volume. |
| `SOUL.md` | Omni's permanent instructions. Hermes copies it to the data volume on first boot. |
| `docker-compose.snippet.yml` | The service definition the host appends to its compose file. |
| `tests/smoke-test.sh` | Builds the image, boots it and checks the behaviour described below. |
| `.github/workflows/build.yaml` | Builds for amd64 and arm64, runs the smoke test, then publishes `ghcr.io/nyc-design/omni-agent`. |

The image adds `gh`, `jq`, `gcloud`, `gwscli` (Google's Workspace CLI), `cf` (Cloudflare's CLI), `coder` and `oci`. The upstream image already has git, curl, ripgrep, Node, uv, Chromium and ffmpeg. No credential is built into the image.

## Deploying

### Requirements on the host

- Docker Compose with Traefik (an `le` certificate resolver on the `websecure` entrypoint) and Watchtower in label mode.
- Tailscale. Omni is reachable only from the tailnet, because Hermes allows username/password sign-in on a VPN but not on the public internet.
- An OpenAI-compatible inference endpoint and a key for it.

### Values to set

Every value, secrets included, is written directly in the compose block, so the host needs no `.env` file. Keep the host's compose file private. The snippet holds example values; replace these on the host:

| Line in the block | Example | Meaning |
|---|---|---|
| `OMNI_LLM_BASE_URL` | `https://llm.example.com/v1` | Inference endpoint, ending in `/v1`. |
| `OMNI_MODEL` | `omni` | Model or routing-combo name. |
| `OMNI_PUBLIC_URL` and the Traefik `Host(...)` label | `omni.example.com` | Hostname of the Webapp. Its DNS record points at the host's Tailscale address. |
| `OMNI_TRUSTED_PROXY` | `172.18.0.0/16` | Subnet of the Docker network that Traefik and Omni share. |
| `HERMES_DASHBOARD_BASIC_AUTH_USERNAME` | `owner` | Sign-in name. |
| `OMNI_TIMEZONE` | `Europe/Berlin` | IANA timezone. Schedules such as "every day at 8" are read in it. |
| `HERMES_MODEL_API_KEY` | `replace-with-the-inference-key` | A key for the inference endpoint used only by Omni, so its usage can be told apart. |
| `HERMES_DASHBOARD_BASIC_AUTH_PASSWORD` | `replace-with-the-sign-in-password` | Sign-in password. |
| `HERMES_DASHBOARD_BASIC_AUTH_SECRET` | `replace-with-a-random-secret` | Signs sign-in sessions. Generate with `openssl rand -hex 32`. |
| `CLOUDFLARE_API_TOKEN` | `""` | Optional. A Cloudflare API token; see [Cloudflare](#cloudflare). |

Find the subnet for `OMNI_TRUSTED_PROXY` with `docker network inspect <network> --format '{{(index .IPAM.Config 0).Subnet}}'`.

Compose expands `$` in the compose file. Write a value that contains `$` with `$$` instead.

### First start

1. Append `docker-compose.snippet.yml` to the host compose file and replace the example values.
2. Point the DNS record for the Webapp hostname at the host's Tailscale address.
3. Run `docker compose up -d omni`.
4. Open the Webapp hostname from a device on the tailnet and sign in.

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

Omni manages Cloudflare with `cf`, Cloudflare's own command-line tool, which covers the whole Cloudflare API. There are two ways to sign it in.

**An API token.** Write a token into the compose block as `CLOUDFLARE_API_TOKEN`, which `cf` reads. The token's permissions are Omni's permissions, so create a narrow one in the Cloudflare dashboard under My Profile, API Tokens. For DNS only, the "Edit zone DNS" template limited to the one zone is enough. A token limited to one zone is the narrowest access Cloudflare offers, so prefer it.

**A sign-in.** Leave the token out and run `docker exec -it -u hermes -e HOME=/opt/data/home omni cf auth login --no-browser`. `cf` prints a link to approve in a browser and keeps the sign-in on the data volume. `--scopes` chooses which OAuth scopes it asks for.

Check either with `docker exec -u hermes -e HOME=/opt/data/home omni cf auth whoami`.

### Secrets

Hermes removes its own secret names from the environment of every command Omni runs, and the snippet uses such a name for the model key (`HERMES_MODEL_API_KEY`) for that reason. The smoke test checks that the model key and the Webapp secrets do not reach a command, and that the Cloudflare token does, because `cf` needs it.

This stops a secret from turning up in the output of `env` or being inherited by a script. It is not a wall. Omni's commands run as the same user as Hermes, so a command that sets out to read the Hermes process's environment can. Give Omni only tokens whose full permissions you accept it using.

## What survives a restart

Everything Omni must keep is in one directory: `/opt/data` in the container, which is `./omni` next to the host's compose file. Compose creates it on first start, and the container gives it to its own unprivileged user. It holds memory, sessions, skills, scheduled jobs and their notepads, `SOUL.md`, `config.yaml`, plugins and the tool sign-ins.

The directory is a bind mount, so `docker compose down -v` does not delete it. Replacing the container, which is what Watchtower does, leaves it untouched. The smoke test checks exactly this: it removes the container, starts a new one on the same volume, and looks for a scheduled job, a memory file, a config change, a tool credential and an edit to `SOUL.md`.

Never run two Omni containers on the same data directory.

### Backup

The data directory lives on one disk. `docker exec omni hermes backup` writes a consistent zip archive while Omni is running, and `-o <path>` chooses where. Copy the archive off the host; an automatic off-host backup is not set up yet.

## Changing how Omni behaves

There are three places, and each has one owner.

**`managed/config.yaml` belongs to this repository.** It pins the inference endpoint, the Webapp, the timezone, agent-created schedules, the rules for unattended runs and Tool Search. Change it with a pull request. `hermes config set` refuses these keys, and `docker exec omni hermes config` lists them.

**`/opt/data/config.yaml` belongs to Omni and its owner.** Every key that the managed file does not pin can be changed there, from the Webapp or with `hermes config set`.

**`SOUL.md` is seeded once.** After the first boot the copy on the volume is the one in use, and an image update does not overwrite it, so Omni and its owner can refine it. To take the repository's version again, delete `/opt/coder-stack/omni-data/SOUL.md` and restart the container.

### MCP servers

Omni or its owner adds an MCP server with `hermes mcp add`, which writes to `/opt/data/config.yaml`. The repository ships none: every bundled integration is a command-line tool.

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

This repository is public. The snippet holds example hostnames and an example timezone; the real ones are written into the host's compose file, not here.

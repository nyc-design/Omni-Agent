# Omni-Agent

Omni is a personal assistant built on [Hermes Agent](https://github.com/NousResearch/hermes-agent). This repository packages it as one container image and one docker compose snippet.

The host installs nothing. It adds the snippet to its compose file with its own values, and Watchtower replaces the container whenever a new image is published.

## What is in the repository

| File | Purpose |
|---|---|
| `Dockerfile` | Extends the upstream `nousresearch/hermes-agent` image with the command-line tools Omni uses, and points the tools Omni installs for itself at the data volume. |
| `managed/config.yaml` | The settings this repository owns. The image installs it as Hermes's managed scope, so these keys win over the config file on the data volume. |
| `SOUL.md` | Omni's permanent instructions. Hermes copies it to the data volume on first boot. |
| `skills/` | Omni's own skills, which Hermes loads when a task needs one. The image installs them beside Hermes's bundled skills, so every update brings the current version to the volume. |
| `plugins/omni-push/` | The Hermes plugin for the Omni iPhone app. It sends notifications and delivers scheduled results to Bot Chat; see [iPhone notifications](#iphone-notifications). |
| `docker-compose.snippet.yml` | The service definition the host appends to its compose file. |
| `tests/smoke-test.sh` | Builds the image, boots it and checks the behaviour described below. |
| `.github/workflows/build.yaml` | Builds for amd64 and arm64, runs the smoke test, then publishes `ghcr.io/nyc-design/omni-agent`. |

The image adds `gh`, `jq`, `gcloud`, `gwscli` (Google's Workspace CLI), `cf` (Cloudflare's CLI), `coder` and `oci`. The upstream image already has git, curl, ripgrep, Node, uv, Chromium and ffmpeg; the image puts upstream's `uv` and `uvx` on PATH. No credential is built into the image. Omni adds further tools itself; see [Tools Omni installs for itself](#tools-omni-installs-for-itself).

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
| `HERMES_PROVIDER_APNS_API_KEY`, `OMNI_PUSH_APNS_KEY_ID`, `OMNI_PUSH_APNS_TEAM_ID`, `OMNI_PUSH_APNS_TOPIC` | `""` and `com.example.omni` | Optional. Apple push credentials for the iPhone app; see [iPhone notifications](#iphone-notifications). |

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
docker exec -it -u hermes -e HOME=/opt/data/home omni coder login https://<coder host>
docker exec -it -u hermes -e HOME=/opt/data/home omni oci setup config
```

Omni signs Google accounts in to `gwscli` itself, from Bot Chat, following its `gwscli-accounts` skill. Each account has its own gwscli folder, chosen with `XDG_CONFIG_HOME`: the personal account uses the default `/opt/data/home/.config`, and other accounts use `/opt/data/gmail-accounts/<name>/.config`. A shared folder does not work, because `gwscli auth setup` logs the previous account out. Each account also needs its own Personal mode OAuth client, because such a client works only for the Google account that created it. Omni starts `gwscli auth login` in the background, because it waits up to 5 minutes, and sends the consent link in its reply. After approving, the owner pastes the address of the page that fails to load, and Omni passes it to the waiting `gwscli` with `curl`. Omni starts with the read-only bundle and adds write access per command. Google's scope for creating Gmail drafts also allows sending, so "draft but never send" rests on Omni's own rule to ask first, not on Google.

A token for one of these tools does not belong in the compose file. Hermes removes the names it knows, `GH_TOKEN` among them, from the environment of the commands Omni runs, so `gh` would not see it. Sign the tool in instead.

### Cloudflare

Omni manages Cloudflare with `cf`, Cloudflare's own command-line tool, which covers the whole Cloudflare API. There are two ways to sign it in.

**An API token.** Write a token into the compose block as `CLOUDFLARE_API_TOKEN`, which `cf` reads. The token's permissions are Omni's permissions, so create a narrow one in the Cloudflare dashboard under My Profile, API Tokens. For DNS only, the "Edit zone DNS" template limited to the one zone is enough. A token limited to one zone is the narrowest access Cloudflare offers, so prefer it.

**A sign-in.** Leave the token out and run `docker exec -it -u hermes -e HOME=/opt/data/home omni cf auth login --no-browser`. `cf` prints a link to approve in a browser and keeps the sign-in on the data volume. `--scopes` chooses which OAuth scopes it asks for.

Check either with `docker exec -u hermes -e HOME=/opt/data/home omni cf auth whoami`.

### iPhone notifications

The image contains the `omni-push` plugin for the Omni iPhone app. The plugin sends notifications to the phone directly through Apple's push service (APNs), with no relay in between. The app registers its device token with the plugin every time it connects, and it removes the token when the owner signs out.

The plugin sends a notification in three cases:

1. A reply finishes in a conversation that no app or Webapp has open.
2. Omni waits for an approval or for the answer to a clarifying question, and nobody has the conversation open.
3. A scheduled job with `deliver: apns` produces its result.

The app has one main conversation called Bot Chat. When Omni schedules or changes a job from any conversation in the app, Bot Chat included, the plugin sends the result to Bot Chat in place of a destination the phone never sees: none, `origin`, `inbox` (the Webapp's Inbox) or `local` (saved only). Without that, Hermes would deliver such a result into the Webapp's Inbox. Omni then answers the delivered result in Bot Chat, and that answer is a reply in a conversation nobody has open, so the phone is notified once. Any other destination is kept, such as `deliver: apns` or a messaging platform; `origin,telegram` becomes `bot-chat,telegram`. Jobs created from a terminal or by another scheduled job keep the destination Hermes gives them.

Each notification has the title "Omni" and a short preview of the text. Notification text passes through Apple's servers. To send a fixed sentence such as "Omni replied." instead, set the plugin setting on the volume with `docker exec -u hermes -e HOME=/opt/data/home omni hermes config set plugins.entries.omni-push.settings.show_preview false`.

The plugin needs the four values in the compose block. While any of them is empty, Omni runs as usual, and the plugin logs which values are missing and sends nothing.

| Line in the block | Value |
|---|---|
| `HERMES_PROVIDER_APNS_API_KEY` | The contents of the `.p8` key file, written as a YAML block as the snippet's comment shows. Hermes removes this name from the environment of every command Omni runs. |
| `OMNI_PUSH_APNS_KEY_ID` | The key's Key ID. |
| `OMNI_PUSH_APNS_TEAM_ID` | The Team ID of the Apple Developer account. |
| `OMNI_PUSH_APNS_TOPIC` | The app's bundle identifier, the same value as `expo.ios.bundleIdentifier` in the app's `app.json`. |

These come from Apple's developer portal:

1. In Certificates, Identifiers & Profiles, register an App ID with the app's real bundle identifier and turn on the Push Notifications capability.
2. Under Keys, create a key with Apple Push Notifications service (APNs) enabled. If the portal asks for an environment, choose the one that covers both Sandbox and Production, because the plugin signs with one key for both. Download the `.p8` file, which Apple offers only once.
3. Copy the Team ID from the Membership page.

A build that Xcode installs on a phone gets development tokens, and the plugin sends those to Apple's sandbox server. A TestFlight or App Store build gets production tokens. The app tells the plugin which kind it has.

Hermes loads the plugin from `/opt/hermes/plugins/` without any configuration. Do not run `hermes plugins enable omni-push`: that command builds a second copy of Hermes's Python environment on the data volume, about 657 MB, only to add the plugin's one dependency, which the image already has. Do not pin `plugins.enabled` in `managed/config.yaml` either, because a pinned list replaces the list on the volume and turns off Hermes's default plugins.

The plugin offers two methods over the gateway socket: `plugin.omni-push.device.register` with `device_token` and `environment` (`development` or `production`), and `plugin.omni-push.device.unregister` with `device_token`. It keeps the tokens in its own file on the data volume and drops a token when APNs rejects it. `managed/config.yaml` turns off Hermes's "gateway online" and "shutting down" notifications for this platform, which would otherwise reach the phone on every restart.

The smoke test checks that the plugin and its dependency are installed, that it starts without credentials, and that the key is hidden from commands. The Omni-App repository has an integration test that runs the plugin against a fake APNs server. The connection to Apple's real servers has not been tested.

### Secrets

Hermes removes its own secret names from the environment of every command Omni runs, and the snippet uses such a name for the model key (`HERMES_MODEL_API_KEY`) for that reason. The APNs key is named `HERMES_PROVIDER_APNS_API_KEY` for the same reason. The smoke test checks that the model key, the APNs key and the Webapp secrets do not reach a command, and that the Cloudflare token does, because `cf` needs it.

This stops a secret from turning up in the output of `env` or being inherited by a script. It is not a wall. Omni's commands run as the same user as Hermes, so a command that sets out to read the Hermes process's environment can. Give Omni only tokens whose full permissions you accept it using.

## What survives a restart

Everything Omni must keep is in one directory: `/opt/data` in the container, which is `./omni` next to the host's compose file. Compose creates it on first start, and the container gives it to its own unprivileged user. It holds memory, sessions, skills, scheduled jobs and their notepads, `SOUL.md`, `config.yaml`, plugins, the tool sign-ins and the tools Omni installed for itself.

The directory is a bind mount, so `docker compose down -v` does not delete it. Replacing the container, which is what Watchtower does, leaves it untouched. The smoke test checks exactly this: it removes the container, starts a new one on the same volume, and looks for a scheduled job, a memory file, a config change, a tool credential, a self-installed tool and an edit to `SOUL.md`.

Never run two Omni containers on the same data directory.

### Backup

The data directory lives on one disk. `docker exec omni hermes backup` writes a consistent zip archive while Omni is running, and `-o <path>` chooses where. Copy the archive off the host; an automatic off-host backup is not set up yet.

## Changing how Omni behaves

There are three places, and each has one owner.

**`managed/config.yaml` belongs to this repository.** It pins the inference endpoint, the Webapp, the timezone, agent-created schedules, the rules for unattended runs, Tool Search, hosted connectors and the app's prompt hint. Change it with a pull request. `hermes config set` refuses these keys, and `docker exec omni hermes config` lists them.

**`/opt/data/config.yaml` belongs to Omni and its owner.** Every key that the managed file does not pin can be changed there, from the Webapp or with `hermes config set`.

**`SOUL.md` is seeded once.** After the first boot the copy on the volume is the one in use, and an image update does not overwrite it, so Omni and its owner can refine it. To take the repository's version again, replace `SOUL.md` in the data directory with the repository's file. Omni can do this itself when asked, because the file is on its volume. New conversations read the new file.

### Omni's name and its one conversation

`SOUL.md` tells the model that Omni is its only name. Hermes's own prompt still names Hermes in places that no setting changes: a pointer to the Hermes documentation, the "Active Hermes profile" line, the runtime environment heading, several tool descriptions and the bundled skills. `SOUL.md` therefore tells Omni to treat Hermes, the Webapp, the Inbox, profiles and connectors as internals and to describe them in plain words unless its owner asks how it is built. The app and the Webapp are Hermes's "desktop" surface, whose built-in hint begins "You are chatting inside the Hermes desktop app" and describes previews the app does not render. `platform_hints.desktop.replace` in `managed/config.yaml` replaces that hint with one about the Omni app.

Bot Chat is the main conversation. `SOUL.md` tells Omni to schedule its own follow-ups, reminders and monitors with `deliver='bot-chat'`, Hermes's delivery target that posts a job's result into Bot Chat as a new message, so Omni answers it there and the phone is notified. Another chat in the app is answered where it is asked.

Hosted connectors are off (`tools.connectors.enabled: false`). They sign services in through the Nous Research portal, while Omni uses the command-line tools in the image, such as `gwscli` for Google Workspace. With the setting off, `hermes connectors` refuses to run, and the connector tool checks the same setting before it connects a hosted account.

### Tools Omni installs for itself

Omni installs a command-line tool or an MCP server itself when a task needs one, without anyone signing in to the host. Only the data directory survives an image update, so the `Dockerfile` sets each installer's own documented variable to put what it installs under `/opt/data/.local`. Its `bin` directory is upstream's bin directory for the `hermes` user, and it is already on the PATH of the gateway, of every command Omni runs and of login shells.

| Installer | Variables | Result |
|---|---|---|
| `npm install -g` | `NPM_CONFIG_PREFIX` | Packages in `/opt/data/.local/lib`, commands in `/opt/data/.local/bin`. |
| `uv tool install` | `UV_TOOL_DIR`, `UV_TOOL_BIN_DIR`, `UV_PYTHON_PREFERENCE`, `UV_PYTHON_INSTALL_DIR` | Tool environments and commands on the volume, built on a Python that uv downloads to the volume. |
| `pipx`, `go install`, `cargo install` | `PIPX_HOME`, `PIPX_BIN_DIR`, `GOBIN`, `CARGO_INSTALL_ROOT` | Commands in `/opt/data/.local/bin`. None of these is in the image; they apply once Omni installs one. |
| A downloaded binary | | Omni puts it in `/opt/data/.local/bin`. |

uv uses its own Python for tools because a tool environment built on the image's Python breaks when an update brings a new Python minor version. The first `uv tool install` therefore downloads a Python of about 90 MB onto the volume. A uv command that names its interpreter, as Hermes's own do, is not affected.

The variables are set for the whole container, so `docker exec omni npm install -g <package>` run as root also writes to the volume, as root. Run such commands as the `hermes` user, as in [Signing the tools in](#signing-the-tools-in).

System packages from `apt` still need a change to the `Dockerfile`.

### MCP servers

Omni adds an MCP server with `hermes mcp add`, which writes to `/opt/data/config.yaml`. The repository ships none: every bundled integration is a command-line tool.

`hermes mcp add` asks whether to enable the server's tools, and a command Omni runs has no input, so the question is answered "no" and nothing is saved, although the command exits with 0. `SOUL.md` therefore tells Omni to pipe the answer in and then test the server:

```bash
uv tool install mcp-server-time
printf 'y\n' | hermes mcp add time --command mcp-server-time
hermes mcp test time
```

No restart is needed. The gateway notices the change in its config within about a minute, connects the server and logs "MCP servers reconciled with config". After a container replacement the gateway connects every configured server at start. Omni installs a server's package first, as above, so the server does not depend on `npx` downloading it again.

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
python3 -m unittest discover -s plugins/omni-push/tests   # the plugin's unit tests, no Docker
```

The test needs Docker. It takes about three minutes once the image is built, uses throwaway values and never contacts an inference endpoint.

A tool belongs in the `Dockerfile` when Omni uses it regularly and it needs a system install. Omni installs everything else itself onto the data volume.

This repository is public. The snippet holds example hostnames and an example timezone; the real ones are written into the host's compose file, not here.

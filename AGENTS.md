# Omni-Agent

Omni is a Hermes Agent personal assistant, shipped as one derived image and one compose snippet. `README.md` explains deployment and where state lives.

- **This repository is public.** No real hostnames, names, timezones or other personal details. `docker-compose.snippet.yml` holds example values, secrets included, that the owner replaces in the host's compose file; the host has no `.env`.
- **Prefer native Hermes features.** Settings go in `managed/config.yaml` (Hermes's managed scope at `/etc/hermes/config.yaml`), not in start-up scripts that edit the data volume. Keep upstream's entrypoint.
- **Install tools the way their own docs say**, in the `Dockerfile`. No wrapper scripts.
- **Tools Omni installs for itself go under `/opt/data/.local`** through each installer's own variable set in the `Dockerfile` (`NPM_CONFIG_PREFIX`, `UV_TOOL_*`); its `bin` is on the PATH of Omni's commands. Omni's commands have no stdin, so `hermes mcp add` saves nothing unless `y` is piped in.
- **Check key names against the Hermes source** (`hermes_cli/config_defaults.py`) before adding one to `managed/config.yaml`, and add an `expect_config` line for it in `tests/smoke-test.sh`.
- **A container variable that holds a secret only Hermes needs must have a name Hermes strips** from the commands Omni runs: `HERMES_MODEL_API_KEY` or `HERMES_PROVIDER_<NAME>_API_KEY` (`_is_hermes_internal_secret` in `terminal_backends/local_env_policy.py`). Hermes does not strip names declared only in the managed scope. A token a command-line tool reads from its environment (`CLOUDFLARE_API_TOKEN` for `cf`) must stay visible instead. `tests/smoke-test.sh` checks both directions; add each new variable there.
- **Integrations are command-line tools**, not MCP servers, whenever the vendor ships one.
- **Run `tests/smoke-test.sh` before opening a pull request.** It needs Docker and a few minutes. CI runs it on amd64 and arm64 and publishes only from `main`.
- **`plugins/omni-push/`** is the Omni iPhone app's plugin. Only `__init__.py` and `apns_platform.py` may import Hermes, so the unit tests (`python3 -m unittest discover -s plugins/omni-push/tests`) run without it. Keep the kalyke-apns range in the `Dockerfile` equal to `python_dependencies` in its `plugin.yaml`. Hermes defers bundled platform plugins, so the gateway imports omni-push only after `/api/status` already reports it running; a check of the plugin must wait for it.
- `SOUL.md` is in every prompt Omni sees, so keep it short. It is copied to the volume on first boot only; changing it here does not change a running deployment.
- Put longer procedures in a skill: `skills/<name>/SKILL.md`, copied by the `Dockerfile` into `/opt/hermes/skills/<category>/`. Hermes syncs bundled skills to the volume on every start and updates copies nobody edited. `skills.*` settings are not read from the managed scope.
- Hermes's prompt, tool descriptions and skills name Hermes where no setting reaches, so `SOUL.md` keeps Omni from repeating those names. The app and the Webapp run as the `desktop` platform, whose prompt hint `platform_hints.desktop.replace` in `managed/config.yaml` sets.
- The host is changed only by its owner. Describe a host change (compose, DNS, the inference router) and let the owner apply it.

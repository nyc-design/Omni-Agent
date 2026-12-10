# Omni-Agent

Omni is a Hermes Agent personal assistant, shipped as one derived image and one compose snippet. `README.md` explains deployment and where state lives.

- **This repository is public.** No hostnames, names, timezones or other personal details: they come from the host `.env` through `${VAR}` in `docker-compose.snippet.yml` and `managed/config.yaml`.
- **Prefer native Hermes features.** Settings go in `managed/config.yaml` (Hermes's managed scope at `/etc/hermes/config.yaml`), not in start-up scripts that edit the data volume. Keep upstream's entrypoint.
- **Install tools the way their own docs say**, in the `Dockerfile`. No wrapper scripts.
- **Check key names against the Hermes source** (`hermes_cli/config_defaults.py`) before adding one to `managed/config.yaml`, and add an `expect_config` line for it in `tests/smoke-test.sh`.
- **Run `tests/smoke-test.sh` before opening a pull request.** It needs Docker and a few minutes. CI runs it on amd64 and arm64 and publishes only from `main`.
- `SOUL.md` is in every prompt Omni sees, so keep it short. It is copied to the volume on first boot only; changing it here does not change a running deployment.
- The host is changed only by its owner. Describe a host change (compose, `.env`, DNS, the inference router) and let the owner apply it.

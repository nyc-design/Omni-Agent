#!/usr/bin/env bash
# Builds the Omni image, boots it on an empty volume and checks what the repository
# promises: the managed settings apply, the Webapp requires sign-in, secrets stay out of
# the environment of the commands Omni runs, the Omni app plugin loads, every added tool
# runs as the unprivileged user, and state survives replacing the container.
#
# Usage: tests/smoke-test.sh
#   OMNI_TEST_IMAGE=<image>  test an image that is already built, instead of building.
#   HERMES_IMAGE=<image>     upstream image to build on (default: the latest release).
set -euo pipefail

repo_root=$(cd "$(dirname "$0")/.." && pwd)
image=${OMNI_TEST_IMAGE:-omni-agent:smoke-test}
hermes_image=${HERMES_IMAGE:-nousresearch/hermes-agent:latest}
container=omni-smoke-$$
volume=omni-smoke-data-$$

# Throwaway values. None of them is a real credential or a real address.
webapp_username=owner
webapp_password=smoke-test-password
expected_model=smoke-test-model
expected_public_url=https://omni.example.test
expected_trusted_proxy=172.30.0.0/24
expected_timezone=Asia/Tokyo

cleanup() {
  docker rm -f "$container" >/dev/null 2>&1 || true
  docker volume rm "$volume" >/dev/null 2>&1 || true
}
trap cleanup EXIT

fail() {
  echo "FAIL: $*" >&2
  docker logs --tail 60 "$container" >&2 2>&1 || true
  exit 1
}

pass() { echo "ok: $*"; }

start_container() {
  docker run -d --name "$container" --shm-size 1g \
    -v "$volume:/opt/data" \
    -e OMNI_LLM_BASE_URL=http://127.0.0.1:9/v1 \
    -e OMNI_MODEL="$expected_model" \
    -e HERMES_MODEL_API_KEY=smoke-test-key \
    -e OMNI_PUBLIC_URL="$expected_public_url" \
    -e OMNI_TRUSTED_PROXY="$expected_trusted_proxy" \
    -e OMNI_TIMEZONE="$expected_timezone" \
    -e HERMES_DASHBOARD_BASIC_AUTH_USERNAME="$webapp_username" \
    -e HERMES_DASHBOARD_BASIC_AUTH_PASSWORD="$webapp_password" \
    -e HERMES_DASHBOARD_BASIC_AUTH_SECRET=smoke-test-signing-secret-0123456789abcdef \
    -e HERMES_PROVIDER_APNS_API_KEY=smoke-test-apns-key \
    "$image" gateway run >/dev/null
}

# The Webapp answers /api/status without sign-in. It is ready when the gateway runs.
wait_until_ready() {
  for _ in $(seq 1 90); do
    if docker exec "$container" sh -c \
      'curl -fsS http://127.0.0.1:9120/api/status 2>/dev/null | jq -e ".gateway_running" >/dev/null' 2>/dev/null; then
      return 0
    fi
    [ "$(docker inspect "$container" --format '{{.State.Running}}')" = true ] || fail "container exited during start"
    sleep 2
  done
  fail "Webapp was not ready after 180 seconds"
}

config_value() { docker exec "$container" hermes config get "$1" | tail -n 1 | sed 's/^[[:space:]-]*//'; }

expect_config() {
  local actual
  actual=$(config_value "$1")
  [ "$actual" = "$2" ] || fail "config $1 is '$actual', expected '$2'"
}

http_status() { docker exec "$container" curl -s -o /dev/null -w '%{http_code}' "$@"; }

login_status() {
  http_status -X POST -H 'Content-Type: application/json' \
    -d "{\"provider\":\"basic\",\"username\":\"$webapp_username\",\"password\":\"$1\"}" \
    http://127.0.0.1:9120/auth/password-login
}

# Build on the digest that the upstream tag points at right now. CI publishes from the
# same digest, so the published image has the base that this test ran against.
if [ -z "${OMNI_TEST_IMAGE:-}" ]; then
  docker pull "$hermes_image"
  hermes_digest=$(docker image inspect "$hermes_image" --format '{{index .RepoDigests 0}}')
  docker build --load --build-arg "HERMES_IMAGE=$hermes_digest" -t "$image" "$repo_root"
fi

echo "== first boot on an empty volume"
start_container
wait_until_ready
pass "gateway and Webapp started"

docker exec "$container" cat /opt/data/SOUL.md | cmp -s - "$repo_root/SOUL.md" \
  || fail "SOUL.md on the volume differs from the repository's SOUL.md"
pass "SOUL.md was seeded from the repository"

# Hermes copies the skills in /opt/hermes/skills to the volume on every start and lists them as built in.
docker exec "$container" cat /opt/data/skills/productivity/gwscli-accounts/SKILL.md \
  | cmp -s - "$repo_root/skills/gwscli-accounts/SKILL.md" \
  || fail "the gwscli-accounts skill on the volume differs from the repository's"
grep -Eq 'gwscli-accounts +│ productivity +│ builtin' \
  <<<"$(docker exec "$container" hermes skills list --source builtin --enabled-only)" \
  || fail "Hermes does not list the gwscli-accounts skill as an enabled built-in skill"
pass "the gwscli-accounts skill reached the volume and is enabled"

echo "== managed settings"
expect_config model.provider custom
expect_config model.default "$expected_model"
expect_config model.key_env HERMES_MODEL_API_KEY
expect_config webapp.enabled true
expect_config webapp.public_url "$expected_public_url"
expect_config dashboard.trusted_proxies "$expected_trusted_proxy"
expect_config timezone "$expected_timezone"
expect_config cron.allow_agent_scheduling true
expect_config approvals.cron_mode deny
expect_config approvals.unattended_mode deny
expect_config terminal.backend local
expect_config tools.tool_search.enabled on
expect_config tools.connectors.enabled false
[[ "$(config_value platform_hints.desktop.replace)" == "You are chatting with your owner in the Omni app"* ]] \
  || fail "the desktop platform hint is not Omni's"
expect_config platforms.apns.gateway_restart_notification false
pass "managed settings are active"

# The refusal exits non-zero, so the output is captured before it is checked.
refusal=$(docker exec "$container" hermes config set model.default changed-by-test 2>&1 || true)
grep -q 'managed by your administrator' <<<"$refusal" || fail "hermes config set did not refuse a managed key"
expect_config model.default "$expected_model"
pass "a managed key cannot be changed"

echo "== which secrets reach the commands Omni runs"
# Prints each given name that a command run by Omni would find in its environment.
# _make_run_env builds the environment of a foreground command and _sanitize_subprocess_env
# that of a background one. Both are private to Hermes: if an upstream release renames
# them, this check fails and the image is not published until the check is updated.
visible_to_tools() {
  docker exec -i -u hermes -e HOME=/opt/data/home \
    -e CLOUDFLARE_API_TOKEN=smoke-test-cloudflare-token \
    "$container" /opt/hermes/.venv/bin/python -P - "$@" <<'PYTHON'
import os, sys
sys.path.insert(0, "/opt/hermes")
from terminal_backends.local import _make_run_env, _sanitize_subprocess_env
foreground = _make_run_env({})
background = _sanitize_subprocess_env(dict(os.environ))
for name in sys.argv[1:]:
    if name in foreground or name in background:
        print(name)
PYTHON
}

visible=$(visible_to_tools HERMES_MODEL_API_KEY HERMES_DASHBOARD_BASIC_AUTH_PASSWORD \
  HERMES_DASHBOARD_BASIC_AUTH_SECRET HERMES_PROVIDER_APNS_API_KEY CLOUDFLARE_API_TOKEN) \
  || fail "could not build the environment Hermes gives a command"
# The cf command reads CLOUDFLARE_API_TOKEN from its environment, so that one name must
# come through. It also proves the check does not pass on an empty environment.
[ "$visible" = CLOUDFLARE_API_TOKEN ] || fail "a command run by Omni would see: $(tr '\n' ' ' <<<"$visible")"
pass "the model key, the APNs key and the Webapp secrets are removed, and the Cloudflare token reaches cf"

echo "== Omni app plugin"
docker exec -u hermes "$container" /opt/hermes/.venv/bin/python -c 'import kalyke' \
  || fail "kalyke is not installed in Hermes's environment"
# The container has only the APNs key, so the plugin must load, name the three missing values and stay silent.
# Hermes defers bundled platform plugins, and the gateway imports omni-push only when its profile-reconcile
# watcher starts, which can be well after /api/status reports the gateway running. So the check waits for the line.
missing_line='omni-push: no notifications will be sent, because these environment variables are missing: OMNI_PUSH_APNS_KEY_ID, OMNI_PUSH_APNS_TEAM_ID, OMNI_PUSH_APNS_TOPIC'
plugin_reported_missing_values() {
  for _ in $(seq 1 60); do
    docker exec "$container" grep -qF "$missing_line" /opt/data/logs/gateway.log && return 0
    sleep 2
  done
  echo "gateway.log lines about plugins and omni-push:" >&2
  docker exec "$container" grep -iE 'omni.push|plugin' /opt/data/logs/gateway.log >&2 || true
  return 1
}
plugin_reported_missing_values \
  || fail "the omni-push plugin did not report the missing APNs values within 120 seconds"
pass "the plugin loaded without APNs credentials and kalyke is installed"

echo "== Webapp sign-in"
docker exec "$container" sh -c \
  'curl -fsS http://127.0.0.1:9120/api/status | jq -e ".auth_required and (.auth_providers | index(\"basic\"))" >/dev/null' \
  || fail "Webapp does not report username/password sign-in as required"
[ "$(http_status http://127.0.0.1:9120/api/sessions)" = 401 ] || fail "an unauthenticated API request was not rejected"
[ "$(login_status wrong-password)" = 401 ] || fail "a wrong password was not rejected"
[ "$(login_status "$webapp_password")" = 200 ] || fail "the configured password was not accepted"
pass "Webapp rejects anonymous requests and accepts the configured login"

echo "== tools as the unprivileged user"
for tool_command in "gh --version" "jq --version" "gcloud --version" "gwscli version" "cf --version" \
  "coder version" "oci --version" "git --version" "rg --version" "node --version" "npm --version" \
  "uv --version" "uvx --version"; do
  docker exec -u hermes -e HOME=/opt/data/home "$container" sh -c "$tool_command" >/dev/null 2>&1 \
    || fail "'$tool_command' failed as the hermes user"
done
pass "all tools run"

echo "== tools Omni installs for itself"
# The gateway's PATH is the PATH of every command Omni runs.
gateway_path() {
  docker exec -u hermes "$container" sh -c \
    'tr "\0" "\n" < /proc/$(pgrep -u hermes -f "^/opt/hermes/.venv/bin/python.*gateway run" | head -n 1)/environ | sed -n "s/^PATH=//p"'
}
self_install_bin=/opt/data/.local/bin
[[ ":$(gateway_path):" == *":$self_install_bin:"* ]] || fail "$self_install_bin is not on the PATH of Omni's commands"
install_dirs=$(docker exec -u hermes -e HOME=/opt/data/home "$container" sh -c \
  'npm config get prefix; uv tool dir; uv tool dir --bin; uv python dir')
[ "$install_dirs" = "$(printf '%s\n' /opt/data/.local /opt/data/.local/share/uv/tools "$self_install_bin" /opt/data/.local/share/uv/python)" ] \
  || fail "npm and uv do not install onto the data volume: $(tr '\n' ' ' <<<"$install_dirs")"
pass "npm and uv install onto the data volume, and its bin directory is on Omni's PATH"

echo "== state survives replacing the container"
docker exec "$container" hermes cron create --name smoke-persistence --paused 'every 1h' 'Smoke test job.' >/dev/null
docker exec "$container" hermes config set dashboard.theme midnight >/dev/null
docker exec -u hermes "$container" sh -c '
  printf "smoke-memory\n" > /opt/data/memories/MEMORY.md
  printf "\nOwner edit.\n" >> /opt/data/SOUL.md
  mkdir -p /opt/data/home/.config/smoke && printf "smoke-credential\n" > /opt/data/home/.config/smoke/token
  mkdir -p /opt/data/.local/bin && printf "#!/bin/sh\necho smoke-tool\n" > /opt/data/.local/bin/omni-smoke-tool
  chmod +x /opt/data/.local/bin/omni-smoke-tool'

docker stop -t 90 "$container" >/dev/null
[ "$(docker inspect "$container" --format '{{.State.ExitCode}}')" = 0 ] || fail "the container did not stop cleanly"
docker rm "$container" >/dev/null
start_container
wait_until_ready

grep -q smoke-persistence <<<"$(docker exec "$container" hermes cron list)" || fail "the scheduled job was lost"
expect_config dashboard.theme midnight
[ "$(docker exec "$container" cat /opt/data/memories/MEMORY.md)" = smoke-memory ] || fail "the memory file was lost"
[ "$(docker exec "$container" cat /opt/data/home/.config/smoke/token)" = smoke-credential ] || fail "a tool credential file was lost"
docker exec "$container" grep -q '^Owner edit\.$' /opt/data/SOUL.md || fail "an edit to SOUL.md on the volume was overwritten"
[ "$(docker exec -u hermes -e HOME=/opt/data/home -e PATH="$(gateway_path)" "$container" omni-smoke-tool)" = smoke-tool ] \
  || fail "a tool Omni installed was lost or is no longer on its PATH"
expect_config model.default "$expected_model"
pass "scheduled job, memory, user config, tool credentials, a self-installed tool and SOUL.md edits survived"

echo "smoke test passed"

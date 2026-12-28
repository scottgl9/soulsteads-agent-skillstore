#!/usr/bin/env bash
# The documented service setup must accept the output of ./build.sh.
set -euo pipefail
umask 077
root=$(cd "$(dirname "$0")/.." && pwd -P)
scratch=$(mktemp -d)
trap 'rm -rf -- "$scratch"' EXIT
export HOME="$scratch/home" XDG_CONFIG_HOME="$scratch/config"
mkdir -p "$HOME/.soulsteads/bin" "$scratch/tools"
cli="$HOME/.soulsteads/bin/soulsteads-skillstore"
for tool in curl systemctl uv python python3; do
    printf '#!/bin/sh\necho "unexpected invocation" >> "%s/calls"\nexit 97\n' "$scratch" >"$scratch/tools/$tool"
    chmod 700 "$scratch/tools/$tool"
done
export PATH="$scratch/tools:$PATH"
prepare() {
    bash "$root/install.sh" --prepare-service --installed-cli "$cli"
}
cp /usr/bin/false "$cli"
if prepare; then exit 1; fi
test ! -e "$HOME/.soulsteads/skillstore"
cp "${1:?supply the source-built native CLI}" "$cli"
# Check both a blocked ancestor and a linked directory before creating state.
mkdir "$scratch/blocked" "$scratch/target"
printf 'untouched' > "$scratch/blocked/systemd"
ln -s "$scratch/target" "$scratch/linked"
for bad in blocked linked; do
    if XDG_CONFIG_HOME="$scratch/$bad" prepare; then exit 1; fi
    test ! -e "$HOME/.soulsteads/skillstore"
done
test "$(cat "$scratch/blocked/systemd")" = untouched
test -z "$(ls -A "$scratch/target")"
mkdir -m 500 "$XDG_CONFIG_HOME"
if prepare; then exit 1; fi
chmod 700 "$XDG_CONFIG_HOME"
test -z "$(ls -A "$XDG_CONFIG_HOME")"
test ! -e "$HOME/.soulsteads/skillstore"
prepare
state="$HOME/.soulsteads/skillstore"
unit="$XDG_CONFIG_HOME/systemd/user/soulsteads-agent-skillstore.service"
test "$(stat -c %a "$state/local-agent.token")" = 600
test "$(stat -c %a "$state/local-reviewer.token")" = 600
test ! -e "$state/venv"
grep -F "$cli" "$unit"
grep -F -- '"--private-read"' "$unit"
"$cli" --store "$state/registry" verify
sha256sum "$unit" "$state/local-agent.token" "$state/local-reviewer.token" >"$scratch/installed"
if prepare; then exit 1; fi
sha256sum --status -c "$scratch/installed"
# An empty XDG override and an unset one both select the default config home.
mkdir "$scratch/default"
(
    export HOME="$scratch/default"
    unset XDG_CONFIG_HOME
    "$cli" service status --json > "$scratch/unset"
    export XDG_CONFIG_HOME=""
    "$cli" service status --json > "$scratch/empty"
    cmp "$scratch/unset" "$scratch/empty"
    "$cli" service uninstall --yes --json > "$scratch/absent"
    if XDG_CONFIG_HOME=relative "$cli" service status --json; then exit 1; fi
    prepare
)
test -f "$scratch/default/.config/systemd/user/soulsteads-agent-skillstore.service"
test ! -e "$scratch/calls"
echo 'PASS private service setup from a native source launcher'

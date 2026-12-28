#!/usr/bin/env bash
# Fresh trusted checkout only. The reviewed literal pin is not read from .gitmodules.
# Source: Platform 036620e2d5f4a76c0acf0cfe7292d133fb213e23, docs/component-distribution.md.
PLATFORM_COMMIT=036620e2d5f4a76c0acf0cfe7292d133fb213e23
set -euo pipefail
export GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL=/dev/null
export GIT_TERMINAL_PROMPT=0 GIT_ALLOW_PROTOCOL=https
[[ "$PLATFORM_COMMIT" =~ ^[0-9a-f]{40}$ ]]
[[ -f .gitmodules && ! -L .gitmodules ]]
modules=$(git rev-parse HEAD:.gitmodules)
[[ "$(git ls-tree HEAD -- .gitmodules)" == "100644 blob $modules"$'\t.gitmodules' ]]
[[ "$(git ls-files --stage -- .gitmodules)" == "100644 $modules 0"$'\t.gitmodules' ]]
[[ "$(git hash-object --no-filters .gitmodules)" == "$modules" ]]
git config --no-includes --blob HEAD:.gitmodules -z --list |
  cmp -s - <(printf '%s\0' $'submodule.platform.path\nplatform' \
    $'submodule.platform.url\nhttps://github.com/soulsteads/soulsteads-platform')
[[ "$(git ls-tree HEAD -- platform)" == "160000 commit $PLATFORM_COMMIT"$'\tplatform' ]]
[[ "$(git ls-files --stage -- platform)" == "160000 $PLATFORM_COMMIT 0"$'\tplatform' ]]
# Fresh checkout: no pre-existing local submodule URL override.
if git config --local --get-all submodule.platform.url >/dev/null; then
  exit 1
fi
git -c submodule.recurse=false -c credential.helper= submodule update --init --checkout -- platform
python3 -B platform/tooling/component_bundle.py verify-consumer \
  --consumer . \
  --bundle src/skillstore/_platform \
  --commit "$PLATFORM_COMMIT" \
  --component python-debian-version \
  --component python-json-pairs \
  --manifest-sha256 51168cf233d20fa237c7ba67ebf7e573900869f4bf3d94dac439d2a04ec5738b
python3 -B platform/tooling/component_bundle.py verify-consumer \
  --consumer . \
  --bundle src/skillstore/web_assets/platform-ui --commit "$PLATFORM_COMMIT" \
  --component ui-theme \
  --manifest-sha256 36570c9179df46af89291ea4fe30d3704b874a67fd4aeddaf815b5e21bbe3379
python3 -B platform/tooling/component_bundle.py verify-consumer \
  --consumer . \
  --bundle rust/src/product_app --commit "$PLATFORM_COMMIT" \
  --component rust-product-app --component rust-loopback-cookie \
  --manifest-sha256 09c39e0dcef78167862d901b28dd7625eee0b0843a49fb3c026a4ca95cce9f5e
python3 -B platform/tooling/component_bundle.py verify-consumer \
  --consumer . \
  --bundle rust/src/platform_service --commit "$PLATFORM_COMMIT" \
  --component rust-user-service --component rust-systemd-literal \
  --component rust-service-control --component rust-service-systemd \
  --component rust-service-launchd \
  --manifest-sha256 dda77401933d5983554c59b632cd9c4f14529ec3f4be522b57fd30c9f09d9724
# Only these exact repository-relative links; Cargo flattens them into regular
# package files. The stable package contains the canonical assets directly.
for entry in 'web_assets ../src/skillstore/web_assets' 'LICENSE ../LICENSE' 'NOTICE ../NOTICE'; do
  read -r name target <<< "$entry"
  [[ -L "rust/$name" && "$(readlink "rust/$name")" == "$target" ]]
done
python3 -I -B scripts/verify-platform-components.py

#!/usr/bin/env bash
# Fresh trusted checkout only. The reviewed literal pin is not read from .gitmodules.
# Source: Platform 89cc9b9b4be956610146c7e3aaebe875b60cc197, docs/component-distribution.md.
PLATFORM_COMMIT=89cc9b9b4be956610146c7e3aaebe875b60cc197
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
  --manifest-sha256 c36331a24f6d1dc1f2fc49b6a8a82e6a62c72ce500ed71f43caffc50b31452cc
python3 -B platform/tooling/component_bundle.py verify-consumer \
  --consumer . \
  --bundle src/skillstore/web_assets/platform-ui --commit "$PLATFORM_COMMIT" \
  --component ui-theme \
  --manifest-sha256 be33a4f83a327b2e0cd2a805401dc8e16ad52b8f02d5cb3bbd4726b92b59d918
python3 -B platform/tooling/component_bundle.py verify-consumer \
  --consumer . \
  --bundle rust/src/product_app --commit "$PLATFORM_COMMIT" \
  --component rust-product-app --component rust-loopback-cookie --component rust-user-layout \
  --manifest-sha256 bdc6812f1f9bcfa03f48b87ced6a6b1cc25b1438cd44b11ef785e314193040d0
python3 -B platform/tooling/component_bundle.py verify-consumer \
  --consumer . \
  --bundle rust/src/platform_service --commit "$PLATFORM_COMMIT" \
  --component rust-user-service --component rust-systemd-literal \
  --component rust-service-control --component rust-service-systemd \
  --component rust-service-launchd \
  --manifest-sha256 e9fb5813a5e10acd0e03b471ccd86091b2f266eec32a8893d75360fba4426790
# Only these exact repository-relative links; Cargo flattens them into regular
# package files. The stable package contains the canonical assets directly.
for entry in 'web_assets ../src/skillstore/web_assets' 'LICENSE ../LICENSE' 'NOTICE ../NOTICE'; do
  read -r name target <<< "$entry"
  [[ -L "rust/$name" && "$(readlink "rust/$name")" == "$target" ]]
done
python3 -I -B scripts/verify-platform-components.py

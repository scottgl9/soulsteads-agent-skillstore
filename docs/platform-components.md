# Pinned Platform components

The `_platform` directory inside `src/skillstore/` is a generated source bundle, not a second implementation. Keep the product's decoder, validation, exception messages, package metadata and installer policy local. The product and its installed wheel need no network connection or separate Platform installation for these helpers.

The Python pin `platform-components.pin.json` records the reviewed public Platform source commit, manifest digest and exporter commit. The shared dashboard palette is a separate `platform-ui/` bundle in the canonical Python web assets, with the same independently reviewed source commit and manifest digest. Do not update the pin from a changed bundle; review the new source and record the expected digest independently. The product includes Platform's Apache-2.0 notice.

The development checkout has a fixed public Git submodule at `platform/`. It
records the same source commit as the generated component manifest. The
submodule is never packaged or accessed by the installed CLI. Ordinary source
archives, wheels and Debian packaging use the verified committed snapshots
without Git or a separate Platform install.

## Verify a development checkout

From a fresh trusted product checkout, run:

```bash
bash scripts/verify-platform-checkout.sh
```

The script first checks the canonical Git submodule declaration and reviewed
gitlink before fetching the exact public commit over HTTPS without credentials.
It then verifies the Python helpers, shared UI, native app launcher and
user service components against that exact source. The Rust snapshots in
`rust/src/product_app/` and `rust/src/platform_service/` include the loopback
cookie and service definition checks. Each bundle has a separate manifest
digest. The product's independent artifact verifier checks the Python packages.
CI runs this before using the generated helpers. For an already initialized
checkout, use the offline verifier directly:

```bash
python3 -B platform/tooling/component_bundle.py verify-consumer \
  --consumer . \
  --bundle src/skillstore/_platform \
  --commit 89cc9b9b4be956610146c7e3aaebe875b60cc197 \
  --component python-debian-version \
  --component python-json-pairs \
  --manifest-sha256 c36331a24f6d1dc1f2fc49b6a8a82e6a62c72ce500ed71f43caffc50b31452cc
python3 -B platform/tooling/component_bundle.py verify-consumer \
    --consumer . --bundle src/skillstore/web_assets/platform-ui \
    --commit 89cc9b9b4be956610146c7e3aaebe875b60cc197 \
    --component ui-theme \
    --manifest-sha256 be33a4f83a327b2e0cd2a805401dc8e16ad52b8f02d5cb3bbd4726b92b59d918
python3 -B platform/tooling/component_bundle.py verify-consumer \
    --consumer . --bundle rust/src/product_app \
    --commit 89cc9b9b4be956610146c7e3aaebe875b60cc197 \
    --component rust-product-app --component rust-loopback-cookie --component rust-user-layout \
    --manifest-sha256 bdc6812f1f9bcfa03f48b87ced6a6b1cc25b1438cd44b11ef785e314193040d0
python3 -B platform/tooling/component_bundle.py verify-consumer \
    --consumer . --bundle rust/src/platform_service \
    --commit 89cc9b9b4be956610146c7e3aaebe875b60cc197 \
    --component rust-user-service --component rust-systemd-literal \
    --component rust-service-control --component rust-service-systemd \
    --component rust-service-launchd \
    --manifest-sha256 e9fb5813a5e10acd0e03b471ccd86091b2f266eec32a8893d75360fba4426790
python3 -I -B scripts/verify-platform-components.py
```

## Update reviewed components

Review the new Platform source revision independently; update the gitlink,
generated bundles, manifest pins, and CI's reviewed literals together. Export
only the selected components from the reviewed commit in the local Platform
checkout to a new directory outside that checkout. The
[Platform component distribution guide](https://github.com/soulsteads/soulsteads-platform/blob/89cc9b9b4be956610146c7e3aaebe875b60cc197/docs/component-distribution.md)
explains the export and verification commands. Never edit generated helper
files or silently update the pin to match changed bundle contents.

## Verify release artifacts without Git

After building a wheel and source distribution, verify the actual output
files with the product's independent source and archive check:

```bash
python3 -I -B scripts/verify-platform-components.py \
  --wheel dist/your-package.whl --sdist dist/your-package.tar.gz
```

The Python package check refuses mismatched helper or UI component bytes,
including the independently pinned palette manifest,
as well as the full Platform checkout or Git metadata. The native product
uses the same canonical product assets through the fixed repository-relative link, flattened by Cargo packaging; root LICENSE and NOTICE cover both packages. It compiles the theme into its existing stylesheet route; see the
[native qualification guide](../rust/README.md#refresh-the-shared-dashboard-palette). The product package
workflow also runs product-owned installation and behavior tests.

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
  --commit 036620e2d5f4a76c0acf0cfe7292d133fb213e23 \
  --component python-debian-version \
  --component python-json-pairs \
  --manifest-sha256 51168cf233d20fa237c7ba67ebf7e573900869f4bf3d94dac439d2a04ec5738b
python3 -B platform/tooling/component_bundle.py verify-consumer \
    --consumer . --bundle src/skillstore/web_assets/platform-ui \
    --commit 036620e2d5f4a76c0acf0cfe7292d133fb213e23 \
    --component ui-theme \
    --manifest-sha256 36570c9179df46af89291ea4fe30d3704b874a67fd4aeddaf815b5e21bbe3379
python3 -B platform/tooling/component_bundle.py verify-consumer \
    --consumer . --bundle rust/src/product_app \
    --commit 036620e2d5f4a76c0acf0cfe7292d133fb213e23 \
    --component rust-product-app --component rust-loopback-cookie \
    --manifest-sha256 09c39e0dcef78167862d901b28dd7625eee0b0843a49fb3c026a4ca95cce9f5e
python3 -B platform/tooling/component_bundle.py verify-consumer \
    --consumer . --bundle rust/src/platform_service \
    --commit 036620e2d5f4a76c0acf0cfe7292d133fb213e23 \
    --component rust-user-service --component rust-systemd-literal \
    --component rust-service-control --component rust-service-systemd \
    --component rust-service-launchd \
    --manifest-sha256 dda77401933d5983554c59b632cd9c4f14529ec3f4be522b57fd30c9f09d9724
python3 -I -B scripts/verify-platform-components.py
```

## Update reviewed components

Review the new Platform source revision independently; update the gitlink,
generated bundles, manifest pins, and CI's reviewed literals together. Export
only the selected components from the reviewed commit in the local Platform
checkout to a new directory outside that checkout. The
[Platform component distribution guide](https://github.com/soulsteads/soulsteads-platform/blob/036620e2d5f4a76c0acf0cfe7292d133fb213e23/docs/component-distribution.md)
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

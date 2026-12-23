# Container Guidelines

How an iglootools project names the container images it builds on or runs: in a
`Dockerfile` or `Containerfile`, in `.devcontainer/devcontainer.json`, and in a
workflow's `container:` or `services:`. Read it before adding or changing an
image reference in any of them.

## Pin every image by digest, with its tag in front

```dockerfile
FROM debian:13.8@sha256:3cda3ca472ce45507a5109c6a3907093e24d9ae67d55954c9a07a45665dafba2
```

**Why:** a tag can be pushed again with new content, which every build then runs
with no diff to review. The digest names the bytes, and the tag in front tells
the reader, and Renovate, which version they are, as
[security.md › Pin every dependency to its content](../cross-cutting-concerns/security.md#pin-every-dependency-to-its-content-and-have-ci-assert-the-pin)
asks.

**Checked by:** `lint-setup` (`image-digest`).

- **Every image reference**: `FROM` and `COPY --from=` in a Dockerfile, the
  dev container's `image`, and a workflow job's `container:` and `services:`.
  `scratch`, an earlier stage and a name built from an `ARG` are not images.
- **Renovate updates tag and digest together**, and adds the digest to an image
  added without one, through `docker:pinDigests` in the shared
  [base preset](../../renovate/base.json). Renovate dates a tag only on Docker
  Hub, so the 14-day hold applies there and nowhere else: prefer an image from
  Docker Hub, and for a tool copied from another registry see
  [Take a tool from its GitHub release](#take-a-tool-from-its-github-release-by-checksum-when-its-registry-does-not-date-tags).
- `iglootools repo lint-setup` checks the Dockerfiles and the dev container
  (`image-digest`). A workflow's images are left to review.

## Take a tool from its GitHub release by checksum when its registry does not date tags

When the image a Dockerfile copies a tool from lives on a registry that does not
date its tags, such as `ghcr.io`, add the tool's release asset by checksum
instead, one stage per architecture:

```dockerfile
FROM scratch AS uv-amd64
ADD --checksum=sha256:<hash> https://github.com/astral-sh/uv/releases/download/<version>/uv-x86_64-unknown-linux-gnu.tar.gz /uv.tar.gz
FROM scratch AS uv-arm64
ADD --checksum=sha256:<hash> https://github.com/astral-sh/uv/releases/download/<version>/uv-aarch64-unknown-linux-gnu.tar.gz /uv.tar.gz
FROM uv-${TARGETARCH} AS uv

FROM <base>:<tag>@sha256:<digest>
COPY --from=uv /uv.tar.gz /tmp/
```

**Why:** Renovate dates an image's tag only on Docker Hub, so on any other
registry it cannot hold a bump 14 days: either the pin moves the day a release
is out or, pinned by tag through a dated datasource, it loses its digest. A
release asset is dated and has a checksum, so the copy is pinned by content and
held, as
[security.md › Supply Chain](../cross-cutting-concerns/security.md#supply-chain)
asks.

**Not checked:** a check is not written yet: it would flag a `COPY --from` an
image on a registry other than Docker Hub.

- `ADD --checksum` fails the build when the download differs from the hash.
- **Renovate moves the version and every checksum together** through the
  [base preset](../../renovate/base.json)'s manager for
  `ADD --checksum=sha256:<hash> https://github.com/<owner>/<repo>/releases/download/<tag>/`,
  which computes each asset's new checksum from the release.
- `TARGETARCH` is set by BuildKit, which builds only the stage the target
  platform names.

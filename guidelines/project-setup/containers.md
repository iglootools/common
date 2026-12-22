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

- **Every image reference**: `FROM` and `COPY --from=` in a Dockerfile, the
  dev container's `image`, and a workflow job's `container:` and `services:`.
  `scratch`, an earlier stage and a name built from an `ARG` are not images.
- **Renovate updates tag and digest together**, and adds the digest to an image
  added without one, through `docker:pinDigests` in the shared
  [base preset](../../renovate/base.json). Docker Hub and most registries date
  their tags, so the 14-day hold applies.
- `iglootools repo lint-setup` checks the Dockerfiles and the dev container
  (`image-digest`). A workflow's images are left to review.

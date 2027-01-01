#!/usr/bin/env bash
# Rename pins to commonpins, then adoption to pins, and move `pins lint` into it.
# Run it from the repository root, then `uv run --no-sync iglootools repo checks fmt`.
set -euo pipefail

for root in src/iglootools tests; do
  git mv "$root/pins" "$root/commonpins"
  git mv "$root/adoption" "$root/pins"
done
git mv src/iglootools/commonpins/cli/repo/lint_cmd.py src/iglootools/pins/cli/repo/
git mv src/iglootools/commonpins/cli/workspace/lint_cmd.py src/iglootools/pins/cli/workspace/
git rm -rqf src/iglootools/commonpins/cli

# In this order: each name is free by the time another package takes it.
git ls-files -z -- src tests docs guidelines |
  grep -zE '\.(py|md)$' |
  xargs -0 perl -pi -e '
    s/\biglootools\.pins\b(?!\.cli)/iglootools.commonpins/g;
    s/\biglootools\.adoption\b/iglootools.pins/g;
  '

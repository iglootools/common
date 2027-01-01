#!/usr/bin/env bash
# Move what other domains read of a project from project to projectfacts.
# Run it from the repository root, then `uv run --no-sync iglootools repo checks fmt`.
set -euo pipefail

facts=(declared errors keyproblems locks metadata owncommands reading settings tasks)
src=src/iglootools

mkdir -p "$src/projectfacts" tests/projectfacts
cp tests/project/__init__.py tests/projectfacts/
git mv "$src/project/__init__.py" "$src/projectfacts/"
for name in "${facts[@]}"; do
  git mv "$src/project/$name.py" "$src/projectfacts/"
done
for name in locks metadata owncommands settings tasks; do
  git mv "tests/project/test_$name.py" tests/projectfacts/
done
echo '"""Run, clean, build and record the project a command works on."""' \
  >"$src/project/__init__.py"
git add "$src/project" tests/projectfacts

names=$(IFS='|' && echo "${facts[*]}")
export names
# shellcheck disable=SC2016 # Perl reads $ENV{names} and its captures, not the shell.
git ls-files -z -- src tests docs guidelines AGENTS.md |
  grep -zE '\.(py|md)$' |
  xargs -0 perl -pi -e '
    s/\biglootools([.\/])project\1($ENV{names})\b/iglootools$1projectfacts$1$2/g;
    s/\bfrom iglootools\.project import (?=(?:$ENV{names})\b)/from iglootools.projectfacts import /g;
  '

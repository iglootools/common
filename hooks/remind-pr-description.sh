#!/usr/bin/env bash
#
# PostToolUse hook on Bash. After Claude pushes a branch with an open pull request
# (`git push`), remind it to read the pull request's title and description again against
# the branch, and update them when the push changed what they describe, as
# guidelines/coding/git.md › Keep the description true to the branch after every push
# says. A rebase, a folded fixup or a new commit easily leaves the description behind, and
# nothing fails when it does. It never blocks.
#
# Runs after the push rather than before it: the description is compared with what the
# pull request now holds. It asks GitHub whether the branch has an open pull request, and
# stays quiet when it has none, or when gh is missing or cannot answer.
#
# Try it:
#     echo '{"tool_input":{"command":"git push --force-with-lease"}}' \
#       | CLAUDE_PROJECT_DIR="$PWD" bash hooks/remind-pr-description.sh
#
# Written for bash 3.2, and without jq: the check only needs a match on the raw JSON, and
# a false match costs one extra call to gh.
set -euo pipefail

push_command='(^|[^[:alnum:]_-])git[[:space:]]+push([^[:alnum:]_-]|$)'

event="$(cat)"
grep -qE "$push_command" <<<"$event" || exit 0

project_dir="${CLAUDE_PROJECT_DIR:-$PWD}"
branch="$(git -C "$project_dir" branch --show-current 2>/dev/null)" || exit 0
[[ -z "$branch" ]] && exit 0

command -v gh >/dev/null 2>&1 || exit 0
pr="$(cd "$project_dir" && gh pr view "$branch" --json number,state -q 'select(.state == "OPEN") | .number' 2>/dev/null)" || exit 0
[[ -z "$pr" ]] && exit 0

base="$(git -C "$project_dir" symbolic-ref -q --short refs/remotes/origin/HEAD 2>/dev/null || echo origin/main)"

# A branch name or a path may hold a quote or a backslash, which would end the JSON
# string below early.
json_escape() { sed -e 's/\\/\\\\/g' -e 's/"/\\"/g' <<<"$1"; }
branch="$(json_escape "$branch")"
base="$(json_escape "$base")"
guideline="$(json_escape "${CLAUDE_PLUGIN_ROOT:-$project_dir}/guidelines/coding/git.md")"
cat <<JSON
{
  "hookSpecificOutput": {
    "hookEventName": "PostToolUse",
    "additionalContext": "${branch} has an open pull request, #${pr}. Read its title and description (\`gh pr view ${pr}\`) against the branch (\`git log --reverse ${base}..\`). If this push changed what they describe (a rebase, a folded fixup, a new commit, an answer to a review), update them with \`gh pr edit ${pr}\`, as ${guideline} › Keep the description true to the branch after every push says. If they still match, go ahead."
  }
}
JSON

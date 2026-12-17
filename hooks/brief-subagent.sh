#!/usr/bin/env bash
#
# SubagentStart hook. A subagent does not receive what the SessionStart hook emits, so
# without this it works without the guideline indexes, and follows the shared rules only
# if its brief happens to name them. This gives every subagent the paths of the indexes
# and of the project's own guidelines, and asks it to read them before changing anything.
#
# Paths, not the indexes themselves: the indexes and a project's entry file come close to
# the 10,000 characters Claude Code keeps of a hook's additionalContext, and a subagent
# that only searches or reads needs none of it. One that changes files reads the indexes,
# then the files their rows send it to, as the parent session does.
#
# Common wires it in its own .claude/settings.json too, where the guidelines are found
# under the project rather than the plugin.
#
# Try it:
#     echo '{"hook_event_name":"SubagentStart","agent_type":"general-purpose"}' \
#       | CLAUDE_PROJECT_DIR="$PWD" bash hooks/brief-subagent.sh
#
# Written for bash 3.2, and without jq.
set -euo pipefail

cat >/dev/null # the event: every subagent gets the same brief

project_dir="${CLAUDE_PROJECT_DIR:-$PWD}"
guidelines="${CLAUDE_PLUGIN_ROOT:-$project_dir}/guidelines"

indexes="$guidelines/README.md"
for dir in "$guidelines"/*/; do
  indexes="$indexes, ${dir}README.md"
done

project_guidelines=""
for candidate in docs/guidelines.md docs/guidelines/README.md; do
  if [[ -e "$project_dir/$candidate" ]]; then
    project_guidelines=" This project's own guidelines, which override the shared ones, start at $project_dir/$candidate."
    break
  fi
done

# A path may hold a quote or a backslash, which would end the JSON string below early.
json_escape() { sed -e 's/\\/\\\\/g' -e 's/"/\\"/g' <<<"$1"; }
brief="$(json_escape "This project follows the iglootools guidelines. Before you change any file, read their indexes: ${indexes}. Then read in full every guideline file their rows send you to for the change, such as coding/general.md for any code change and coding/git.md before committing.${project_guidelines} If you only search or read, you need not read them. Follow the workflow your brief names (interactive, PR-driven or autonomous, as coding/workflow.md describes); if it names none, do not commit or push, and report back instead.")"
cat <<JSON
{
  "hookSpecificOutput": {
    "hookEventName": "SubagentStart",
    "additionalContext": "${brief}"
  }
}
JSON

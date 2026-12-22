#!/bin/bash
# Stops Claude from committing work that fails the quick checks. Exit code 2 blocks the command.
command=$(jq -r '.tool_input.command // ""')
[[ "$command" =~ git[[:space:]]+([^\&\|\;]*[[:space:]])?commit ]] || exit 0
cd "$CLAUDE_PROJECT_DIR" || exit 0
python=.venv/bin/python
if [ ! -x "$python" ]; then
  echo "Set up the project first (see Commands in CLAUDE.md), then commit." >&2
  exit 2
fi
if ! output=$("$python" scripts/check.py --fast 2>&1); then
  echo "Commit stopped: checks failed. Fix the cause, do not bypass this." >&2
  echo "$output" | tail -40 >&2
  exit 2
fi

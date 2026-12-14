#!/usr/bin/env bash
# Workflows pass literal, disjoint data paths. Only stage files that exist.
set -eu
for path in "$@"; do
  if test -e "$path"; then git add -- "$path"; fi
done
if git diff --cached --quiet; then exit 0; fi
git config user.name 'github-actions[bot]'
git config user.email '41898282+github-actions[bot]@users.noreply.github.com'
git commit -m "Update verified Krillion data ($GITHUB_WORKFLOW)"
for delay in 0 2 5; do
  sleep "$delay"
  git pull --rebase origin main
  if git push origin HEAD:main; then exit 0; fi
done
exit 1

#!/usr/bin/env bash
# One-time setup: creates a GitHub repo for each local service folder and pushes it.
# Needs the GitHub CLI signed in (`gh auth login`). Repos are created PUBLIC; set
# VISIBILITY=private to change that.
set -euo pipefail

OWNER="${OWNER:-divyajain987}"
VISIBILITY="${VISIBILITY:-public}"
PARENT="$(cd "$(dirname "$0")/../.." && pwd)"
REPOS=(owlmate-db owlmate-data owlmate-ai owlmate-gateway owlmate-qbank owlmate-web)

for repo in "${REPOS[@]}"; do
  dir="$PARENT/$repo"
  if gh repo view "$OWNER/$repo" >/dev/null 2>&1; then
    echo "• $OWNER/$repo already exists, skipping create"
  else
    gh repo create "$OWNER/$repo" "--$VISIBILITY" --source "$dir" --remote origin
  fi
  git -C "$dir" remote get-url origin >/dev/null 2>&1 || git -C "$dir" remote add origin "git@github.com:$OWNER/$repo.git"
  git -C "$dir" push -u origin main
done

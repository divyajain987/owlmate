#!/usr/bin/env bash
# Clones every OwlMate service repo next to this one, for local development with docker-compose.
set -euo pipefail

OWNER="${OWNER:-divyajain987}"
PARENT="$(cd "$(dirname "$0")/../.." && pwd)"
REPOS=(owlmate-db owlmate-data owlmate-ai owlmate-gateway owlmate-qbank owlmate-web)

for repo in "${REPOS[@]}"; do
  if [ -d "$PARENT/$repo/.git" ]; then
    echo "✓ $repo already present"
  else
    git clone "git@github.com:$OWNER/$repo.git" "$PARENT/$repo"
  fi
done

#!/usr/bin/env bash
# Saves the record of locked tests to its own branch on GitHub. Run it after each `freeze` and each green `verify`.
# Usage: scripts/backup-locked-tests.sh "<why, for example: FEAT-001 frozen>"
#
# The branch holds only state.json, status.json, baselines/ and backup/ from .harness/.
# out/ and sessions/ hold raw logs and this repo is public, so nothing else is ever added.
# It never touches your branch, index or working files.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
branch=harness-records
why=${1:?say why, for example: FEAT-001 frozen}

index=$(mktemp -u)
trap 'unlink "$index" 2>/dev/null || true' EXIT
export GIT_INDEX_FILE=$index

for item in state.json status.json baselines backup; do
  [ -e ".harness/$item" ] || continue
  find ".harness/$item" -type f -print0 | while IFS= read -r -d '' file; do
    git update-index --add --cacheinfo "100644,$(git hash-object -w -- "$file"),${file#.harness/}"
  done
done
[ -n "$(git ls-files)" ] || { echo "nothing to back up yet" >&2; exit 1; }

outside=$(git ls-files | grep -vE '^(state\.json|status\.json|baselines/.+|backup/.+)$' || true)
[ -z "$outside" ] || { echo "refusing to save: $outside" >&2; exit 1; }

parent=()
if git fetch --quiet origin "refs/heads/$branch" 2>/dev/null; then parent=(-p "$(git rev-parse FETCH_HEAD)"); fi
tree=$(git write-tree)
if [ ${#parent[@]} -gt 0 ] && [ "$tree" = "$(git rev-parse "FETCH_HEAD^{tree}")" ]; then echo "already saved"; exit 0; fi
commit=$(git commit-tree "$tree" "${parent[@]}" -m "Locked-test record: $why" -m "Code: $(git rev-parse --short HEAD) on $(git branch --show-current)")
git push --quiet origin "$commit:refs/heads/$branch"
echo "saved to $branch: $(git ls-files | wc -l) files, commit ${commit:0:7}"

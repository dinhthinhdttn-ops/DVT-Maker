#!/usr/bin/env bash
# Usage: publish_results.sh <name> <dir>  -> commits <dir> to branch results/<name>
set -u
name="$1"; dir="$2"
tmp=$(mktemp -d)
cp -r "$dir"/. "$tmp"/ 2>/dev/null || true
cd "$tmp"
git init -q
git checkout -q -b "results/$name"
git config user.name "ci"; git config user.email "ci@users.noreply.github.com"
echo "run ${GITHUB_RUN_ID:-local} $(date -u)" > RUN.txt
git add -A && git commit -qm "results $name ${GITHUB_RUN_ID:-}"
git push -q -f "https://x-access-token:${GH_TOKEN}@github.com/${GITHUB_REPOSITORY}.git" "results/$name"

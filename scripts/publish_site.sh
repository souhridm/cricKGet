#!/usr/bin/env bash
# Publish site/ to GitHub Pages as one fresh commit (no history, so the repo stays the size of one build).
#   scripts/publish_site.sh [owner/repo]     default souhridm/cricKGet-site (public; Pages serves its main branch)
# Build first: python3 -I scripts/render.py && python3 -I scripts/build_site.py
set -euo pipefail
REPO="${1:-souhridm/cricKGet-site}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
WORK="${CRICKGET_PAGES_DIR:-$HOME/laptop_data/cricKGet-site}"
[ -f "$ROOT/site/index.html" ] || { echo "no site/ build; run scripts/build_site.py first" >&2; exit 1; }
mkdir -p "$WORK"
rsync -a --delete --exclude .git "$ROOT/site/" "$WORK/"
touch "$WORK/.nojekyll"
cd "$WORK"
[ -d .git ] || { git init -q -b main; git remote add origin "git@github.com:$REPO.git"; }
git checkout -q --orphan publish
git add -A
git commit -qm "cricKGet website build $(date +%F)"
git branch -D main -q 2>/dev/null || true
git branch -m main
git push -q -f origin main
echo "pushed $(du -sh --exclude .git . 2>/dev/null | cut -f1 || du -sh . | cut -f1) to $REPO"

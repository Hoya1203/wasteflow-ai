#!/usr/bin/env bash
# Push WasteFlow AI to GitHub and publish the static dashboard.
#
#   ./scripts/deploy_github.sh                 # repo must already exist
#
# Requires: gh (authenticated as the repo owner), git, python3.
# The assistant's GitHub App can write contents but cannot create repositories
# or enable Pages through the API, so this script:
#   1. publishes web/ to docs/
#   2. pushes main
#   3. pushes a gh-pages branch containing the site at the root
#   4. tries the Pages API and explains the one-click fallback
set -euo pipefail

REPO="${REPO:-Hoya1203/wasteflow-ai}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

if ! gh repo view "$REPO" >/dev/null 2>&1; then
  echo "repository $REPO does not exist yet." >&2
  echo "Create it first (empty, public, no README):" >&2
  echo "  https://github.com/new?name=$(basename "$REPO")&owner=$(dirname "$REPO")&visibility=public" >&2
  exit 2
fi

echo "==> publish web/ to docs/"
python3 scripts/publish_web.py >/dev/null
python3 scripts/build_single_file.py >/dev/null

echo "==> commit any pending changes"
git add -A
if ! git diff --cached --quiet; then
  git -c user.name="Hoya1203" -c user.email="leejh12031203@gmail.com" \
      commit -m "Publish WasteFlow AI demo build"
fi

if ! git rev-parse --verify HEAD >/dev/null 2>&1; then
  echo "no commits yet; creating the initial commit" >&2
  git -c user.name="Hoya1203" -c user.email="leejh12031203@gmail.com" \
      commit --allow-empty -m "Initial commit"
fi

echo "==> push main"
git branch -M main
git remote remove origin 2>/dev/null || true
git remote add origin "https://github.com/$REPO.git"
git push -u origin main

echo "==> build gh-pages branch"
TMP="$(mktemp -d)"
cp -R docs/. "$TMP/"
(
  cd "$TMP"
  git init -q
  git config user.name "Hoya1203"
  git config user.email "leejh12031203@gmail.com"
  git add -A
  git -c core.autocrlf=false commit -q -m "Deploy WasteFlow AI dashboard"
  git push --force "https://github.com/$REPO.git" HEAD:gh-pages
)
rm -rf "$TMP"

echo "==> try to enable GitHub Pages"
if gh api -X POST "repos/$REPO/pages" \
     -f "source[branch]=gh-pages" -f "source[path]=/" >/dev/null 2>&1; then
  echo "Pages enabled from gh-pages"
else
  echo "Pages API refused (the app lacks the pages permission)."
  echo "Pushing a gh-pages branch usually enables Pages automatically; check:"
  echo "  gh api repos/$REPO/pages --jq .html_url"
  echo "If it is still 404, open https://github.com/$REPO/settings/pages and set"
  echo "Source = Deploy from a branch, Branch = gh-pages / (root)."
fi

echo "==> verify"
sleep 8
curl -s -o /dev/null -w "site %{http_code}\n" "https://$(echo "$REPO" | tr '[:upper:]' '[:lower:]' | cut -d/ -f1).github.io/$(basename "$REPO")/" || true

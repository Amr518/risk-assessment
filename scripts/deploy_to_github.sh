#!/bin/bash
set -e

REPO_DIR="/home/agent-ai/Documents/antigravity/risk-assessment"
PRJ_DIR="/home/agent-ai/Documents/antigravity/clever-galileo/workspace/PRJ-29-enterprise-ra-ptw"
COMMIT_MSG="${1:-Update AEC Cooling Risk Assessment & PTW System}"

echo "1. Rebuilding offline standalone HTML bundle..."
python3 "${PRJ_DIR}/scripts/build_offline.py"

echo "2. Syncing updated files to GitHub repository directory..."
cp "${PRJ_DIR}/offline/index.html" "${REPO_DIR}/index.html"
cp -r "${PRJ_DIR}/data" "${REPO_DIR}/"
cp -r "${PRJ_DIR}/scripts" "${REPO_DIR}/"
mkdir -p "${REPO_DIR}/backend"
cp -r "${PRJ_DIR}/backend/app" "${PRJ_DIR}/backend/tests" "${PRJ_DIR}/backend/"*.py "${PRJ_DIR}/backend/"*.txt "${PRJ_DIR}/backend/"*.toml "${PRJ_DIR}/backend/Dockerfile" "${REPO_DIR}/backend/" 2>/dev/null || true

echo "3. Committing and pushing to GitHub (Amr518/risk-assessment)..."
cd "${REPO_DIR}"
git add .
if git diff --staged --quiet; then
    echo "No changes to commit. Repository is already up to date."
else
    git commit -m "${COMMIT_MSG}"
    git push origin main
    echo "✅ Successfully deployed to GitHub! Live site updates automatically at: https://amr518.github.io/risk-assessment/"
fi

#!/bin/bash

CURRENT_BRANCH=$(git rev-parse --abbrev-ref HEAD)

source ./venv/Scripts/activate
sphinx-build -b html docs/source docs/build -E -W
if [ $? -ne 0 ]; then
  echo "sphinx-build encountered an error."

  exit 1
fi

TEMP_DIR=$(mktemp -d)
mv docs/build/* "${TEMP_DIR}"

git checkout docs
mv "${TEMP_DIR}"/* .
git add -A

if git diff --staged --quiet; then
  echo "No changes to commit."
else
  git commit -m "Update documentation"
  git push
fi

git checkout "${CURRENT_BRANCH}"
read -n 1 -s -r -p ""

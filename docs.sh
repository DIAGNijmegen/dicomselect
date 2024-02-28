#!/bin/bash

source ./venv/Scripts/activate
sphinx-build -b html dicomselect-docs docs -E -W
if [ $? -ne 0 ]; then
  echo "sphinx-build encountered an error."
  exit 1
fi

echo "$PWD/docs/index.html"

read -n 1 -s -r -p ""

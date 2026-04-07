#!/bin/bash

cp ./.pypirc $HOME/.pypirc
uv venv
uv build
uvx twine upload --repository pypi dist/*
read -n 1 -s -r -p ""
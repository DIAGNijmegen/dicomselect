& .\.venv\Scripts\activate.ps1
pip install --quiet build twine
Copy-Item .\.pypirc $env:USERPROFILE\.pypirc
python -m build
twine upload --repository pypi dist/*
Read-Host -Prompt "Press any key to continue"
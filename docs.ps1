& .\.venv\Scripts\activate.ps1
sphinx-build -b html dicomselect-docs docs -E -W
if ($LASTEXITCODE -ne 0) {
    Write-Host "sphinx-build encountered an error."
    exit 1
}

Write-Host "$PWD\docs\index.html"

Read-Host -Prompt "Press any key to continue"

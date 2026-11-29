# Enregistrement de la démonstration d'AMR (lot M), sur le PC d'Audric.
# Lancé par la commande donnée dans la conversation, avec le commit du kit :
#   powershell -ExecutionPolicy Bypass -File enregistrer.ps1 -Commit <sha>
# Ce script ne change rien à ta configuration : il vérifie Claude Code et uv, télécharge
# le kit à ce commit, lance l'enregistrement (10 à 25 minutes, sans toi), puis ouvre le
# dossier où se trouve le zip à me transmettre. Rien n'est envoyé nulle part.
param([Parameter(Mandatory=$true)][string]$Commit)
$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

function Etape($texte) { Write-Host ""; Write-Host "== $texte" -ForegroundColor Cyan }

Etape "1. Claude Code"
if (-not (Get-Command claude -ErrorAction SilentlyContinue)) {
  Write-Host "La commande claude est introuvable." -ForegroundColor Red
  Write-Host "Installe Claude Code :  irm https://claude.ai/install.ps1 | iex"
  Write-Host "Puis tape  claude  une fois pour te connecter, ferme-le, et relance la commande de la conversation."
  exit 1
}
claude --version

Etape "2. uv"
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
  Write-Host "uv absent : installation (site officiel astral.sh)."
  powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
  $env:Path = "$HOME\.local\bin;$env:Path"
}
uv --version

Etape "3. Version 0.1.3 d'AMR sur PyPI"
try {
  Invoke-WebRequest -UseBasicParsing "https://pypi.org/pypi/mandatia/0.1.3/json" | Out-Null
  Write-Host "mandatia 0.1.3 est publiée."
} catch {
  Write-Host "La version 0.1.3 n'est pas encore publiée sur PyPI." -ForegroundColor Red
  Write-Host "Fais d'abord les gestes sur GitHub (fusion de la demande #22, version v0.1.3, Approve), attends que l'action soit verte, puis relance."
  exit 1
}

Etape "4. Kit d'enregistrement au commit $Commit"
$bureau = [Environment]::GetFolderPath("Desktop")
$racine = Join-Path $bureau "mandatia-demo"
New-Item -ItemType Directory -Force -Path $racine | Out-Null
$zip = Join-Path $racine "kit-$Commit.zip"
Invoke-WebRequest -UseBasicParsing "https://codeload.github.com/JC7333/amr-site/zip/$Commit" -OutFile $zip
Expand-Archive -Force $zip -DestinationPath $racine
$kit = Get-ChildItem $racine -Directory | Where-Object { $_.Name -like "amr-site-*" } | Sort-Object LastWriteTime -Descending | Select-Object -First 1
$session = Join-Path $kit.FullName "tools\session"
Write-Host "Kit : $session"

Etape "5. Enregistrement (10 à 25 minutes, tu peux laisser l'écran)"
$sortie = Join-Path $racine ("session-" + (Get-Date -Format "yyyy-MM-dd-HHmm"))
$env:PYTHONUTF8 = "1"
Push-Location $session
uv run --no-project --python 3.12 --with "mandatia==0.1.3" python enregistrer.py --commit $Commit --sortie $sortie
$code = $LASTEXITCODE
Pop-Location

Etape "6. Fichier à transmettre"
$fichier = Get-ChildItem $sortie -Filter "session-*.zip" -ErrorAction SilentlyContinue | Select-Object -First 1
if ($fichier) {
  Write-Host "Joins ce fichier dans la conversation Claude :" -ForegroundColor Green
  Write-Host $fichier.FullName
  explorer.exe "/select,$($fichier.FullName)"
} else {
  Write-Host "Pas de zip. Fais une capture de cette fenêtre et envoie-la dans la conversation." -ForegroundColor Red
}
if ($code -ne 0) { Write-Host "La vérification finale n'est pas verte : transmets quand même le zip et une capture de cette fenêtre." -ForegroundColor Yellow }

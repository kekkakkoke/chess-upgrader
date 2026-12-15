# Build ChessUpgrader.exe on Windows.
# Requirements: Python 3.10+ (python.org, Tk included), internet for pip.
# Put the bundled skin at %APPDATA%\chess_upgrader\skins\chesscom_neo
# (it is created after running the game/source once) or copy a
# chesscom_neo folder next to this script.
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$Version = "1.5.1"
$Game = Join-Path (Split-Path $PSScriptRoot -Parent) "chess_upgrader.py"
$Park = Join-Path (Split-Path $PSScriptRoot -Parent) "park_skins"
$ParkArgs = @()
if (Test-Path $Park) {
    $ParkArgs += @("--add-data", "$Park;park_skins")
}
$Skin = Join-Path $env:APPDATA "chess_upgrader\skins\chesscom_neo"
if (-not (Test-Path $Skin)) {
    $Skin = Join-Path $PSScriptRoot "chesscom_neo"
}
if (-not (Test-Path $Skin)) {
    throw "Missing bundled skin: $Skin"
}
py -m pip install --upgrade pip pyinstaller pillow paho-mqtt cryptography
py -m PyInstaller --onefile --noconsole --clean --noconfirm `
    --name ChessUpgrader `
    --icon "$PSScriptRoot\chess-upgrader.ico" `
    --add-data "$Skin;chesscom_neo" `
    --add-data "$PSScriptRoot\chess-upgrader.png;." `
    --hidden-import PIL._tkinter_finder `
    --hidden-import paho.mqtt.client `
    --hidden-import cryptography.hazmat.primitives.ciphers.aead `
    --hidden-import cryptography.hazmat.primitives.asymmetric.ed25519 `
    @ParkArgs `
    "$Game"
Copy-Item "dist\ChessUpgrader.exe" "ChessUpgrader-$Version-win64.exe" -Force
Write-Host "Built: $PSScriptRoot\ChessUpgrader-$Version-win64.exe"

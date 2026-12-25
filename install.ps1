$ErrorActionPreference = 'Stop'
$repo = 'ulekpro100-glitch/ChessBot'
$tag = 'v1.0.10'
$asset = 'ChessBot-v1.0.10-windows-x64.zip'
$expectedHash = 'e7a6f6332eed2e157fab7fd2e0fab318254dafc1545007dd0b7e30c2da478347'
$url = "https://github.com/$repo/releases/download/$tag/$asset"

if ($env:CHESSBOT_INSTALL_DIR) {
    $installDir = $env:CHESSBOT_INSTALL_DIR
} else {
    $installDir = Join-Path $env:LOCALAPPDATA 'ChessBot'
}

$tmp = Join-Path $env:TEMP ("ChessBot-install-" + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $tmp -Force | Out-Null
try {
    Write-Host "Downloading ChessBot $tag..."
    $zip = Join-Path $tmp 'game.zip'
    Invoke-WebRequest -Uri $url -OutFile $zip -UseBasicParsing
    if ((Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash -ne $expectedHash) {
        throw 'ChessBot archive SHA-256 mismatch. Installation stopped.'
    }
    Expand-Archive -Path $zip -DestinationPath (Join-Path $tmp 'extract') -Force
    $src = Get-Item -LiteralPath (Join-Path $tmp "extract\ChessBot-$tag-windows-x64")

    if (-not $src -or -not (Test-Path (Join-Path $src.FullName 'ChessBot.exe') -PathType Leaf)) {
        throw 'ChessBot.exe is missing from the release archive.'
    }
    $exe = Join-Path $installDir 'ChessBot.exe'
    if (Get-Process -Name ChessBot -ErrorAction SilentlyContinue | Where-Object { $_.Path -eq $exe }) {
        throw 'Close ChessBot and run the installer again.'
    }
    New-Item -ItemType Directory -Path $installDir -Force | Out-Null
    foreach ($item in Get-ChildItem -LiteralPath $src.FullName -Force) {
        if ($item.Name -in @('settings.json', 'opponents.json', 'games') -and
            (Test-Path -LiteralPath (Join-Path $installDir $item.Name))) { continue }
        Copy-Item -LiteralPath $item.FullName -Destination $installDir -Recurse -Force
    }

    $ws = New-Object -ComObject WScript.Shell
    $desktop = [Environment]::GetFolderPath('Desktop')
    $lnk = $ws.CreateShortcut((Join-Path $desktop 'ChessBot.lnk'))
    $lnk.TargetPath = $exe
    $lnk.WorkingDirectory = $installDir
    $lnk.Save()

    Write-Host "Installed to $installDir"
    Write-Host "Desktop shortcut created: ChessBot"
    if ($env:CHESSBOT_NO_LAUNCH -ne '1') {
        Start-Process -FilePath $exe -WorkingDirectory $installDir
    }
} finally {
    Remove-Item $tmp -Recurse -Force -ErrorAction SilentlyContinue
}

$ErrorActionPreference = "Continue"

$ffmpegDir = "C:\Users\acer\Downloads\ffmpeg"
$downloadDir = "C:\Users\acer\Downloads\ffmpeg_tmp"
$zipFile = "$downloadDir\ffmpeg.zip"

if (Test-Path "$ffmpegDir\bin\ffmpeg.exe") {
    Write-Host "FFmpeg already installed"
    & "$ffmpegDir\bin\ffmpeg.exe" -version 2>&1 | Select-Object -First 1
    exit 0
}

Write-Host "Downloading FFmpeg to $downloadDir..."

if (Test-Path $downloadDir) {
    Remove-Item -Path $downloadDir -Recurse -Force
}
New-Item -ItemType Directory -Force -Path $downloadDir | Out-Null

$url_64bit = "https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-win64-gpl.zip"

try {
    Write-Host "Downloading..."
    $webClient = New-Object System.Net.WebClient
    $webClient.DownloadFile($url_64bit, $zipFile)
    
    Write-Host "Downloaded, extracting..."
    Expand-Archive -Path $zipFile -DestinationPath $downloadDir
    
    Write-Host "Looking for extracted folder..."
    Start-Sleep -Seconds 2
    
    $items = Get-ChildItem -Path $downloadDir
    Write-Host "Contents: $($items | Select-Object -ExpandProperty Name)"
    
    $extractedFolder = $items | Where-Object { $_.PSIsContainer -and $_.Name -like "ffmpeg-*" } | Select-Object -First 1
    
    if ($extractedFolder) {
        Write-Host "Found: $($extractedFolder.FullName)"
        New-Item -ItemType Directory -Force -Path "$ffmpegDir\bin" | Out-Null
        
        $binPath = Join-Path $extractedFolder.FullName "bin"
        if (Test-Path $binPath) {
            Copy-Item -Path "$binPath\*" -Destination "$ffmpegDir\bin\" -Force
            Write-Host "Installation complete at: $ffmpegDir"
        }
    }
    else {
        Write-Host "Error: Could not find ffmpeg folder"
        Write-Host "Contents:"
        Get-ChildItem -Path $downloadDir -Recurse | Select-Object -ExpandProperty Name
        exit 1
    }
}
catch {
    Write-Host "Error: $($_.Exception.Message)"
    exit 1
}

Write-Host "Adding to PATH..."
$currentPath = [Environment]::GetEnvironmentVariable("Path", "User")
if ($currentPath -notlike "*$ffmpegDir\bin*") {
    $newPath = "$currentPath;$ffmpegDir\bin"
    [Environment]::SetEnvironmentVariable("Path", $newPath, "User")
}

Write-Host "Done! Close and reopen terminal to use ffmpeg"

param([string]$FfmpegPath, [string]$FfmpegLicenses)

$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
try {
    $python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
    if (-not (Test-Path -LiteralPath $python)) {
        & py -3.11 -m venv .venv
        if ($LASTEXITCODE -ne 0) { throw 'Creating the Python 3.11 virtual environment failed.' }
    }
    & $python -m pip install --disable-pip-version-check -r requirements-build.txt
    if ($LASTEXITCODE -ne 0) { throw 'Installing build dependencies failed.' }

    # Embed the pinned Windows build with a stable executable name.
    $usesWheelFfmpeg = -not $FfmpegPath
    if ($usesWheelFfmpeg) {
        $FfmpegPath = & $python -c "import imageio_ffmpeg as f; from pathlib import Path; print(next((Path(f.__file__).parent / 'binaries').glob('ffmpeg*.exe')))"
        if ($LASTEXITCODE -ne 0) { throw 'Packaged Windows FFmpeg was not found.' }
    }
    $encoders = & $FfmpegPath -hide_banner -encoders
    if ($LASTEXITCODE -ne 0 -or -not ($encoders -match '\blibmp3lame\b')) {
        throw 'The selected FFmpeg must support libmp3lame.'
    }
    $stageDir = New-Item -ItemType Directory -Force -Path 'build\tools'
    $ffmpeg = Join-Path $stageDir.FullName 'ffmpeg.exe'
    Copy-Item -LiteralPath $FfmpegPath -Destination $ffmpeg -Force
    # Keep the PyInstaller cache and build specification inside the project.
    $previousCache = $env:PYINSTALLER_CONFIG_DIR
    $env:PYINSTALLER_CONFIG_DIR = Join-Path $PSScriptRoot 'build\pyinstaller-cache'
    try {
        $icon = Join-Path $PSScriptRoot 'blbl_mp3\app.ico'
        & $python -m PyInstaller --clean --noconfirm --noupx --onedir --windowed --name BiliMP3 --icon $icon `
            --specpath build --workpath build --distpath dist --add-binary "${ffmpeg};." `
            --add-data "${icon};blbl_mp3" --hidden-import yt_dlp.extractor.bilibili --copy-metadata yt-dlp run_app.py
        if ($LASTEXITCODE -ne 0) { throw 'PyInstaller failed.' }
    }
    finally {
        $env:PYINSTALLER_CONFIG_DIR = $previousCache
    }

    $dist = Join-Path $PSScriptRoot 'dist'
    $bundle = Join-Path $dist 'BiliMP3'
    $packagedFfmpeg = Join-Path $bundle '_internal\ffmpeg.exe'
    & $packagedFfmpeg -hide_banner -loglevel error -f lavfi -i 'anullsrc=r=44100:cl=mono' -t 0.1 -c:a libmp3lame -f mp3 -y NUL
    if ($LASTEXITCODE -ne 0) { throw 'The packaged FFmpeg MP3 encoding check failed.' }

    Copy-Item -LiteralPath 'README.md','VERSION','LICENSE','THIRD_PARTY_NOTICES.md','CONTRIBUTING.md','SECURITY.md' -Destination $bundle
    $licenses = (New-Item -ItemType Directory -Force -Path (Join-Path $bundle 'licenses')).FullName
    Copy-Item -LiteralPath 'licenses\FFmpeg-GPL-3.0.txt' -Destination $licenses
    if ($FfmpegLicenses) {
        Copy-Item -Path (Join-Path $FfmpegLicenses '*.txt') -Destination $licenses
    }
    $ffmpegNotice = @(
        'https://ffmpeg.org/download.html'
        'https://github.com/FFmpeg/FFmpeg'
        if ($usesWheelFfmpeg) {
            'Binary from the pinned imageio-ffmpeg Windows wheel: https://www.gyan.dev/ffmpeg/builds/'
        } else {
            'Binary supplied via -FfmpegPath'
        }
        ('SHA-256: ' + (Get-FileHash -LiteralPath $packagedFfmpeg -Algorithm SHA256).Hash)
        ''
        (& $packagedFfmpeg -hide_banner -version)
        ''
        (& $packagedFfmpeg -hide_banner -L)
    )
    $ffmpegNotice | Out-File -Encoding utf8 -FilePath (Join-Path $licenses 'FFmpeg.txt')
    $basePrefix = & $python -c 'import sys; print(sys.base_prefix)'
    Copy-Item -LiteralPath (Join-Path $basePrefix 'LICENSE.txt') -Destination (Join-Path $licenses 'Python.txt')
    $sitePackages = Join-Path $PSScriptRoot '.venv\Lib\site-packages'
    Copy-Item -Path "$sitePackages\yt_dlp-*.dist-info\licenses\LICENSE" -Destination (Join-Path $licenses 'yt-dlp.txt')
    Copy-Item -Path "$sitePackages\imageio_ffmpeg-*.dist-info\licenses\LICENSE" -Destination (Join-Path $licenses 'imageio-ffmpeg.txt')
    Copy-Item -Path "$sitePackages\pyinstaller-*.dist-info\licenses\COPYING.txt" -Destination (Join-Path $licenses 'PyInstaller.txt')
    Copy-Item -Path "$bundle\_internal\_tk_data\license.terms" -Destination (Join-Path $licenses 'Tk.txt')

    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $archive = Join-Path $dist 'BiliMP3-Windows.zip'
    $tempArchive = Join-Path $dist ("BiliMP3-{0}.tmp" -f [guid]::NewGuid())
    try {
        [IO.Compression.ZipFile]::CreateFromDirectory($bundle, $tempArchive, [IO.Compression.CompressionLevel]::Optimal, $true)
        Move-Item -LiteralPath $tempArchive -Destination $archive -Force
    }
    finally {
        if (Test-Path -LiteralPath $tempArchive) { Remove-Item -LiteralPath $tempArchive }
    }
    Write-Output (Join-Path $bundle 'BiliMP3.exe')
    Write-Output $archive
}
finally {
    Pop-Location
}

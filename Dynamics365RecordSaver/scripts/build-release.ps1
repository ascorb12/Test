# Build release package with bundled browsers

$projectPath = "$PSScriptRoot\..\src\Dynamics365RecordSaver"
$outputPath = "$PSScriptRoot\..\release"

Write-Host "=" * 70
Write-Host "Building Dynamics 365 Record Saver Tool" -ForegroundColor Cyan
Write-Host "=" * 70
Write-Host ""

# Check if browsers are installed
$browserPath = "$projectPath\.playwright"
if (-not (Test-Path $browserPath)) {
    Write-Host "ERROR: Browsers not found at $browserPath" -ForegroundColor Red
    Write-Host ""
    Write-Host "Please run install-browsers.ps1 first!" -ForegroundColor Yellow
    Write-Host ""
    exit 1
}

Write-Host "Found bundled browsers at: $browserPath" -ForegroundColor Green
Write-Host ""

# Clean previous build
if (Test-Path $outputPath) {
    Write-Host "Cleaning previous build..."
    Remove-Item -Recurse -Force $outputPath
}

Write-Host "Building application..."
Write-Host ""

# Restore packages
Write-Host "Restoring NuGet packages..."
dotnet restore $projectPath
if ($LASTEXITCODE -ne 0) {
    Write-Host "ERROR: Package restore failed" -ForegroundColor Red
    exit 1
}

# Build and publish
Write-Host "Publishing self-contained build..."
dotnet publish $projectPath -c Release -r win-x64 --self-contained true -o $outputPath

if ($LASTEXITCODE -ne 0) {
    Write-Host ""
    Write-Host "ERROR: Build failed" -ForegroundColor Red
    exit 1
}

# Verify browser was included
Write-Host ""
Write-Host "Verifying bundled browser..."
$releaseBrowserPath = "$outputPath\.playwright"
if (Test-Path $releaseBrowserPath) {
    Write-Host "SUCCESS: Browser bundled successfully!" -ForegroundColor Green
} else {
    Write-Host "WARNING: Browser not found in output!" -ForegroundColor Yellow
    Write-Host "The application may not work correctly." -ForegroundColor Yellow
}

# Calculate package size
$size = (Get-ChildItem -Recurse $outputPath | Measure-Object -Property Length -Sum).Sum / 1MB

Write-Host ""
Write-Host "=" * 70
Write-Host "BUILD COMPLETE" -ForegroundColor Green
Write-Host "=" * 70
Write-Host ""
Write-Host "Output folder:    $outputPath" -ForegroundColor Cyan
Write-Host "Package size:     $([math]::Round($size, 2)) MB" -ForegroundColor Cyan
Write-Host "Main executable:  Dynamics365RecordSaver.exe" -ForegroundColor Cyan
Write-Host ""
Write-Host "DISTRIBUTION INSTRUCTIONS:" -ForegroundColor Yellow
Write-Host "1. Copy the entire 'release' folder to the target machine"
Write-Host "2. User simply runs Dynamics365RecordSaver.exe"
Write-Host "3. No .NET install required, no browser install required"
Write-Host ""
Write-Host "The application is completely self-contained!" -ForegroundColor Green
Write-Host ""

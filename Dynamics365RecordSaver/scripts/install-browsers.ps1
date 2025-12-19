# Install Playwright browsers to local .playwright folder for bundling
$env:PLAYWRIGHT_BROWSERS_PATH = "$PSScriptRoot\..\src\Dynamics365RecordSaver\.playwright"

Write-Host "Installing Playwright browsers to: $env:PLAYWRIGHT_BROWSERS_PATH"
Write-Host "This will download ~300MB of browser binaries..."
Write-Host ""

# Install only Chromium (we don't need Firefox/WebKit)
try {
    # First ensure Playwright CLI is available
    Write-Host "Installing Playwright CLI..."
    dotnet tool install --global Microsoft.Playwright.CLI --version 1.40.0 2>$null

    Write-Host "Installing Chromium browser..."
    playwright install chromium

    Write-Host ""
    Write-Host "Browser installation complete!" -ForegroundColor Green
    Write-Host "Browsers installed to: $env:PLAYWRIGHT_BROWSERS_PATH"
    Write-Host ""
    Write-Host "You can now run build-release.ps1 to create the distributable package."
}
catch {
    Write-Host ""
    Write-Host "Error installing browsers: $_" -ForegroundColor Red
    Write-Host ""
    Write-Host "Troubleshooting steps:" -ForegroundColor Yellow
    Write-Host "1. Ensure .NET 8 SDK is installed"
    Write-Host "2. Ensure you have internet connectivity"
    Write-Host "3. Try running as Administrator"
    exit 1
}

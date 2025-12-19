# Dynamics 365 Record Saver Tool

A professional .NET 8 WPF desktop application that automates opening and saving Dynamics 365 records in the browser to trigger client-side automation (JavaScript OnSave, Business Rules, etc.).

## Features

- ✅ **Zero Installation Required** - Fully self-contained with bundled browser
- ✅ **Parallel Processing** - Process records with up to 50 parallel browsers
- ✅ **MFA Support** - Works with Multi-Factor Authentication
- ✅ **Progress Tracking** - SQLite database tracks progress, supports resume
- ✅ **Error Handling** - Automatic screenshots on errors, retry capabilities
- ✅ **Modern UI** - Material Design interface with real-time progress updates

## System Requirements

### For Development
- Windows 10/11
- .NET 8 SDK
- Visual Studio 2022 (or VS Code with C# extension)
- ~500MB disk space

### For End Users (Distributed Version)
- Windows 10/11
- ~400MB disk space
- **No .NET install required**
- **No browser install required**

## Quick Start for Development

### 1. Clone and Restore

```bash
cd Dynamics365RecordSaver
dotnet restore
```

### 2. Install Playwright Browsers

**Important:** Run this once before building:

```powershell
.\scripts\install-browsers.ps1
```

This downloads Chromium (~300MB) to `src/Dynamics365RecordSaver/.playwright/`

### 3. Build and Run

```bash
dotnet run --project src/Dynamics365RecordSaver/Dynamics365RecordSaver.csproj
```

Or open `Dynamics365RecordSaver.sln` in Visual Studio and press F5.

## Building for Distribution

### Create Release Package

```powershell
.\scripts\build-release.ps1
```

This creates a fully self-contained package in the `release/` folder (~400MB).

### Distribute

1. Copy the entire `release/` folder to target machine
2. User runs `Dynamics365RecordSaver.exe`
3. That's it! No installation wizard, no dependencies.

## Azure AD App Registration

Before using the application, you must create an Azure AD app registration:

### Steps:

1. Go to [Azure Portal](https://portal.azure.com) → Azure Active Directory → App Registrations
2. Click **New Registration**
   - **Name:** "D365 Record Saver Tool"
   - **Supported account types:** Single tenant
3. Go to **API Permissions**
   - Add permission → APIs my organization uses → **Dynamics CRM**
   - Select **user_impersonation**
   - Click **Grant admin consent**
4. Go to **Certificates & Secrets**
   - New client secret
   - **Copy the secret value** (won't be shown again!)
5. Copy from **Overview**:
   - Application (client) ID
   - Directory (tenant) ID

You'll enter these values in the application's configuration screen.

## How to Use

### 1. Configuration

Launch the application and enter:
- **Environment URL:** Your D365 org URL (e.g., `https://yourorg.crm.dynamics.com`)
- **Tenant ID:** From Azure AD app registration
- **Client ID:** From Azure AD app registration
- **Client Secret:** From Azure AD app registration

Click **Test Connection** to verify API access.

### 2. Browser Authentication

Click **Setup Browser Login**. A browser window will open:
- Log in to Dynamics 365
- Complete MFA if required
- Wait for the app to detect successful login

This creates a persistent browser session used for automation.

### 3. Process Records

(Full UI implementation includes table selection, execution monitoring, and results - see spec for details)

## Project Structure

```
Dynamics365RecordSaver/
├── src/Dynamics365RecordSaver/
│   ├── Models/              # Data models
│   ├── ViewModels/          # MVVM ViewModels
│   ├── Views/               # WPF Views (XAML)
│   ├── Services/            # Business logic services
│   │   ├── AuthenticationService.cs      # MSAL + Browser auth
│   │   ├── DataverseService.cs           # Web API client
│   │   ├── BrowserPoolManager.cs         # Parallel browser pool
│   │   ├── RecordProcessor.cs            # Form open/save logic
│   │   └── ExecutionService.cs           # Orchestration
│   ├── Data/                # Entity Framework Core
│   ├── Helpers/             # PlaywrightHelper, etc.
│   └── Converters/          # WPF value converters
├── scripts/
│   ├── install-browsers.ps1        # Dev setup
│   └── build-release.ps1           # Build distributable
└── release/                 # Output (generated)
```

## Architecture Highlights

### Bundled Browsers
- Playwright browsers bundled with the application
- `PlaywrightHelper` configures environment variables at startup
- No external browser dependencies

### Parallel Processing
- Browser pool with semaphore-based resource management
- Configurable parallelism (1-50 browsers)
- Thread-safe progress tracking

### State Management
- SQLite database tracks run sessions and processed records
- Supports pause/resume
- Detects incomplete runs on startup

### Authentication
- MSAL.NET for API token acquisition
- Playwright persistent context for browser sessions
- Handles token refresh automatically

## Troubleshooting

### "Browser component is missing"
Run `install-browsers.ps1` before building for distribution.

### "Session expired" during processing
Click "Setup Browser Login" again to refresh the browser session.

### Build fails
Ensure .NET 8 SDK is installed:
```bash
dotnet --version
# Should show 8.0.x
```

### Application won't start
Check `logs/app.log` for detailed error messages.

## Performance Notes

- **Recommended:** 5-15 parallel browsers for most scenarios
- **High risk:** >20 browsers may trigger D365 throttling
- **Average speed:** ~25 seconds per record (including delays)
- **Example:** 10,000 records with 10 browsers ≈ 7 hours

## Security

- Client secrets are **never** saved to disk
- Browser profile persists in `browser_data/` folder
- Use secure folder permissions in production environments

## Logging

Logs are written to `logs/app.log` with daily rotation (30 day retention).

## License

[Specify your license here]

## Support

For issues, questions, or feature requests, please contact [your contact info].

---

Built with ❤️ using .NET 8, WPF, Playwright, and Material Design

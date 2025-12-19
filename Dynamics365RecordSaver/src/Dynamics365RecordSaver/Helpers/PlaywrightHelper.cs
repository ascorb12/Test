using System;
using System.IO;

namespace Dynamics365RecordSaver.Helpers;

/// <summary>
/// Configures Playwright to use bundled browsers instead of system-installed ones.
/// This enables true zero-install deployment.
/// </summary>
public static class PlaywrightHelper
{
    /// <summary>
    /// Sets up environment variables so Playwright finds the bundled browser.
    /// MUST be called before any Playwright operations.
    /// </summary>
    public static void ConfigureBundledBrowsers()
    {
        // Get the directory where the exe is running from
        var appDirectory = AppContext.BaseDirectory;

        // Playwright browsers are in .playwright subfolder
        var browsersPath = Path.Combine(appDirectory, ".playwright");

        if (Directory.Exists(browsersPath))
        {
            // Tell Playwright where to find browsers
            Environment.SetEnvironmentVariable("PLAYWRIGHT_BROWSERS_PATH", browsersPath);

            // Skip browser download prompts
            Environment.SetEnvironmentVariable("PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD", "1");
        }
        else
        {
            throw new DirectoryNotFoundException(
                $"Bundled browsers not found at: {browsersPath}\n" +
                "The application may not have been built correctly.\n" +
                "Please contact support.");
        }
    }

    /// <summary>
    /// Verifies that the bundled browser is accessible.
    /// </summary>
    public static bool VerifyBrowserInstallation()
    {
        var appDirectory = AppContext.BaseDirectory;
        var browsersPath = Path.Combine(appDirectory, ".playwright");

        if (!Directory.Exists(browsersPath))
            return false;

        // Check for chromium specifically
        var chromiumDirs = Directory.GetDirectories(browsersPath, "chromium-*");

        return chromiumDirs.Length > 0;
    }
}

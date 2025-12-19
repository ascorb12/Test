using System;
using System.Diagnostics;
using System.IO;
using System.Threading;
using System.Threading.Tasks;
using Microsoft.Playwright;
using Dynamics365RecordSaver.Models;
using Serilog;

namespace Dynamics365RecordSaver.Services;

public class RecordProcessor : IRecordProcessor
{
    private readonly AppConfiguration _config;

    // D365 selectors - these may need tweaking per D365 version
    private static class Selectors
    {
        // Form load indicators
        public const string CommandBar = "[data-id='form-header']";
        public const string FormSelector = "[data-id='form-selector']";
        public const string FormContainer = "[data-id='form-component-container']";
        public const string LoadingSpinner = ".ms-Spinner";
        public const string ProgressIndicator = ".ms-ProgressIndicator";

        // Save buttons (try in order)
        public static readonly string[] SaveButtons = new[]
        {
            "button[data-id='form-save-btn']",
            "button[data-id='edit-form-save-btn']",
            "button[aria-label='Save']",
            "button[aria-label='Save (CTRL+S)']",
            "button[title='Save']"
        };

        // Status indicators
        public const string SaveNotification = "[data-id='notificationWrapper']";
        public const string ErrorDialog = "[data-id='errorDialogdialog']";
        public const string FormNotification = "[data-id='notificationList']";
        public const string FormError = ".ms-MessageBar--error";
        public const string ValidationError = ".validation-error";

        // Login detection
        public const string LoginPage = "input[name='loginfmt']";
        public const string MfaPrompt = "#idDiv_SAOTCC_Description";
    }

    public RecordProcessor(AppConfiguration config)
    {
        _config = config;
    }

    public async Task<SaveResult> ProcessRecordAsync(IPage page, RecordInfo record, CancellationToken ct)
    {
        var stopwatch = Stopwatch.StartNew();
        var result = new SaveResult
        {
            RecordId = record.RecordId,
            RecordName = record.RecordName,
            ProcessedAt = DateTime.Now
        };

        try
        {
            // Navigate to record
            var url = record.GetRecordUrl(_config.EnvironmentUrl);
            Log.Debug("Navigating to {Url}", url);

            var response = await page.GotoAsync(url, new PageGotoOptions
            {
                WaitUntil = WaitUntilState.DOMContentLoaded,
                Timeout = _config.FormLoadTimeout * 1000
            });

            // Check for login redirect (session expired)
            if (page.Url.Contains("login.microsoftonline.com") ||
                await page.Locator(Selectors.LoginPage).IsVisibleAsync())
            {
                throw new InvalidOperationException("Session expired - browser re-authentication required");
            }

            // Wait for form to load
            await WaitForFormLoadAsync(page);

            // Check for pre-existing form errors
            var hasError = await CheckForFormErrorsAsync(page);
            if (hasError.HasError)
            {
                result.Status = SaveStatus.Skipped;
                result.ErrorMessage = $"Pre-existing form error: {hasError.Message}";
                return result;
            }

            // Click save button
            await ClickSaveButtonAsync(page);

            // Wait for save to complete
            await WaitForSaveCompleteAsync(page);

            // Check for save errors
            var saveError = await CheckForSaveErrorsAsync(page);
            if (saveError.HasError)
            {
                result.Status = SaveStatus.Failed;
                result.ErrorMessage = saveError.Message;

                if (_config.ScreenshotOnError)
                {
                    result.ScreenshotPath = await CaptureScreenshotAsync(page, record.RecordId);
                }

                return result;
            }

            // Success!
            result.Status = SaveStatus.Success;
            Log.Information("Successfully saved {RecordName} ({RecordId})",
                record.RecordName, record.RecordId);
        }
        catch (TimeoutException ex)
        {
            result.Status = SaveStatus.Failed;
            result.ErrorMessage = $"Timeout: {ex.Message}";

            if (_config.ScreenshotOnError)
            {
                result.ScreenshotPath = await CaptureScreenshotAsync(page, record.RecordId);
            }

            Log.Warning("Timeout processing {RecordName}: {Message}", record.RecordName, ex.Message);
        }
        catch (Exception ex)
        {
            result.Status = SaveStatus.Failed;
            result.ErrorMessage = ex.Message;

            if (_config.ScreenshotOnError)
            {
                result.ScreenshotPath = await CaptureScreenshotAsync(page, record.RecordId);
            }

            Log.Error(ex, "Error processing {RecordName}", record.RecordName);
        }
        finally
        {
            stopwatch.Stop();
            result.DurationSeconds = stopwatch.Elapsed.TotalSeconds;
        }

        return result;
    }

    private async Task WaitForFormLoadAsync(IPage page)
    {
        var timeout = _config.FormLoadTimeout * 1000;

        // Wait for command bar (indicates form is rendering)
        await page.WaitForSelectorAsync(Selectors.CommandBar,
            new() { State = WaitForSelectorState.Visible, Timeout = timeout });

        // Wait for form container
        await page.WaitForSelectorAsync(Selectors.FormContainer,
            new() { State = WaitForSelectorState.Visible, Timeout = timeout });

        // Wait for all spinners to disappear
        await page.WaitForFunctionAsync(
            $"document.querySelectorAll('{Selectors.LoadingSpinner}').length === 0",
            new() { Timeout = timeout });

        // Wait for progress indicators
        await page.WaitForFunctionAsync(
            $"document.querySelectorAll('{Selectors.ProgressIndicator}').length === 0",
            new() { Timeout = timeout });

        // Extra buffer for JavaScript initialization
        await page.WaitForTimeoutAsync(1500);
    }

    private async Task<(bool HasError, string? Message)> CheckForFormErrorsAsync(IPage page)
    {
        var errorBar = page.Locator(Selectors.FormError);
        if (await errorBar.CountAsync() > 0)
        {
            var errorText = await errorBar.First.TextContentAsync();
            return (true, errorText);
        }

        return (false, null);
    }

    private async Task ClickSaveButtonAsync(IPage page)
    {
        // Try each save button selector
        foreach (var selector in Selectors.SaveButtons)
        {
            var saveButton = page.Locator(selector).First;
            if (await saveButton.IsVisibleAsync())
            {
                await saveButton.ClickAsync();
                Log.Debug("Clicked save button: {Selector}", selector);
                return;
            }
        }

        // Fallback: keyboard shortcut
        Log.Debug("Using Ctrl+S keyboard shortcut");
        await page.Keyboard.PressAsync("Control+s");
    }

    private async Task WaitForSaveCompleteAsync(IPage page)
    {
        var timeout = _config.SaveTimeout * 1000;

        // Wait for spinners to disappear
        await page.WaitForFunctionAsync(
            $"document.querySelectorAll('{Selectors.LoadingSpinner}').length === 0",
            new() { Timeout = timeout });

        // Small buffer for any final operations
        await page.WaitForTimeoutAsync(500);
    }

    private async Task<(bool HasError, string? Message)> CheckForSaveErrorsAsync(IPage page)
    {
        // Check for error dialog
        var errorDialog = page.Locator(Selectors.ErrorDialog);
        if (await errorDialog.IsVisibleAsync())
        {
            var errorText = await errorDialog.TextContentAsync();
            return (true, errorText?.Trim());
        }

        // Check for form notification errors
        var formError = page.Locator(Selectors.FormError);
        if (await formError.CountAsync() > 0)
        {
            var errorText = await formError.First.TextContentAsync();
            return (true, errorText?.Trim());
        }

        // Check for validation errors
        var validationError = page.Locator(Selectors.ValidationError);
        if (await validationError.CountAsync() > 0)
        {
            var errorText = await validationError.First.TextContentAsync();
            return (true, $"Validation: {errorText?.Trim()}");
        }

        return (false, null);
    }

    private async Task<string?> CaptureScreenshotAsync(IPage page, Guid recordId)
    {
        try
        {
            var screenshotsDir = Path.Combine(AppContext.BaseDirectory, "screenshots");
            Directory.CreateDirectory(screenshotsDir);

            var filename = $"{recordId}_{DateTime.Now:yyyyMMddHHmmss}.png";
            var path = Path.Combine(screenshotsDir, filename);

            await page.ScreenshotAsync(new PageScreenshotOptions
            {
                Path = path,
                FullPage = true
            });

            Log.Debug("Screenshot saved: {Path}", path);
            return path;
        }
        catch (Exception ex)
        {
            Log.Warning(ex, "Failed to capture screenshot");
            return null;
        }
    }
}

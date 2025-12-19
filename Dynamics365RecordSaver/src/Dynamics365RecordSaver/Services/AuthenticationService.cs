using System;
using System.IO;
using System.Linq;
using System.Net.Http;
using System.Net.Http.Headers;
using System.Threading.Tasks;
using Microsoft.Identity.Client;
using Microsoft.Playwright;
using Dynamics365RecordSaver.Models;
using Serilog;

namespace Dynamics365RecordSaver.Services;

public class AuthenticationService : IAuthenticationService
{
    private readonly AppConfiguration _config;
    private IConfidentialClientApplication? _msalClient;
    private string? _cachedToken;
    private DateTime _tokenExpiry = DateTime.MinValue;

    public bool IsBrowserAuthenticated { get; private set; }

    public AuthenticationService(AppConfiguration config)
    {
        _config = config;
    }

    public async Task<(bool Success, string Message)> TestConnectionAsync()
    {
        try
        {
            // Build MSAL client
            _msalClient = ConfidentialClientApplicationBuilder
                .Create(_config.ClientId)
                .WithClientSecret(_config.ClientSecret)
                .WithAuthority($"https://login.microsoftonline.com/{_config.TenantId}")
                .Build();

            // Get token
            var scopes = new[] { $"{_config.EnvironmentUrl}/.default" };
            var result = await _msalClient.AcquireTokenForClient(scopes).ExecuteAsync();

            _cachedToken = result.AccessToken;
            _tokenExpiry = result.ExpiresOn.DateTime;

            // Test API call
            using var httpClient = new HttpClient();
            httpClient.DefaultRequestHeaders.Authorization = new AuthenticationHeaderValue("Bearer", result.AccessToken);
            httpClient.DefaultRequestHeaders.Add("OData-MaxVersion", "4.0");
            httpClient.DefaultRequestHeaders.Add("OData-Version", "4.0");
            httpClient.DefaultRequestHeaders.Accept.Add(new MediaTypeWithQualityHeaderValue("application/json"));

            var apiUrl = $"{_config.EnvironmentUrl}/api/data/v9.2/WhoAmI";
            var response = await httpClient.GetAsync(apiUrl);

            if (response.IsSuccessStatusCode)
            {
                var content = await response.Content.ReadAsStringAsync();
                Log.Information("API test successful: {Content}", content);
                return (true, "Successfully connected to Dynamics 365");
            }
            else
            {
                var error = await response.Content.ReadAsStringAsync();
                Log.Warning("API test failed: {Status} - {Error}", response.StatusCode, error);
                return (false, $"API returned {response.StatusCode}");
            }
        }
        catch (MsalException ex)
        {
            Log.Error(ex, "MSAL authentication failed");
            return (false, $"Authentication failed: {ex.Message}");
        }
        catch (HttpRequestException ex)
        {
            Log.Error(ex, "HTTP request failed");
            return (false, $"Connection failed: {ex.Message}");
        }
        catch (Exception ex)
        {
            Log.Error(ex, "Unexpected error during connection test");
            return (false, $"Error: {ex.Message}");
        }
    }

    public async Task<string> GetAccessTokenAsync()
    {
        // Return cached token if still valid
        if (_cachedToken != null && DateTime.Now < _tokenExpiry.AddMinutes(-5))
        {
            return _cachedToken;
        }

        // Acquire new token
        if (_msalClient == null)
        {
            throw new InvalidOperationException("Authentication not initialized. Call TestConnectionAsync first.");
        }

        var scopes = new[] { $"{_config.EnvironmentUrl}/.default" };
        var result = await _msalClient.AcquireTokenForClient(scopes).ExecuteAsync();

        _cachedToken = result.AccessToken;
        _tokenExpiry = result.ExpiresOn.DateTime;

        return _cachedToken;
    }

    public async Task SetupBrowserAuthenticationAsync()
    {
        Log.Information("Starting browser authentication setup");

        var playwright = await Playwright.CreateAsync();
        var browserDataPath = Path.Combine(AppContext.BaseDirectory, "browser_data");
        Directory.CreateDirectory(browserDataPath);

        try
        {
            // Launch visible browser for user to login
            var context = await playwright.Chromium.LaunchPersistentContextAsync(
                browserDataPath,
                new BrowserTypeLaunchPersistentContextOptions
                {
                    Headless = false, // MUST be visible for user login
                    Channel = "msedge", // Prefer Edge for D365
                    Args = new[]
                    {
                        "--disable-blink-features=AutomationControlled"
                    },
                    ViewportSize = new ViewportSize { Width = 1366, Height = 768 }
                });

            var page = await context.NewPageAsync();

            // Navigate to D365
            await page.GotoAsync(_config.EnvironmentUrl, new PageGotoOptions
            {
                WaitUntil = WaitUntilState.NetworkIdle,
                Timeout = 120000 // 2 minutes for login
            });

            // Wait for user to complete login (detect when we reach D365 app)
            Log.Information("Waiting for user to complete login...");

            // Wait until we're no longer on the login page
            await page.WaitForFunctionAsync(
                "!window.location.href.includes('login.microsoftonline.com')",
                new() { Timeout = 300000 }); // 5 minutes for MFA

            // Wait a bit more to ensure session is fully established
            await page.WaitForTimeoutAsync(3000);

            // Verify we can access D365
            if (page.Url.Contains(_config.EnvironmentUrl))
            {
                IsBrowserAuthenticated = true;
                Log.Information("Browser authentication successful");
            }
            else
            {
                throw new InvalidOperationException("Login did not complete successfully");
            }

            await context.CloseAsync();
            playwright.Dispose();
        }
        catch (Exception ex)
        {
            Log.Error(ex, "Browser authentication failed");
            playwright.Dispose();
            throw;
        }
    }
}

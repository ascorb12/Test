using System;
using System.Collections.Concurrent;
using System.IO;
using System.Threading;
using System.Threading.Tasks;
using Microsoft.Playwright;
using Serilog;

namespace Dynamics365RecordSaver.Services;

public class BrowserPoolManager : IBrowserPoolManager, IDisposable
{
    private IPlaywright? _playwright;
    private IBrowserContext? _context;
    private readonly ConcurrentQueue<IPage> _availablePages = new();
    private readonly ConcurrentDictionary<IPage, bool> _allPages = new();
    private readonly SemaphoreSlim _semaphore = new(0);
    private bool _isInitialized;
    private bool _isDisposed;

    public int TotalBrowserCount => _allPages.Count;
    public int ActiveBrowserCount => _allPages.Count - _availablePages.Count;
    public int AvailableBrowserCount => _availablePages.Count;

    public async Task InitializeAsync(int browserCount, bool headless)
    {
        if (_isInitialized)
        {
            Log.Warning("Browser pool already initialized");
            return;
        }

        Log.Information("Initializing browser pool with {Count} browsers (headless: {Headless})",
            browserCount, headless);

        try
        {
            _playwright = await Playwright.CreateAsync();

            // Browser data path for persistent login
            var browserDataPath = Path.Combine(AppContext.BaseDirectory, "browser_data");
            Directory.CreateDirectory(browserDataPath);

            // Launch persistent context - this preserves login cookies
            _context = await _playwright.Chromium.LaunchPersistentContextAsync(
                browserDataPath,
                new BrowserTypeLaunchPersistentContextOptions
                {
                    Headless = headless,
                    Channel = "msedge", // Use Edge for better D365 compatibility - falls back to Chromium if not available
                    Args = new[]
                    {
                        "--disable-blink-features=AutomationControlled",
                        "--disable-dev-shm-usage",
                        "--no-sandbox"
                    },
                    ViewportSize = new ViewportSize { Width = 1920, Height = 1080 },
                    Timeout = 60000
                });

            // Create pages for the pool
            for (int i = 0; i < browserCount; i++)
            {
                try
                {
                    var page = await _context.NewPageAsync();

                    // Set default timeouts
                    page.SetDefaultTimeout(60000);
                    page.SetDefaultNavigationTimeout(60000);

                    _allPages.TryAdd(page, true);
                    _availablePages.Enqueue(page);
                    _semaphore.Release();

                    Log.Debug("Created browser page {Index}", i + 1);
                }
                catch (Exception ex)
                {
                    Log.Error(ex, "Failed to create browser page {Index}", i + 1);
                }
            }

            _isInitialized = true;
            Log.Information("Browser pool initialized with {Count} pages", _allPages.Count);
        }
        catch (Exception ex)
        {
            Log.Error(ex, "Failed to initialize browser pool");
            throw new InvalidOperationException(
                "Failed to initialize browser. This may be due to missing browser components.", ex);
        }
    }

    public async Task<IPage> AcquirePageAsync(CancellationToken ct = default)
    {
        if (!_isInitialized)
            throw new InvalidOperationException("Browser pool not initialized");

        await _semaphore.WaitAsync(ct);

        if (_availablePages.TryDequeue(out var page))
        {
            Log.Debug("Acquired page. Available: {Count}", _availablePages.Count);
            return page;
        }

        throw new InvalidOperationException("No pages available in pool");
    }

    public void ReleasePage(IPage page)
    {
        if (_allPages.ContainsKey(page))
        {
            _availablePages.Enqueue(page);
            _semaphore.Release();
            Log.Debug("Released page. Available: {Count}", _availablePages.Count);
        }
    }

    public async Task ShutdownAsync()
    {
        Log.Information("Shutting down browser pool...");

        _isInitialized = false;

        // Close all pages
        foreach (var page in _allPages.Keys)
        {
            try
            {
                await page.CloseAsync();
            }
            catch (Exception ex)
            {
                Log.Warning(ex, "Error closing page during shutdown");
            }
        }
        _allPages.Clear();

        // Close context
        if (_context != null)
        {
            try
            {
                await _context.CloseAsync();
            }
            catch (Exception ex)
            {
                Log.Warning(ex, "Error closing browser context");
            }
            _context = null;
        }

        // Dispose playwright
        _playwright?.Dispose();
        _playwright = null;

        Log.Information("Browser pool shut down complete");
    }

    public void Dispose()
    {
        if (_isDisposed) return;

        _isDisposed = true;

        try
        {
            ShutdownAsync().GetAwaiter().GetResult();
        }
        catch (Exception ex)
        {
            Log.Warning(ex, "Error during browser pool disposal");
        }

        _semaphore.Dispose();
    }
}

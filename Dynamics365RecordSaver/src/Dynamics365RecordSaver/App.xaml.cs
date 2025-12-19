using System;
using System.IO;
using System.Linq;
using System.Windows;
using Microsoft.EntityFrameworkCore;
using Microsoft.Extensions.DependencyInjection;
using Serilog;
using Dynamics365RecordSaver.Helpers;
using Dynamics365RecordSaver.Services;
using Dynamics365RecordSaver.ViewModels;
using Dynamics365RecordSaver.Data;
using Dynamics365RecordSaver.Models;

namespace Dynamics365RecordSaver;

public partial class App : Application
{
    public static IServiceProvider Services { get; private set; } = null!;

    protected override void OnStartup(StartupEventArgs e)
    {
        base.OnStartup(e);

        // CRITICAL: Configure bundled Playwright browsers FIRST
        try
        {
            PlaywrightHelper.ConfigureBundledBrowsers();
        }
        catch (Exception ex)
        {
            MessageBox.Show(
                $"Failed to initialize browser component:\n\n{ex.Message}",
                "Startup Error",
                MessageBoxButton.OK,
                MessageBoxImage.Error);
            Shutdown(1);
            return;
        }

        // Verify browser is available
        if (!PlaywrightHelper.VerifyBrowserInstallation())
        {
            MessageBox.Show(
                "Browser component is missing or corrupted.\n\n" +
                "Please re-download the application or contact support.",
                "Startup Error",
                MessageBoxButton.OK,
                MessageBoxImage.Error);
            Shutdown(1);
            return;
        }

        // Setup logging
        var logPath = Path.Combine(AppContext.BaseDirectory, "logs", "app.log");
        Log.Logger = new LoggerConfiguration()
            .MinimumLevel.Debug()
            .WriteTo.File(logPath,
                rollingInterval: Serilog.RollingInterval.Day,
                retainedFileCountLimit: 30)
            .CreateLogger();

        Log.Information("Application starting...");
        Log.Information("App directory: {AppDir}", AppContext.BaseDirectory);

        // Configure services
        var services = new ServiceCollection();
        ConfigureServices(services);
        Services = services.BuildServiceProvider();

        // Create required directories
        CreateAppDirectories();

        // Initialize database
        InitializeDatabase();

        // Check for incomplete runs from previous session
        CheckForIncompleteRuns();

        // Show main window
        var mainWindow = new MainWindow();
        mainWindow.DataContext = Services.GetRequiredService<MainViewModel>();
        mainWindow.Show();

        Log.Information("Application started successfully");
    }

    private void ConfigureServices(ServiceCollection services)
    {
        // Configuration
        services.AddSingleton<AppConfiguration>();
        services.AddSingleton<IConfigurationService, ConfigurationService>();

        // Database
        services.AddDbContext<AppDbContext>(ServiceLifetime.Transient);

        // Services
        services.AddSingleton<IAuthenticationService, AuthenticationService>();
        services.AddSingleton<IDataverseService, DataverseService>();
        services.AddSingleton<IBrowserPoolManager, BrowserPoolManager>();
        services.AddSingleton<IRecordProcessor, RecordProcessor>();
        services.AddSingleton<ExecutionService>();

        // ViewModels
        services.AddTransient<MainViewModel>();
        services.AddTransient<ConfigurationViewModel>();

        // Logging
        services.AddLogging(builder => builder.AddSerilog());
    }

    private void CreateAppDirectories()
    {
        var basePath = AppContext.BaseDirectory;

        Directory.CreateDirectory(Path.Combine(basePath, "logs"));
        Directory.CreateDirectory(Path.Combine(basePath, "screenshots"));
        Directory.CreateDirectory(Path.Combine(basePath, "browser_data"));
        Directory.CreateDirectory(Path.Combine(basePath, "config"));
        Directory.CreateDirectory(Path.Combine(basePath, "data"));
    }

    private void InitializeDatabase()
    {
        try
        {
            using var scope = Services.CreateScope();
            var db = scope.ServiceProvider.GetRequiredService<AppDbContext>();
            db.Database.EnsureCreated();
            Log.Information("Database initialized");
        }
        catch (Exception ex)
        {
            Log.Error(ex, "Failed to initialize database");
            MessageBox.Show(
                $"Failed to initialize database:\n\n{ex.Message}",
                "Database Error",
                MessageBoxButton.OK,
                MessageBoxImage.Error);
        }
    }

    private void CheckForIncompleteRuns()
    {
        try
        {
            using var scope = Services.CreateScope();
            var db = scope.ServiceProvider.GetRequiredService<AppDbContext>();

            var incompleteRun = db.RunSessions
                .Where(r => r.Status == "Running" || r.Status == "Paused")
                .OrderByDescending(r => r.StartedAt)
                .FirstOrDefault();

            if (incompleteRun != null)
            {
                var remaining = db.ProcessedRecords
                    .Count(r => r.RunSessionId == incompleteRun.Id &&
                               (r.Status == "Pending" || r.Status == "Processing"));

                if (remaining > 0)
                {
                    var result = MessageBox.Show(
                        $"Found incomplete run from {incompleteRun.StartedAt:g}\n\n" +
                        $"Entity: {incompleteRun.EntityName}\n" +
                        $"Remaining records: {remaining:N0}\n\n" +
                        "Would you like to resume this run?",
                        "Resume Previous Run?",
                        MessageBoxButton.YesNo,
                        MessageBoxImage.Question);

                    if (result == MessageBoxResult.Yes)
                    {
                        // Store flag to resume - MainViewModel will handle
                        Current.Properties["ResumeRunId"] = incompleteRun.Id;
                    }
                    else
                    {
                        // Mark as stopped
                        incompleteRun.Status = "Stopped";
                        incompleteRun.CompletedAt = DateTime.Now;
                        db.SaveChanges();
                    }
                }
            }
        }
        catch (Exception ex)
        {
            Log.Warning(ex, "Error checking for incomplete runs");
        }
    }

    protected override void OnExit(ExitEventArgs e)
    {
        Log.Information("Application shutting down");
        Log.CloseAndFlush();
        base.OnExit(e);
    }
}

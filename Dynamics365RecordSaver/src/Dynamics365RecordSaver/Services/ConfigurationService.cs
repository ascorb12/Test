using System;
using System.IO;
using Newtonsoft.Json;
using Dynamics365RecordSaver.Models;
using Serilog;

namespace Dynamics365RecordSaver.Services;

public class ConfigurationService : IConfigurationService
{
    private readonly string _configPath;

    public ConfigurationService()
    {
        var configDir = Path.Combine(AppContext.BaseDirectory, "config");
        Directory.CreateDirectory(configDir);
        _configPath = Path.Combine(configDir, "settings.json");
    }

    public AppConfiguration? Load()
    {
        try
        {
            if (!File.Exists(_configPath))
            {
                Log.Information("No configuration file found at {Path}", _configPath);
                return null;
            }

            var json = File.ReadAllText(_configPath);
            var config = JsonConvert.DeserializeObject<AppConfiguration>(json);

            Log.Information("Loaded configuration from {Path}", _configPath);
            return config;
        }
        catch (Exception ex)
        {
            Log.Error(ex, "Failed to load configuration");
            return null;
        }
    }

    public void Save(AppConfiguration config)
    {
        try
        {
            // Don't save the client secret to disk for security
            var configToSave = new AppConfiguration
            {
                EnvironmentUrl = config.EnvironmentUrl,
                TenantId = config.TenantId,
                ClientId = config.ClientId,
                ClientSecret = "", // Never save secret
                ParallelBrowsers = config.ParallelBrowsers,
                DelayBetweenSaves = config.DelayBetweenSaves,
                FormLoadTimeout = config.FormLoadTimeout,
                SaveTimeout = config.SaveTimeout,
                RetryFailedRecords = config.RetryFailedRecords,
                ScreenshotOnError = config.ScreenshotOnError,
                HeadlessMode = config.HeadlessMode
            };

            var json = JsonConvert.SerializeObject(configToSave, Formatting.Indented);
            File.WriteAllText(_configPath, json);

            Log.Information("Saved configuration to {Path}", _configPath);
        }
        catch (Exception ex)
        {
            Log.Error(ex, "Failed to save configuration");
            throw;
        }
    }
}

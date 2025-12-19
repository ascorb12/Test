using System;
using System.Threading.Tasks;
using System.Windows.Media;
using CommunityToolkit.Mvvm.ComponentModel;
using CommunityToolkit.Mvvm.Input;
using Dynamics365RecordSaver.Models;
using Dynamics365RecordSaver.Services;
using MaterialDesignThemes.Wpf;
using Serilog;

namespace Dynamics365RecordSaver.ViewModels;

public partial class ConfigurationViewModel : ObservableObject
{
    private readonly IAuthenticationService _authService;
    private readonly IConfigurationService _configService;
    private readonly AppConfiguration _config;

    [ObservableProperty] private string _environmentUrl = "";
    [ObservableProperty] private string _tenantId = "";
    [ObservableProperty] private string _clientId = "";
    [ObservableProperty] private string _clientSecret = "";
    [ObservableProperty] private bool _saveConfiguration = true;

    [ObservableProperty] private bool _isApiConnected;
    [ObservableProperty] private bool _isBrowserAuthenticated;
    [ObservableProperty] private bool _isTestingConnection;
    [ObservableProperty] private bool _isSettingUpBrowser;

    [ObservableProperty] private string _connectionStatusMessage = "Not connected";
    [ObservableProperty] private string _browserAuthStatusMessage = "Not authenticated";
    [ObservableProperty] private PackIconKind _connectionStatusIcon = PackIconKind.CloudOffOutline;
    [ObservableProperty] private PackIconKind _browserAuthStatusIcon = PackIconKind.AccountOffOutline;
    [ObservableProperty] private Brush _connectionStatusBackground = Brushes.LightGray;
    [ObservableProperty] private Brush _browserAuthStatusBackground = Brushes.LightGray;

    public bool CanProceed => IsApiConnected && IsBrowserAuthenticated;

    public ConfigurationViewModel(
        IAuthenticationService authService,
        IConfigurationService configService,
        AppConfiguration config)
    {
        _authService = authService;
        _configService = configService;
        _config = config;

        // Load saved config if exists
        LoadSavedConfiguration();
    }

    private void LoadSavedConfiguration()
    {
        var saved = _configService.Load();
        if (saved != null)
        {
            EnvironmentUrl = saved.EnvironmentUrl;
            TenantId = saved.TenantId;
            ClientId = saved.ClientId;
            // Don't load secret for security - user must re-enter
        }
    }

    [RelayCommand]
    private async Task TestConnectionAsync()
    {
        if (string.IsNullOrWhiteSpace(EnvironmentUrl) ||
            string.IsNullOrWhiteSpace(TenantId) ||
            string.IsNullOrWhiteSpace(ClientId) ||
            string.IsNullOrWhiteSpace(ClientSecret))
        {
            ConnectionStatusMessage = "Please fill in all fields";
            ConnectionStatusIcon = PackIconKind.AlertCircleOutline;
            ConnectionStatusBackground = new SolidColorBrush(Color.FromRgb(255, 243, 205));
            return;
        }

        IsTestingConnection = true;
        ConnectionStatusMessage = "Testing connection...";
        ConnectionStatusIcon = PackIconKind.CloudSyncOutline;
        ConnectionStatusBackground = new SolidColorBrush(Color.FromRgb(204, 229, 255));

        try
        {
            // Update config
            _config.EnvironmentUrl = EnvironmentUrl.TrimEnd('/');
            _config.TenantId = TenantId;
            _config.ClientId = ClientId;
            _config.ClientSecret = ClientSecret;

            var (success, message) = await _authService.TestConnectionAsync();

            if (success)
            {
                IsApiConnected = true;
                ConnectionStatusMessage = $"Connected! {message}";
                ConnectionStatusIcon = PackIconKind.CloudCheckOutline;
                ConnectionStatusBackground = new SolidColorBrush(Color.FromRgb(212, 237, 218));

                if (SaveConfiguration)
                {
                    _configService.Save(_config);
                }

                Log.Information("Successfully connected to {Url}", EnvironmentUrl);
            }
            else
            {
                IsApiConnected = false;
                ConnectionStatusMessage = $"Connection failed: {message}";
                ConnectionStatusIcon = PackIconKind.CloudAlertOutline;
                ConnectionStatusBackground = new SolidColorBrush(Color.FromRgb(248, 215, 218));

                Log.Warning("Connection test failed: {Message}", message);
            }
        }
        catch (Exception ex)
        {
            IsApiConnected = false;
            ConnectionStatusMessage = $"Error: {ex.Message}";
            ConnectionStatusIcon = PackIconKind.AlertCircleOutline;
            ConnectionStatusBackground = new SolidColorBrush(Color.FromRgb(248, 215, 218));

            Log.Error(ex, "Connection test error");
        }
        finally
        {
            IsTestingConnection = false;
            OnPropertyChanged(nameof(CanProceed));
        }
    }

    [RelayCommand]
    private async Task SetupBrowserLoginAsync()
    {
        IsSettingUpBrowser = true;
        BrowserAuthStatusMessage = "Opening browser for login...";
        BrowserAuthStatusIcon = PackIconKind.AccountClockOutline;
        BrowserAuthStatusBackground = new SolidColorBrush(Color.FromRgb(204, 229, 255));

        try
        {
            await _authService.SetupBrowserAuthenticationAsync();

            IsBrowserAuthenticated = true;
            BrowserAuthStatusMessage = "Browser authenticated successfully!";
            BrowserAuthStatusIcon = PackIconKind.AccountCheckOutline;
            BrowserAuthStatusBackground = new SolidColorBrush(Color.FromRgb(212, 237, 218));

            Log.Information("Browser authentication completed");
        }
        catch (Exception ex)
        {
            IsBrowserAuthenticated = false;
            BrowserAuthStatusMessage = $"Authentication failed: {ex.Message}";
            BrowserAuthStatusIcon = PackIconKind.AccountAlertOutline;
            BrowserAuthStatusBackground = new SolidColorBrush(Color.FromRgb(248, 215, 218));

            Log.Error(ex, "Browser authentication failed");
        }
        finally
        {
            IsSettingUpBrowser = false;
            OnPropertyChanged(nameof(CanProceed));
        }
    }

    [RelayCommand]
    private void LoadConfig()
    {
        LoadSavedConfiguration();
    }
}

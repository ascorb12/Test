namespace Dynamics365RecordSaver.Models;

public class AppConfiguration
{
    public string EnvironmentUrl { get; set; } = "";
    public string TenantId { get; set; } = "";
    public string ClientId { get; set; } = "";
    public string ClientSecret { get; set; } = "";
    public int ParallelBrowsers { get; set; } = 10;
    public int DelayBetweenSaves { get; set; } = 2;
    public int FormLoadTimeout { get; set; } = 60;
    public int SaveTimeout { get; set; } = 30;
    public bool RetryFailedRecords { get; set; } = true;
    public bool ScreenshotOnError { get; set; } = true;
    public bool HeadlessMode { get; set; } = false;
}

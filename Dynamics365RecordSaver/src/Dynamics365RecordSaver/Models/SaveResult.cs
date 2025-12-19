using System;

namespace Dynamics365RecordSaver.Models;

public class SaveResult
{
    public Guid RecordId { get; set; }
    public string RecordName { get; set; } = "";
    public SaveStatus Status { get; set; }
    public string? ErrorMessage { get; set; }
    public string? ScreenshotPath { get; set; }
    public double DurationSeconds { get; set; }
    public DateTime ProcessedAt { get; set; }
}

public enum SaveStatus
{
    Pending,
    Processing,
    Success,
    Failed,
    Skipped
}

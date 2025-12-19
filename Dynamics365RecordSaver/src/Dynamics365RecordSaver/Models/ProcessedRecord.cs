using System;

namespace Dynamics365RecordSaver.Models;

public class ProcessedRecord
{
    public int Id { get; set; }
    public int RunSessionId { get; set; }
    public string RecordGuid { get; set; } = "";
    public string RecordName { get; set; } = "";
    public string EntityName { get; set; } = "";
    public string Status { get; set; } = "Pending";
    public int Attempts { get; set; }
    public string? ErrorMessage { get; set; }
    public string? ScreenshotPath { get; set; }
    public DateTime? ProcessedAt { get; set; }
    public double? DurationSeconds { get; set; }

    public RunSession RunSession { get; set; } = null!;
}

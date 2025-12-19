using System;
using System.Collections.Generic;

namespace Dynamics365RecordSaver.Models;

public class RunSession
{
    public int Id { get; set; }
    public DateTime StartedAt { get; set; }
    public DateTime? CompletedAt { get; set; }
    public string EntityName { get; set; } = "";
    public string EntityDisplayName { get; set; } = "";
    public int TotalRecords { get; set; }
    public int ParallelBrowsers { get; set; }
    public string Status { get; set; } = ""; // Running, Paused, Completed, Stopped

    public ICollection<ProcessedRecord> ProcessedRecords { get; set; } = new List<ProcessedRecord>();
}

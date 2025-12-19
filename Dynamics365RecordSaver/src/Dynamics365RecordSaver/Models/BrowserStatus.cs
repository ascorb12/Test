namespace Dynamics365RecordSaver.Models;

public class BrowserStatus
{
    public int BrowserId { get; set; }
    public string CurrentRecordName { get; set; } = "";
    public string Status { get; set; } = "Idle";
    public double Duration { get; set; }
}

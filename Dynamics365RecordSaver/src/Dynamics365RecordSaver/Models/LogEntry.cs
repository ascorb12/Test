using System.Windows.Media;

namespace Dynamics365RecordSaver.Models;

public class LogEntry
{
    public string Text { get; set; } = "";
    public Brush Color { get; set; } = Brushes.Black;
}

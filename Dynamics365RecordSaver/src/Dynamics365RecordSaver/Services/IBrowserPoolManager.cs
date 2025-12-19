using System.Threading;
using System.Threading.Tasks;
using Microsoft.Playwright;

namespace Dynamics365RecordSaver.Services;

public interface IBrowserPoolManager
{
    Task InitializeAsync(int browserCount, bool headless);
    Task<IPage> AcquirePageAsync(CancellationToken ct = default);
    void ReleasePage(IPage page);
    Task ShutdownAsync();
    int ActiveBrowserCount { get; }
    int AvailableBrowserCount { get; }
    int TotalBrowserCount { get; }
}

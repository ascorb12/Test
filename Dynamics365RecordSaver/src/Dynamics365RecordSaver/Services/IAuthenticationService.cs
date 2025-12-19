using System.Threading.Tasks;

namespace Dynamics365RecordSaver.Services;

public interface IAuthenticationService
{
    Task<(bool Success, string Message)> TestConnectionAsync();
    Task<string> GetAccessTokenAsync();
    Task SetupBrowserAuthenticationAsync();
    bool IsBrowserAuthenticated { get; }
}

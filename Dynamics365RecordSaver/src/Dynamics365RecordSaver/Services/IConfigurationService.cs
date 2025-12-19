using Dynamics365RecordSaver.Models;

namespace Dynamics365RecordSaver.Services;

public interface IConfigurationService
{
    AppConfiguration? Load();
    void Save(AppConfiguration config);
}

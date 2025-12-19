using System.Threading;
using System.Threading.Tasks;
using Microsoft.Playwright;
using Dynamics365RecordSaver.Models;

namespace Dynamics365RecordSaver.Services;

public interface IRecordProcessor
{
    Task<SaveResult> ProcessRecordAsync(IPage page, RecordInfo record, CancellationToken ct);
}

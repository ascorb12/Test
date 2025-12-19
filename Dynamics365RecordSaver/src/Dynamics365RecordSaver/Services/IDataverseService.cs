using System;
using System.Collections.Generic;
using System.Threading.Tasks;
using Dynamics365RecordSaver.Models;

namespace Dynamics365RecordSaver.Services;

public interface IDataverseService
{
    Task<List<EntityMetadata>> GetAllEntitiesAsync();
    Task<int> GetRecordCountAsync(string entityLogicalName);
    Task<List<RecordInfo>> GetRecordsAsync(
        string entityLogicalName,
        string primaryIdAttribute,
        string primaryNameAttribute,
        DateTime? fromDate = null,
        DateTime? toDate = null,
        string? dateField = null,
        int? limit = null);
}

using System;

namespace Dynamics365RecordSaver.Models;

public class RecordInfo
{
    public Guid RecordId { get; set; }
    public string RecordName { get; set; } = "";
    public string EntityName { get; set; } = "";

    public string GetRecordUrl(string orgUrl)
    {
        return $"{orgUrl}/main.aspx?etn={EntityName}&id={RecordId}&pagetype=entityrecord";
    }
}

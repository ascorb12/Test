namespace Dynamics365RecordSaver.Models;

public class EntityMetadata
{
    public string LogicalName { get; set; } = "";
    public string DisplayName { get; set; } = "";
    public string PrimaryIdAttribute { get; set; } = "";
    public string PrimaryNameAttribute { get; set; } = "";
    public bool IsCustomEntity { get; set; }
    public int ObjectTypeCode { get; set; }
}

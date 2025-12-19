using System;
using System.Collections.Generic;
using System.Linq;
using System.Net.Http;
using System.Net.Http.Headers;
using System.Threading.Tasks;
using Newtonsoft.Json.Linq;
using Dynamics365RecordSaver.Models;
using Serilog;

namespace Dynamics365RecordSaver.Services;

public class DataverseService : IDataverseService
{
    private readonly AppConfiguration _config;
    private readonly IAuthenticationService _authService;
    private readonly HttpClient _httpClient;

    public DataverseService(AppConfiguration config, IAuthenticationService authService)
    {
        _config = config;
        _authService = authService;
        _httpClient = new HttpClient();
        _httpClient.BaseAddress = new Uri($"{config.EnvironmentUrl}/api/data/v9.2/");
        _httpClient.DefaultRequestHeaders.Add("OData-MaxVersion", "4.0");
        _httpClient.DefaultRequestHeaders.Add("OData-Version", "4.0");
        _httpClient.DefaultRequestHeaders.Accept.Add(new MediaTypeWithQualityHeaderValue("application/json"));
        _httpClient.Timeout = TimeSpan.FromMinutes(5);
    }

    private async Task<HttpClient> GetAuthenticatedClientAsync()
    {
        var token = await _authService.GetAccessTokenAsync();
        _httpClient.DefaultRequestHeaders.Authorization = new AuthenticationHeaderValue("Bearer", token);
        return _httpClient;
    }

    public async Task<List<EntityMetadata>> GetAllEntitiesAsync()
    {
        Log.Information("Retrieving all entities from Dataverse");

        var client = await GetAuthenticatedClientAsync();

        var query = "EntityDefinitions?$select=LogicalName,DisplayName,PrimaryIdAttribute,PrimaryNameAttribute,IsCustomEntity,ObjectTypeCode" +
                    "&$filter=IsValidForAdvancedFind eq true";

        var response = await client.GetAsync(query);
        response.EnsureSuccessStatusCode();

        var content = await response.Content.ReadAsStringAsync();
        var json = JObject.Parse(content);

        var entities = new List<EntityMetadata>();

        foreach (var entity in json["value"] ?? new JArray())
        {
            var displayName = entity["DisplayName"]?["UserLocalizedLabel"]?["Label"]?.ToString();
            if (string.IsNullOrEmpty(displayName))
                continue;

            entities.Add(new EntityMetadata
            {
                LogicalName = entity["LogicalName"]?.ToString() ?? "",
                DisplayName = displayName,
                PrimaryIdAttribute = entity["PrimaryIdAttribute"]?.ToString() ?? "",
                PrimaryNameAttribute = entity["PrimaryNameAttribute"]?.ToString() ?? "",
                IsCustomEntity = entity["IsCustomEntity"]?.Value<bool>() ?? false,
                ObjectTypeCode = entity["ObjectTypeCode"]?.Value<int>() ?? 0
            });
        }

        Log.Information("Retrieved {Count} entities", entities.Count);
        return entities.OrderBy(e => e.DisplayName).ToList();
    }

    public async Task<int> GetRecordCountAsync(string entityLogicalName)
    {
        Log.Information("Counting records for {Entity}", entityLogicalName);

        var client = await GetAuthenticatedClientAsync();

        var query = $"{entityLogicalName}?$count=true&$top=1";

        var response = await client.GetAsync(query);
        response.EnsureSuccessStatusCode();

        var content = await response.Content.ReadAsStringAsync();
        var json = JObject.Parse(content);

        var count = json["@odata.count"]?.Value<int>() ?? 0;

        Log.Information("Found {Count} records for {Entity}", count, entityLogicalName);
        return count;
    }

    public async Task<List<RecordInfo>> GetRecordsAsync(
        string entityLogicalName,
        string primaryIdAttribute,
        string primaryNameAttribute,
        DateTime? fromDate = null,
        DateTime? toDate = null,
        string? dateField = null,
        int? limit = null)
    {
        Log.Information("Retrieving records for {Entity}", entityLogicalName);

        var client = await GetAuthenticatedClientAsync();

        var records = new List<RecordInfo>();

        // Build query
        var select = $"$select={primaryIdAttribute},{primaryNameAttribute}";
        var filter = BuildFilterQuery(dateField, fromDate, toDate);
        var top = limit.HasValue ? $"&$top={limit.Value}" : "";

        var query = $"{entityLogicalName}?{select}{filter}{top}";

        // Handle pagination
        while (true)
        {
            var response = await client.GetAsync(query);
            response.EnsureSuccessStatusCode();

            var content = await response.Content.ReadAsStringAsync();
            var json = JObject.Parse(content);

            foreach (var record in json["value"] ?? new JArray())
            {
                var id = record[primaryIdAttribute]?.ToString();
                var name = record[primaryNameAttribute]?.ToString();

                if (!string.IsNullOrEmpty(id) && Guid.TryParse(id, out var guid))
                {
                    records.Add(new RecordInfo
                    {
                        RecordId = guid,
                        RecordName = name ?? guid.ToString(),
                        EntityName = entityLogicalName
                    });
                }

                // Check limit
                if (limit.HasValue && records.Count >= limit.Value)
                    break;
            }

            // Check for next page
            var nextLink = json["@odata.nextLink"]?.ToString();
            if (string.IsNullOrEmpty(nextLink) || (limit.HasValue && records.Count >= limit.Value))
                break;

            query = nextLink;
        }

        Log.Information("Retrieved {Count} records for {Entity}", records.Count, entityLogicalName);
        return records;
    }

    private string BuildFilterQuery(string? dateField, DateTime? fromDate, DateTime? toDate)
    {
        if (string.IsNullOrEmpty(dateField) || (!fromDate.HasValue && !toDate.HasValue))
            return "";

        var filters = new List<string>();

        if (fromDate.HasValue)
        {
            filters.Add($"{dateField} ge {fromDate.Value:yyyy-MM-ddTHH:mm:ssZ}");
        }

        if (toDate.HasValue)
        {
            filters.Add($"{dateField} le {toDate.Value:yyyy-MM-ddTHH:mm:ssZ}");
        }

        return $"&$filter={string.Join(" and ", filters)}";
    }
}

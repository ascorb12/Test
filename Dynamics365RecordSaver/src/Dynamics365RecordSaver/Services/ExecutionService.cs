using System;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.Linq;
using System.Threading;
using System.Threading.Tasks;
using Microsoft.EntityFrameworkCore;
using Microsoft.Extensions.DependencyInjection;
using Dynamics365RecordSaver.Data;
using Dynamics365RecordSaver.Models;
using Serilog;

namespace Dynamics365RecordSaver.Services;

public class ExecutionService
{
    private readonly IBrowserPoolManager _browserPool;
    private readonly IRecordProcessor _recordProcessor;
    private readonly IServiceProvider _serviceProvider;
    private readonly AppConfiguration _config;

    private CancellationTokenSource? _cts;
    private bool _isPaused;
    private int _completedCount;
    private int _successCount;
    private int _failedCount;
    private DateTime _startTime;
    private RunSession? _currentSession;

    public event EventHandler<SaveResult>? RecordProcessed;
    public event EventHandler<string>? StatusChanged;
    public event EventHandler<BrowserStatus>? BrowserStatusChanged;
    public event EventHandler? ExecutionCompleted;

    public bool IsRunning { get; private set; }
    public bool IsPaused => _isPaused;
    public int CompletedCount => _completedCount;
    public int SuccessCount => _successCount;
    public int FailedCount => _failedCount;
    public DateTime StartTime => _startTime;

    public ExecutionService(
        IBrowserPoolManager browserPool,
        IRecordProcessor recordProcessor,
        IServiceProvider serviceProvider,
        AppConfiguration config)
    {
        _browserPool = browserPool;
        _recordProcessor = recordProcessor;
        _serviceProvider = serviceProvider;
        _config = config;
    }

    public async Task StartAsync(List<RecordInfo> records, string entityDisplayName)
    {
        if (IsRunning)
        {
            Log.Warning("Execution already in progress");
            return;
        }

        _cts = new CancellationTokenSource();
        _isPaused = false;
        _completedCount = 0;
        _successCount = 0;
        _failedCount = 0;
        _startTime = DateTime.Now;
        IsRunning = true;

        Log.Information("Starting execution for {Count} records", records.Count);
        StatusChanged?.Invoke(this, "Initializing browsers...");

        try
        {
            // Initialize browser pool
            await _browserPool.InitializeAsync(_config.ParallelBrowsers, _config.HeadlessMode);

            // Create database session
            using var scope = _serviceProvider.CreateScope();
            var db = scope.ServiceProvider.GetRequiredService<AppDbContext>();

            _currentSession = new RunSession
            {
                StartedAt = DateTime.Now,
                EntityName = records.First().EntityName,
                EntityDisplayName = entityDisplayName,
                TotalRecords = records.Count,
                ParallelBrowsers = _config.ParallelBrowsers,
                Status = "Running"
            };

            db.RunSessions.Add(_currentSession);

            // Add all records as pending
            foreach (var record in records)
            {
                db.ProcessedRecords.Add(new ProcessedRecord
                {
                    RunSession = _currentSession,
                    RecordGuid = record.RecordId.ToString(),
                    RecordName = record.RecordName,
                    EntityName = record.EntityName,
                    Status = "Pending"
                });
            }

            await db.SaveChangesAsync();
            Log.Information("Created run session {SessionId}", _currentSession.Id);

            StatusChanged?.Invoke(this, "Processing records...");

            // Process records in parallel
            var recordQueue = new ConcurrentQueue<RecordInfo>(records);
            var tasks = new List<Task>();

            for (int i = 0; i < _config.ParallelBrowsers; i++)
            {
                int browserId = i + 1;
                tasks.Add(ProcessRecordsWorkerAsync(recordQueue, _currentSession.Id, browserId));
            }

            await Task.WhenAll(tasks);

            // Complete session
            _currentSession.CompletedAt = DateTime.Now;
            _currentSession.Status = _cts.IsCancellationRequested ? "Stopped" : "Completed";
            db.RunSessions.Update(_currentSession);
            await db.SaveChangesAsync();

            Log.Information("Execution completed. Success: {Success}, Failed: {Failed}",
                _successCount, _failedCount);
        }
        catch (Exception ex)
        {
            Log.Error(ex, "Execution failed");
            StatusChanged?.Invoke(this, $"Error: {ex.Message}");
        }
        finally
        {
            await _browserPool.ShutdownAsync();
            IsRunning = false;
            ExecutionCompleted?.Invoke(this, EventArgs.Empty);
        }
    }

    private async Task ProcessRecordsWorkerAsync(
        ConcurrentQueue<RecordInfo> queue,
        int sessionId,
        int browserId)
    {
        Log.Debug("Browser {BrowserId} worker started", browserId);

        while (queue.TryDequeue(out var record) && !_cts!.IsCancellationRequested)
        {
            // Check for pause
            while (_isPaused && !_cts.IsCancellationRequested)
            {
                BrowserStatusChanged?.Invoke(this, new BrowserStatus
                {
                    BrowserId = browserId,
                    Status = "Paused"
                });
                await Task.Delay(500);
            }

            if (_cts.IsCancellationRequested)
                break;

            var page = await _browserPool.AcquirePageAsync(_cts.Token);

            try
            {
                BrowserStatusChanged?.Invoke(this, new BrowserStatus
                {
                    BrowserId = browserId,
                    CurrentRecordName = record.RecordName,
                    Status = "Processing"
                });

                var result = await _recordProcessor.ProcessRecordAsync(page, record, _cts.Token);

                // Update database
                await UpdateRecordStatusAsync(sessionId, record.RecordId, result);

                // Update counters
                Interlocked.Increment(ref _completedCount);
                if (result.Status == SaveStatus.Success)
                    Interlocked.Increment(ref _successCount);
                else
                    Interlocked.Increment(ref _failedCount);

                RecordProcessed?.Invoke(this, result);

                BrowserStatusChanged?.Invoke(this, new BrowserStatus
                {
                    BrowserId = browserId,
                    CurrentRecordName = record.RecordName,
                    Status = result.Status.ToString(),
                    Duration = result.DurationSeconds
                });

                // Delay between saves
                if (_config.DelayBetweenSaves > 0)
                {
                    await Task.Delay(_config.DelayBetweenSaves * 1000);
                }
            }
            finally
            {
                _browserPool.ReleasePage(page);
            }
        }

        Log.Debug("Browser {BrowserId} worker finished", browserId);
    }

    private async Task UpdateRecordStatusAsync(int sessionId, Guid recordId, SaveResult result)
    {
        using var scope = _serviceProvider.CreateScope();
        var db = scope.ServiceProvider.GetRequiredService<AppDbContext>();

        var dbRecord = await db.ProcessedRecords
            .FirstOrDefaultAsync(r => r.RunSessionId == sessionId &&
                                      r.RecordGuid == recordId.ToString());

        if (dbRecord != null)
        {
            dbRecord.Status = result.Status.ToString();
            dbRecord.ErrorMessage = result.ErrorMessage;
            dbRecord.ScreenshotPath = result.ScreenshotPath;
            dbRecord.ProcessedAt = result.ProcessedAt;
            dbRecord.DurationSeconds = result.DurationSeconds;
            dbRecord.Attempts++;
            await db.SaveChangesAsync();
        }
    }

    public void Pause()
    {
        _isPaused = true;
        if (_currentSession != null)
        {
            _currentSession.Status = "Paused";
        }
        StatusChanged?.Invoke(this, "Paused");
        Log.Information("Execution paused");
    }

    public void Resume()
    {
        _isPaused = false;
        if (_currentSession != null)
        {
            _currentSession.Status = "Running";
        }
        StatusChanged?.Invoke(this, "Processing records...");
        Log.Information("Execution resumed");
    }

    public void Stop()
    {
        _cts?.Cancel();
        StatusChanged?.Invoke(this, "Stopping...");
        Log.Information("Execution stop requested");
    }
}

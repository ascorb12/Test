using Microsoft.EntityFrameworkCore;
using System;
using System.IO;
using System.Linq;
using Dynamics365RecordSaver.Models;

namespace Dynamics365RecordSaver.Data;

public class AppDbContext : DbContext
{
    public DbSet<RunSession> RunSessions { get; set; }
    public DbSet<ProcessedRecord> ProcessedRecords { get; set; }

    protected override void OnConfiguring(DbContextOptionsBuilder options)
    {
        var dbPath = Path.Combine(AppContext.BaseDirectory, "data", "progress.db");
        Directory.CreateDirectory(Path.GetDirectoryName(dbPath)!);
        options.UseSqlite($"Data Source={dbPath}");
    }

    protected override void OnModelCreating(ModelBuilder modelBuilder)
    {
        modelBuilder.Entity<ProcessedRecord>()
            .HasIndex(p => new { p.RunSessionId, p.Status });

        modelBuilder.Entity<ProcessedRecord>()
            .HasIndex(p => p.RecordGuid);

        modelBuilder.Entity<RunSession>()
            .HasMany(r => r.ProcessedRecords)
            .WithOne(p => p.RunSession)
            .HasForeignKey(p => p.RunSessionId);
    }
}

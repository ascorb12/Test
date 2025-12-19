# Usage Guide

## Two Ways to Use D365 Record Saver

### Option 1: Streamlit UI (Recommended for Setup)

Best for:
- Initial setup and configuration
- Selecting tables and filtering records
- Monitoring progress visually
- Exporting results

```bash
streamlit run app.py
```

Follow the wizard:
1. Configure connection (API credentials)
2. Setup browser authentication (one-time login)
3. Select table and filter records
4. Configure execution settings
5. Start processing

**Note:** Due to Streamlit's architecture, for large runs (100k+ records) it's better to use the standalone script.

### Option 2: Standalone Script (Recommended for Large Runs)

Best for:
- Processing large batches (100k+ records)
- Running overnight/unattended
- Better performance (no UI overhead)
- Resume functionality

#### Step 1: Setup Run in Streamlit

1. Use Streamlit UI to:
   - Configure connection
   - Authenticate browser
   - Select table and fetch records
   - Start processing (this creates a run_id in database)

2. Note the **run_id** (shown in UI or check database)

#### Step 2: Stop Streamlit and Run Standalone

```bash
# Stop the Streamlit app (Ctrl+C)

# Run standalone processor
python process_records.py <run_id> \
  --environment-url "https://yourorg.crm.dynamics.com" \
  --browsers 10 \
  --delay 2
```

#### Standalone Script Options

```bash
python process_records.py --help

Arguments:
  run_id                  Run ID to process (required)
  --environment-url URL   D365 environment URL (required)
  --browsers N            Number of parallel browsers (default: 10)
  --headless              Run in headless mode (no browser UI)
  --form-timeout N        Form load timeout in seconds (default: 60)
  --save-timeout N        Save timeout in seconds (default: 30)
  --delay N               Delay between saves in seconds (default: 2)
```

#### Example Commands

**Basic usage:**
```bash
python process_records.py 1 \
  --environment-url "https://contoso.crm.dynamics.com"
```

**High performance (more browsers, headless):**
```bash
python process_records.py 1 \
  --environment-url "https://contoso.crm.dynamics.com" \
  --browsers 15 \
  --headless \
  --delay 1
```

**Conservative (fewer browsers, more delay):**
```bash
python process_records.py 1 \
  --environment-url "https://contoso.crm.dynamics.com" \
  --browsers 5 \
  --delay 5
```

**For slow forms:**
```bash
python process_records.py 1 \
  --environment-url "https://contoso.crm.dynamics.com" \
  --form-timeout 120 \
  --save-timeout 60
```

## Typical Workflow

### Small Runs (< 10,000 records)

Use Streamlit UI for everything:

```bash
streamlit run app.py
```

Complete entire process in UI.

### Medium Runs (10,000 - 100,000 records)

1. **Setup in Streamlit:**
   ```bash
   streamlit run app.py
   ```
   - Configure and authenticate
   - Select table, fetch records
   - Note the run_id when created
   - Close Streamlit

2. **Process with standalone script:**
   ```bash
   python process_records.py <run_id> \
     --environment-url "https://yourorg.crm.dynamics.com" \
     --browsers 10
   ```

3. **View results in Streamlit:**
   ```bash
   streamlit run app.py
   ```
   - Export results
   - Generate reports

### Large Runs (100,000+ records)

1. **Setup in Streamlit** (same as above)

2. **Run overnight with nohup:**
   ```bash
   nohup python process_records.py <run_id> \
     --environment-url "https://yourorg.crm.dynamics.com" \
     --browsers 10 \
     --headless > processing.log 2>&1 &
   ```

3. **Monitor progress:**
   ```bash
   # Check log
   tail -f processing.log

   # Check database
   sqlite3 progress.db "SELECT status, COUNT(*) FROM records WHERE run_id=1 GROUP BY status"

   # Check errors
   tail -f logs/run_*/errors.log
   ```

4. **Resume if interrupted:**
   ```bash
   # Same command - it will process pending records
   python process_records.py <run_id> \
     --environment-url "https://yourorg.crm.dynamics.com" \
     --browsers 10
   ```

## Monitoring

### Live Progress

**Standalone script output:**
```
Progress: 10,000 / 450,000 (2.2%) - Success: 9,850, Failed: 150
Progress: 20,000 / 450,000 (4.4%) - Success: 19,700, Failed: 300
...
```

**Database query:**
```bash
sqlite3 progress.db "
  SELECT
    status,
    COUNT(*) as count,
    ROUND(COUNT(*) * 100.0 / (SELECT COUNT(*) FROM records WHERE run_id=1), 2) as pct
  FROM records
  WHERE run_id=1
  GROUP BY status
"
```

### Logs

**Application log:**
```bash
tail -f logs/app.log
```

**Run-specific log:**
```bash
tail -f logs/run_20241218_143022/run.log
```

**Errors only:**
```bash
tail -f logs/run_20241218_143022/errors.log
```

## Resuming Runs

The tool automatically supports resuming:

### After Crash or Interruption

Just run the same command again:

```bash
python process_records.py 1 \
  --environment-url "https://yourorg.crm.dynamics.com"
```

It will:
- Load pending records from database
- Skip already processed records
- Continue where it left off

### After Session Expiration

If session expires during processing:

1. **Re-authenticate browser:**
   ```bash
   streamlit run app.py
   ```
   Click "Re-authenticate Browser" and login

2. **Resume processing:**
   ```bash
   python process_records.py 1 \
     --environment-url "https://yourorg.crm.dynamics.com"
   ```

## Retrying Failed Records

### Automatic Retry

The tool tracks attempts. Failed records can be retried:

```bash
# After a run completes, check failures
sqlite3 progress.db "SELECT COUNT(*) FROM records WHERE run_id=1 AND status='failed'"

# Reset failed to pending
sqlite3 progress.db "UPDATE records SET status='pending' WHERE run_id=1 AND status='failed'"

# Run again
python process_records.py 1 \
  --environment-url "https://yourorg.crm.dynamics.com"
```

### Selective Retry

Export errors, fix issues, then retry specific records:

```bash
# Export errors
python -c "
from database.tracker import ProgressTracker
tracker = ProgressTracker()
tracker.export_to_csv(1, 'errors.csv', errors_only=True)
"

# Review errors.csv and identify patterns
# Fix underlying issues (e.g., missing required fields)

# Retry specific GUIDs
sqlite3 progress.db "
  UPDATE records
  SET status='pending'
  WHERE run_id=1
    AND record_guid IN ('guid1', 'guid2', ...)
"
```

## Performance Tuning

### Finding the Sweet Spot

Start conservative and increase:

```bash
# Test 1: 5 browsers
python process_records.py 1 --browsers 5 --environment-url "..."

# Test 2: 10 browsers
python process_records.py 1 --browsers 10 --environment-url "..."

# Test 3: 15 browsers
python process_records.py 1 --browsers 15 --environment-url "..."
```

Monitor for:
- Success rate > 95%
- No throttling warnings
- Consistent speed

### Troubleshooting Slow Performance

**If forms load slowly:**
```bash
--form-timeout 120  # Increase timeout
```

**If saves are slow:**
```bash
--save-timeout 60   # Increase timeout
--delay 3           # Add more delay
```

**If getting throttled:**
```bash
--browsers 5        # Reduce browsers
--delay 5           # Increase delay
```

## Exporting Results

### Using Streamlit UI

1. Open Streamlit:
   ```bash
   streamlit run app.py
   ```

2. Navigate to running screen (will show completed run)

3. Click export buttons:
   - Export All Results (CSV)
   - Export Errors Only (CSV)
   - Generate Summary Report (JSON)

### Using Python Script

```python
from database.tracker import ProgressTracker

tracker = ProgressTracker()

# Export all results
tracker.export_to_csv(run_id=1, output_path='results.csv', errors_only=False)

# Export errors only
tracker.export_to_csv(run_id=1, output_path='errors.csv', errors_only=True)

# Generate summary
tracker.generate_summary_json(run_id=1, output_path='summary.json')
```

### Using SQLite Directly

```bash
# Export to CSV
sqlite3 progress.db -header -csv \
  "SELECT * FROM records WHERE run_id=1" \
  > results.csv

# Get summary
sqlite3 progress.db \
  "SELECT status, COUNT(*) FROM records WHERE run_id=1 GROUP BY status"
```

## Tips & Tricks

### Running Multiple Instances

You can run multiple independent runs:

```bash
# Terminal 1: Run ID 1 (contacts)
python process_records.py 1 --environment-url "..." --browsers 5

# Terminal 2: Run ID 2 (accounts)
python process_records.py 2 --environment-url "..." --browsers 5
```

**Warning:** Total browsers across all runs count toward throttling limits!

### Scheduling with Cron

Run automatically every night:

```bash
# crontab -e
0 2 * * * cd /path/to/d365-record-saver && /path/to/venv/bin/python process_records.py 1 --environment-url "..." --headless
```

### Estimating Duration

**Formula:**
```
Duration (hours) = (Total Records / Browsers) × (Avg Time + Delay) / 3600
```

**Example:**
```
450,000 records
10 browsers
5 seconds avg time
2 seconds delay

= (450,000 / 10) × 7 / 3600
= 45,000 × 7 / 3600
= 87.5 hours
```

### Resource Usage

**Per browser:**
- Memory: ~200-300 MB
- CPU: 5-10% (spikes during page load)

**10 browsers:**
- Memory: ~2-3 GB
- CPU: 50-100%

Plan accordingly for your system!

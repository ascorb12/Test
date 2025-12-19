# D365 Record Saver - Setup Guide

## Quick Start

### 1. Prerequisites

- Python 3.11 or higher
- Azure AD App Registration (see below)
- D365 environment access

### 2. Azure AD App Registration

Before using this tool, you need to register an application in Azure AD:

#### Step-by-Step:

1. Go to [Azure Portal](https://portal.azure.com)
2. Navigate to **Azure Active Directory** > **App registrations**
3. Click **New registration**
4. Enter a name: "D365 Record Saver"
5. Select **Accounts in this organizational directory only**
6. Click **Register**

#### Configure API Permissions:

1. In your app registration, go to **API permissions**
2. Click **Add a permission**
3. Select **Dynamics CRM**
4. Choose **Delegated permissions**
5. Check **user_impersonation**
6. Click **Add permissions**
7. Click **Grant admin consent** (requires admin)

#### Create Client Secret:

1. Go to **Certificates & secrets**
2. Click **New client secret**
3. Enter description: "D365 Record Saver Secret"
4. Choose expiration (1 year recommended)
5. Click **Add**
6. **COPY THE VALUE IMMEDIATELY** - you won't see it again!

#### Note Your IDs:

From the **Overview** page, copy:
- **Application (client) ID**
- **Directory (tenant) ID**

### 3. Installation

```bash
# Create virtual environment
python -m venv venv

# Activate virtual environment
# On Windows:
venv\Scripts\activate
# On Linux/Mac:
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Install Playwright browsers
playwright install chromium
```

### 4. First Run

```bash
# Start the application
streamlit run app.py
```

The app will open in your browser at `http://localhost:8501`

### 5. Configuration Steps

#### Step 1: Configure Connection

1. Enter your **D365 Environment URL** (e.g., `https://yourorg.crm.dynamics.com`)
2. Enter your **Azure AD Tenant ID**
3. Enter your **Azure AD Client ID**
4. Enter your **Client Secret**
5. Check "Save configuration" to avoid re-entering
6. Click **Connect**

You should see "✅ Connected to [Your Org Name]"

#### Step 2: Browser Authentication

1. Click **Setup Browser Login**
2. A Chrome window will open
3. Complete the full login process:
   - Enter your email
   - Enter your password
   - Complete MFA (Authenticator app, SMS, etc.)
   - Wait for D365 to fully load
4. The browser will close automatically
5. You should see "✅ Browser authentication successful!"

**Important:** This browser session is saved and reused for all parallel browsers.

#### Step 3: Select Table

1. Choose an entity/table from the dropdown
2. Optionally apply filters:
   - Date range (Created On / Modified On)
   - Custom FetchXML
3. Click **Fetch Records**
4. Verify the record count looks correct

#### Step 4: Configure Execution

1. Set **Parallel Browsers** (start with 5-10 for testing)
2. Adjust timeouts if needed
3. Enable **Screenshot on Error** (recommended)
4. Review estimated time
5. Click **Start Processing**

### 6. Monitoring

While processing:
- Watch the progress bar
- Monitor success/failure counts
- Check logs in `logs/` directory
- Review screenshots in `screenshots/` if errors occur

### 7. Exporting Results

After completion:
- **Export All Results** - Full CSV with all records
- **Export Errors Only** - Just failed records for review
- **Generate Summary Report** - JSON summary with statistics

## Troubleshooting

### "Authentication failed"

- Verify Tenant ID and Client ID are correct
- Check Client Secret is valid (not expired)
- Ensure API permissions are granted and consented

### "Session expired" errors during processing

- Click "Re-authenticate Browser" in the UI
- Complete login again
- Resume processing

### Slow performance

- Reduce number of parallel browsers
- Increase delay between saves
- Check your D365 environment performance
- Try running during off-peak hours

### "Could not find save button"

- D365 UI varies by version and customization
- Update selectors in `automation/record_saver.py`
- Check browser console for element IDs
- Try with headless=False to see what's happening

### Throttling detected

- Reduce parallel browsers (start with 5)
- Increase delay between saves (3-5 seconds)
- Contact D365 admin about service protection limits

## Best Practices

### Testing

1. **Start Small**: Test with 100-500 records first
2. **Verify Results**: Check a few records manually in D365
3. **Monitor Logs**: Watch for patterns in errors
4. **Adjust Settings**: Tune based on success rate

### Production Runs

1. **Off-Peak Hours**: Run during nights/weekends
2. **Conservative Settings**: 5-10 browsers, 2-3 sec delay
3. **Monitor Actively**: Check first 1000 records, then periodically
4. **Plan for Duration**: Large runs may take days

### Performance Tuning

- **More browsers = faster but riskier**
- **Delays reduce throttling risk**
- **Headless mode = slightly faster**
- **Screenshot on error = helpful but slower**

## Architecture Notes

### How It Works

1. **API Layer**: MSAL authenticates to Dataverse API to fetch record metadata
2. **Browser Automation**: Playwright opens actual D365 forms in Chrome
3. **Parallel Processing**: Multiple browser instances work simultaneously
4. **Progress Tracking**: SQLite database tracks every record
5. **Error Handling**: Screenshots and detailed logs for failures

### Why Browser Automation?

D365 client-side automation (JavaScript OnSave, Business Rules) only fires when:
- A real user interacts with the form UI
- The save button is actually clicked
- The browser context is present

API updates bypass all of this. That's why we use browser automation.

### Limitations

- Requires valid D365 user license
- Subject to API and service protection limits
- Cannot bypass form validation (that's intentional!)
- Performance depends on D365 environment health

## Security

### Protecting Credentials

- `config.json` contains your client secret
- This file is in `.gitignore` - don't commit it!
- Use environment variables or Azure Key Vault for production

### Browser Session

- Browser profile stored in `browser_data/`
- Contains authentication tokens
- Also in `.gitignore` - don't commit!
- Delete this folder to clear session

## Support

### Logs

Check these locations for debugging:
- `logs/app.log` - General application log
- `logs/run_YYYYMMDD_HHMMSS/run.log` - Detailed run log
- `logs/run_YYYYMMDD_HHMMSS/errors.log` - Errors only

### Database

Progress tracked in `progress.db`:
- View with any SQLite browser
- Resume interrupted runs
- Analyze error patterns

### Screenshots

Saved to `screenshots/` when errors occur:
- Named with browser ID, record GUID, timestamp
- Shows exact state when error occurred
- Helps identify form validation issues

## Advanced Usage

### Custom FetchXML

Use FetchXML for complex filtering:

```xml
<fetch>
  <entity name="contact">
    <attribute name="contactid"/>
    <attribute name="fullname"/>
    <filter type="and">
      <condition attribute="statecode" operator="eq" value="0"/>
      <condition attribute="createdon" operator="last-x-days" value="30"/>
    </filter>
  </entity>
</fetch>
```

### Resuming Interrupted Runs

If the app crashes:
1. Restart the app
2. It will detect incomplete run
3. Choose "Resume" to continue where you left off

### Retry Failed Records

After a run completes:
1. Review errors in `errors.log`
2. Fix issues if possible (e.g., missing required fields)
3. Use "Retry All Failed" button
4. Or export errors CSV and re-import after fixes

## License

MIT License - See LICENSE file for details

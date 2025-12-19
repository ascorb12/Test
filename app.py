"""D365 Record Saver - Main Streamlit Application."""

import streamlit as st
import asyncio
import json
import time
from pathlib import Path
from datetime import datetime
from typing import Dict, List

from auth.msal_auth import DataverseAuthenticator
from auth.browser_auth import BrowserAuthManager, setup_browser_login, verify_browser_session
from api.dataverse import DataverseClient
from database.tracker import ProgressTracker
from automation.browser_pool import BrowserPool, BrowserInstance
from automation.record_saver import RecordSaver
from utils.logging_config import RunLogger, get_logger

logger = get_logger(__name__)

# Page config
st.set_page_config(
    page_title="D365 Record Saver",
    page_icon="💾",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Session state initialization
if 'config' not in st.session_state:
    st.session_state.config = {}
if 'authenticated' not in st.session_state:
    st.session_state.authenticated = False
if 'browser_authenticated' not in st.session_state:
    st.session_state.browser_authenticated = False
if 'selected_entity' not in st.session_state:
    st.session_state.selected_entity = None
if 'records' not in st.session_state:
    st.session_state.records = []
if 'run_id' not in st.session_state:
    st.session_state.run_id = None
if 'running' not in st.session_state:
    st.session_state.running = False
if 'paused' not in st.session_state:
    st.session_state.paused = False


def load_config():
    """Load saved configuration from file."""
    config_file = Path("config.json")
    if config_file.exists():
        with open(config_file, 'r') as f:
            return json.load(f)
    return {}


def save_config(config: Dict):
    """Save configuration to file."""
    with open("config.json", 'w') as f:
        json.dump(config, f, indent=2)


def show_configuration_screen():
    """Display configuration and authentication screen."""
    st.title("D365 Record Saver - Configuration")

    st.markdown("""
    Configure your Dynamics 365 connection settings. Your credentials will be used to
    authenticate with the Dataverse API and browser automation.
    """)

    # Load saved config button
    col1, col2 = st.columns([3, 1])
    with col2:
        if st.button("📂 Load Saved Config"):
            saved_config = load_config()
            if saved_config:
                st.session_state.config = saved_config
                st.success("Configuration loaded!")
                st.rerun()
            else:
                st.warning("No saved configuration found")

    st.divider()

    # Configuration form
    with st.form("config_form"):
        st.subheader("Connection Settings")

        environment_url = st.text_input(
            "D365 Environment URL",
            value=st.session_state.config.get('environment_url', ''),
            placeholder="https://yourorg.crm.dynamics.com",
            help="Your Dynamics 365 environment URL"
        )

        col1, col2 = st.columns(2)
        with col1:
            tenant_id = st.text_input(
                "Azure AD Tenant ID",
                value=st.session_state.config.get('tenant_id', ''),
                help="Your Azure AD Tenant ID"
            )

        with col2:
            client_id = st.text_input(
                "Azure AD Client ID",
                value=st.session_state.config.get('client_id', ''),
                help="Your Azure AD Application (client) ID"
            )

        client_secret = st.text_input(
            "Client Secret",
            type="password",
            value=st.session_state.config.get('client_secret', ''),
            help="Client secret for the Azure AD app"
        )

        save_config_checkbox = st.checkbox(
            "Save configuration for future use",
            value=True
        )

        submit = st.form_submit_button("🔌 Connect", type="primary")

        if submit:
            if not all([environment_url, tenant_id, client_id, client_secret]):
                st.error("Please fill in all fields")
            else:
                # Test connection
                with st.spinner("Testing connection to Dataverse..."):
                    try:
                        auth = DataverseAuthenticator(
                            tenant_id=tenant_id,
                            client_id=client_id,
                            client_secret=client_secret,
                            environment_url=environment_url
                        )

                        # Test connection
                        whoami = auth.test_connection()
                        org_info = auth.get_organization_info()

                        # Save to session state
                        st.session_state.config = {
                            'environment_url': environment_url,
                            'tenant_id': tenant_id,
                            'client_id': client_id,
                            'client_secret': client_secret
                        }

                        st.session_state.authenticated = True

                        # Save to file if requested
                        if save_config_checkbox:
                            save_config(st.session_state.config)

                        st.success(f"✅ Connected to {org_info.get('name', 'Dynamics 365')}")
                        st.info(f"User ID: {whoami.get('UserId', 'Unknown')}")

                        time.sleep(1)
                        st.rerun()

                    except Exception as e:
                        st.error(f"❌ Connection failed: {str(e)}")


def show_browser_auth_screen():
    """Display browser authentication setup."""
    st.title("Browser Authentication")

    st.markdown("""
    Before processing records, you need to authenticate a browser session.
    This session will be reused across all parallel browsers to avoid repeated MFA prompts.
    """)

    # Check if session exists
    auth_manager = BrowserAuthManager(st.session_state.config['environment_url'])

    if auth_manager.session_exists():
        st.success("✅ Browser session data found")

        # Verify session
        if st.button("🔍 Verify Session"):
            with st.spinner("Verifying browser session..."):
                try:
                    is_valid = asyncio.run(verify_browser_session(
                        st.session_state.config['environment_url']
                    ))

                    if is_valid:
                        st.success("✅ Session is valid!")
                        st.session_state.browser_authenticated = True
                    else:
                        st.warning("⚠️ Session expired. Please re-authenticate.")
                        st.session_state.browser_authenticated = False

                except Exception as e:
                    st.error(f"❌ Verification failed: {str(e)}")
                    st.session_state.browser_authenticated = False

    else:
        st.warning("No browser session found. Please setup authentication.")

    st.divider()

    # Setup/Re-authenticate button
    if st.button("🌐 Setup Browser Login", type="primary"):
        with st.spinner("Opening browser for login... Please complete the login in the browser window."):
            try:
                success = asyncio.run(setup_browser_login(
                    st.session_state.config['environment_url']
                ))

                if success:
                    st.success("✅ Browser authentication successful!")
                    st.session_state.browser_authenticated = True
                    time.sleep(1)
                    st.rerun()
                else:
                    st.error("❌ Browser authentication failed")

            except Exception as e:
                st.error(f"❌ Setup failed: {str(e)}")

    # Continue button
    if st.session_state.browser_authenticated:
        if st.button("➡️ Continue to Table Selection"):
            st.session_state.screen = 'table_selection'
            st.rerun()


def show_table_selection_screen():
    """Display table selection and filtering screen."""
    st.title("Table Selection & Filtering")

    # Get API client
    auth = DataverseAuthenticator(**st.session_state.config)
    client = DataverseClient(auth)

    # Fetch entities
    if 'entities' not in st.session_state:
        with st.spinner("Loading entities..."):
            try:
                entities = asyncio.run(client.get_entities())
                st.session_state.entities = entities
            except Exception as e:
                st.error(f"Failed to load entities: {str(e)}")
                return

    entities = st.session_state.entities

    # Filter options
    show_custom_only = st.checkbox("Show custom entities only", value=False)

    if show_custom_only:
        filtered_entities = [e for e in entities if e['is_custom']]
    else:
        filtered_entities = entities

    # Entity selection
    entity_options = {
        f"{e['display_name']} ({e['logical_name']})": e
        for e in filtered_entities
    }

    selected_entity_name = st.selectbox(
        "Select Entity/Table",
        options=list(entity_options.keys()),
        index=0 if entity_options else None
    )

    if selected_entity_name:
        selected_entity = entity_options[selected_entity_name]
        st.session_state.selected_entity = selected_entity

        st.info(f"""
        **Entity:** {selected_entity['display_name']}
        **Logical Name:** {selected_entity['logical_name']}
        **Primary ID:** {selected_entity['primary_id']}
        **Primary Name:** {selected_entity['primary_name']}
        """)

        st.divider()

        # Filtering options
        st.subheader("Filters (Optional)")

        with st.expander("📅 Date Range Filter"):
            date_field = st.selectbox(
                "Date Field",
                options=["createdon", "modifiedon"],
                format_func=lambda x: "Created On" if x == "createdon" else "Modified On"
            )

            col1, col2 = st.columns(2)
            with col1:
                date_from = st.date_input("From Date", value=None)
            with col2:
                date_to = st.date_input("To Date", value=None)

        with st.expander("🔍 Custom FetchXML (Advanced)"):
            custom_fetchxml = st.text_area(
                "FetchXML Query",
                placeholder="<fetch>...</fetch>",
                height=150
            )

        st.divider()

        # Fetch records button
        if st.button("📊 Fetch Records", type="primary"):
            with st.spinner("Fetching records..."):
                try:
                    # Build FetchXML if needed
                    fetch_xml = None
                    if custom_fetchxml:
                        fetch_xml = custom_fetchxml
                    elif date_from or date_to:
                        filters = {
                            'date_field': date_field,
                            'date_from': date_from.isoformat() if date_from else None,
                            'date_to': date_to.isoformat() if date_to else None,
                            'primary_name': selected_entity['primary_name']
                        }
                        fetch_xml = client.build_fetchxml_filter(
                            selected_entity['logical_name'],
                            selected_entity['primary_id'],
                            filters
                        )

                    # Get records
                    records = asyncio.run(client.get_records(
                        entity_name=selected_entity['logical_name'],
                        primary_id=selected_entity['primary_id'],
                        primary_name=selected_entity['primary_name'],
                        fetch_xml=fetch_xml,
                        max_records=None  # Get all
                    ))

                    st.session_state.records = records
                    st.success(f"✅ Found {len(records):,} records")

                    time.sleep(0.5)
                    st.rerun()

                except Exception as e:
                    st.error(f"❌ Failed to fetch records: {str(e)}")

    # Show record count and continue
    if st.session_state.records:
        st.divider()
        st.metric("Records Loaded", f"{len(st.session_state.records):,}")

        if st.button("➡️ Continue to Execution Setup"):
            st.session_state.screen = 'execution'
            st.rerun()


def show_execution_screen():
    """Display execution configuration and control screen."""
    st.title("Execution Configuration")

    # Configuration panel
    st.subheader("⚙️ Settings")

    col1, col2 = st.columns(2)

    with col1:
        parallel_browsers = st.slider(
            "Parallel Browsers",
            min_value=1,
            max_value=50,
            value=10,
            help="Number of simultaneous browser instances"
        )

        # Warning based on browser count
        if parallel_browsers > 30:
            st.error("⚠️ Very high risk of throttling and account lockout!")
        elif parallel_browsers > 15:
            st.warning("⚠️ High browser count may trigger D365 throttling")

        form_load_timeout = st.slider(
            "Form Load Timeout (seconds)",
            min_value=30,
            max_value=180,
            value=60
        )

        save_timeout = st.slider(
            "Save Timeout (seconds)",
            min_value=15,
            max_value=120,
            value=30
        )

    with col2:
        delay_between_saves = st.slider(
            "Delay Between Saves (seconds)",
            min_value=0,
            max_value=30,
            value=2
        )

        retry_failed = st.checkbox("Retry Failed Records", value=True)
        screenshot_on_error = st.checkbox("Screenshot on Error", value=True)
        headless_mode = st.checkbox("Headless Mode", value=False)

    # Calculate estimates
    total_records = len(st.session_state.records)
    avg_time_per_record = 5 + delay_between_saves  # Rough estimate
    estimated_seconds = (total_records / parallel_browsers) * avg_time_per_record
    estimated_hours = estimated_seconds / 3600

    st.info(f"""
    **Estimated Time:** ~{estimated_hours:.1f} hours
    **Total Records:** {total_records:,}
    **Parallel Browsers:** {parallel_browsers}
    """)

    st.divider()

    # Execution config
    execution_config = {
        'parallel_browsers': parallel_browsers,
        'form_load_timeout': form_load_timeout,
        'save_timeout': save_timeout,
        'delay_between_saves': delay_between_saves,
        'retry_failed': retry_failed,
        'screenshot_on_error': screenshot_on_error,
        'headless': headless_mode
    }

    st.session_state.execution_config = execution_config

    # Start button
    if st.button("▶️ Start Processing", type="primary"):
        st.session_state.screen = 'running'
        st.rerun()


def show_running_screen():
    """Display execution progress screen."""
    st.title("Processing Records")

    # Initialize run if not started
    if st.session_state.run_id is None:
        # Create run in database
        tracker = ProgressTracker()
        run_id = tracker.create_run(
            entity_name=st.session_state.selected_entity['logical_name'],
            total_records=len(st.session_state.records),
            parallel_browsers=st.session_state.execution_config['parallel_browsers'],
            config=st.session_state.execution_config
        )

        # Add records to track
        tracker.add_records(run_id, st.session_state.records)
        st.session_state.run_id = run_id

        logger.info(f"Created run {run_id}")

    # Get tracker
    tracker = ProgressTracker()
    run_id = st.session_state.run_id

    # Progress display
    stats = tracker.get_run_stats(run_id)

    # Progress bar
    progress = stats['successful'] + stats['failed'] + stats['skipped']
    progress_pct = (progress / stats['total_records']) * 100 if stats['total_records'] > 0 else 0

    st.progress(progress_pct / 100)

    # Metrics
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric("Completed", f"{progress:,} / {stats['total_records']:,}")
    with col2:
        st.metric("Successful", f"{stats['successful']:,}")
    with col3:
        st.metric("Failed", f"{stats['failed']:,}")
    with col4:
        st.metric("Pending", f"{stats['pending']:,}")

    # Control buttons
    col1, col2, col3 = st.columns(3)
    with col1:
        if not st.session_state.running:
            if st.button("▶️ Start", type="primary"):
                st.session_state.running = True
                st.rerun()

    with col2:
        if st.session_state.running and not st.session_state.paused:
            if st.button("⏸️ Pause"):
                st.session_state.paused = True

    with col3:
        if st.session_state.running:
            if st.button("⏹️ Stop"):
                st.session_state.running = False
                tracker.update_run_status(run_id, 'stopped')
                st.info("Stopped processing")

    # If running, process records
    if st.session_state.running and not st.session_state.paused:
        run_processing(tracker, run_id)
    elif progress >= stats['total_records']:
        # Run complete
        st.success("✅ Processing complete!")
        tracker.update_run_status(run_id, 'completed')

        # Show export options
        show_export_options(tracker, run_id)


def run_processing(tracker: ProgressTracker, run_id: int):
    """Run the actual processing (simplified for Streamlit)."""
    st.info("Processing is running... (Note: Full implementation requires background worker)")

    # Note: In a real implementation, this would run in a background thread/process
    # For now, showing the concept
    st.warning("""
    **Implementation Note:**
    Full processing requires a background worker due to Streamlit's architecture.
    Consider using:
    - Streamlit + background thread
    - Separate processing script + Streamlit for monitoring
    - Celery/Redis for task queue
    """)


def show_export_options(tracker: ProgressTracker, run_id: int):
    """Show export and reporting options."""
    st.divider()
    st.subheader("📊 Export & Reports")

    col1, col2, col3 = st.columns(3)

    with col1:
        if st.button("📥 Export All Results (CSV)"):
            output_path = f"results_run_{run_id}.csv"
            tracker.export_to_csv(run_id, output_path, errors_only=False)
            st.success(f"Exported to {output_path}")

    with col2:
        if st.button("⚠️ Export Errors Only (CSV)"):
            output_path = f"errors_run_{run_id}.csv"
            tracker.export_to_csv(run_id, output_path, errors_only=True)
            st.success(f"Exported to {output_path}")

    with col3:
        if st.button("📄 Generate Summary Report"):
            output_path = f"summary_run_{run_id}.json"
            summary = tracker.generate_summary_json(run_id, output_path)
            st.success(f"Summary saved to {output_path}")
            st.json(summary)


def main():
    """Main application logic."""

    # Sidebar
    with st.sidebar:
        st.title("Navigation")

        # Check authentication status
        if not st.session_state.authenticated:
            st.info("Please configure connection")
            current_screen = 'config'
        elif not st.session_state.browser_authenticated:
            st.info("Please setup browser authentication")
            current_screen = 'browser_auth'
        elif not st.session_state.selected_entity or not st.session_state.records:
            current_screen = st.session_state.get('screen', 'table_selection')
        else:
            current_screen = st.session_state.get('screen', 'execution')

        # Show current step
        st.markdown(f"""
        **Current Step:**
        - {'✅' if st.session_state.authenticated else '⏺️'} Configuration
        - {'✅' if st.session_state.browser_authenticated else '⏺️'} Browser Auth
        - {'✅' if st.session_state.records else '⏺️'} Table Selection
        - {'✅' if st.session_state.run_id else '⏺️'} Execution
        """)

        st.divider()

        # Reset button
        if st.button("🔄 Start Over"):
            for key in list(st.session_state.keys()):
                del st.session_state[key]
            st.rerun()

    # Show appropriate screen
    if current_screen == 'config':
        show_configuration_screen()
    elif current_screen == 'browser_auth':
        show_browser_auth_screen()
    elif current_screen == 'table_selection':
        show_table_selection_screen()
    elif current_screen == 'execution':
        show_execution_screen()
    elif current_screen == 'running':
        show_running_screen()


if __name__ == "__main__":
    main()

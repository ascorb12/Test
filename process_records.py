"""Standalone record processing script - run independently from Streamlit UI."""

import asyncio
import argparse
import sys
from pathlib import Path
from typing import List, Dict
from datetime import datetime

from database.tracker import ProgressTracker
from automation.browser_pool import BrowserPool
from automation.record_saver import RecordSaver
from utils.logging_config import RunLogger


async def process_record_worker(browser, record: Dict, saver: RecordSaver,
                                tracker: ProgressTracker, run_id: int,
                                logger: RunLogger):
    """
    Worker function to process a single record.

    Args:
        browser: Browser instance from pool
        record: Record to process
        saver: RecordSaver instance
        tracker: ProgressTracker instance
        run_id: Current run ID
        logger: RunLogger instance
    """
    record_guid = record['id']
    record_name = record.get('name', 'Unnamed')
    entity_name = record['entity']

    try:
        # Mark as processing
        tracker.mark_record_processing(run_id, record_guid)

        # Update browser's current record
        browser.current_record = {
            'guid': record_guid,
            'name': record_name,
            'entity': entity_name
        }

        # Log start
        logger.log_record_start(browser.id, entity_name, record_guid, record_name)

        # Perform save
        result = await saver.save_record(browser.page, record, browser.id)

        # Update database based on result
        if result.status == 'success':
            tracker.update_record_status(
                run_id, record_guid, 'success',
                duration_seconds=result.duration
            )
            logger.log_record_success(
                browser.id, entity_name, record_guid,
                record_name, result.duration
            )

        elif result.status == 'session_expired':
            # Mark as failed but don't count as attempt
            tracker.update_record_status(
                run_id, record_guid, 'failed',
                error_message=result.error_message,
                screenshot_path=result.screenshot_path,
                duration_seconds=result.duration
            )
            logger.log_session_expired(browser.id)
            # Return False to signal session expired
            return False

        elif result.status == 'skipped':
            tracker.update_record_status(
                run_id, record_guid, 'skipped',
                error_message=result.error_message,
                screenshot_path=result.screenshot_path,
                duration_seconds=result.duration
            )
            logger.log_record_skip(
                browser.id, entity_name, record_guid,
                record_name, result.error_message
            )

        else:  # failed
            tracker.update_record_status(
                run_id, record_guid, 'failed',
                error_message=result.error_message,
                screenshot_path=result.screenshot_path,
                duration_seconds=result.duration
            )
            logger.log_record_error(
                browser.id, entity_name, record_guid,
                record_name, result.error_message, result.duration
            )

        return True

    except Exception as e:
        # Unexpected error
        tracker.update_record_status(
            run_id, record_guid, 'failed',
            error_message=f'Unexpected error: {str(e)}',
            duration_seconds=0
        )
        logger.log_record_error(
            browser.id, entity_name, record_guid,
            record_name, str(e), 0
        )
        return True


async def process_records_parallel(run_id: int, environment_url: str,
                                   config: Dict):
    """
    Process records in parallel using browser pool.

    Args:
        run_id: Run ID to process
        environment_url: D365 environment URL
        config: Execution configuration
    """
    tracker = ProgressTracker()
    logger = RunLogger(run_id)

    # Get run info
    stats = tracker.get_run_stats(run_id)
    entity_name = stats['entity_name']
    total_records = stats['total_records']
    parallel_browsers = config['parallel_browsers']

    logger.log_run_start(entity_name, total_records, parallel_browsers)
    print(f"\nStarting run {run_id}")
    print(f"Entity: {entity_name}")
    print(f"Total records: {total_records:,}")
    print(f"Parallel browsers: {parallel_browsers}")
    print(f"Logs: {logger.get_run_log_path()}\n")

    # Initialize browser pool
    pool = BrowserPool()
    pool_initialized = await pool.initialize(
        count=parallel_browsers,
        headless=config.get('headless', False),
        profile_path="browser_data"
    )

    if not pool_initialized:
        print("❌ Failed to initialize browser pool")
        tracker.update_run_status(run_id, 'failed')
        return

    print(f"✅ Browser pool initialized with {parallel_browsers} browsers\n")

    # Create record saver
    saver = RecordSaver(environment_url, config)

    try:
        # Get pending records
        pending_records = tracker.get_pending_records(run_id)

        if not pending_records:
            print("No pending records to process")
            tracker.update_run_status(run_id, 'completed')
            return

        print(f"Processing {len(pending_records):,} pending records...\n")

        # Create task queue
        tasks = []
        session_expired = False

        for i, record in enumerate(pending_records):
            if session_expired:
                print("\n⚠️ Session expired - stopping processing")
                break

            # Wait for available browser
            browser = await pool.wait_for_available_browser()

            # Create task
            task = asyncio.create_task(
                process_and_release(
                    browser, record, saver, tracker, run_id, logger, pool
                )
            )
            tasks.append(task)

            # Progress update every 100 records
            if (i + 1) % 100 == 0:
                current_stats = tracker.get_run_stats(run_id)
                completed = current_stats['successful'] + current_stats['failed'] + current_stats['skipped']
                print(f"Progress: {completed:,} / {total_records:,} "
                      f"({completed/total_records*100:.1f}%) - "
                      f"Success: {current_stats['successful']:,}, "
                      f"Failed: {current_stats['failed']:,}")

                # Health check every 100 records
                for browser_inst in pool.browsers:
                    healthy = await pool.check_browser_health(browser_inst)
                    if not healthy:
                        logger.log_browser_status(
                            browser_inst.id, "UNHEALTHY", "Restarting browser"
                        )
                        await pool.restart_browser(browser_inst.id)

        # Wait for all tasks to complete
        if tasks:
            results = await asyncio.gather(*tasks, return_exceptions=True)

            # Check if any session expired
            if False in results:
                session_expired = True
                print("\n⚠️ Session expired detected in results")

        # Final statistics
        final_stats = tracker.get_run_stats(run_id)
        logger.log_run_complete(final_stats)

        print("\n" + "="*60)
        print("PROCESSING COMPLETE")
        print("="*60)
        print(f"Total Records:    {final_stats['total_records']:,}")
        print(f"Successful:       {final_stats['successful']:,}")
        print(f"Failed:           {final_stats['failed']:,}")
        print(f"Skipped:          {final_stats['skipped']:,}")
        print(f"Pending:          {final_stats['pending']:,}")
        print(f"Avg Duration:     {final_stats['avg_duration_seconds']:.2f}s")
        print("="*60)

        if session_expired:
            tracker.update_run_status(run_id, 'paused')
            print("\n⚠️ Run paused due to session expiration")
            print("Re-authenticate browser and run again to resume")
        elif final_stats['pending'] == 0:
            tracker.update_run_status(run_id, 'completed')
            print("\n✅ Run completed successfully")
        else:
            tracker.update_run_status(run_id, 'paused')
            print(f"\n⏸️ Run paused with {final_stats['pending']:,} pending records")

        # Generate summary
        summary_path = logger.get_summary_path()
        if summary_path:
            tracker.generate_summary_json(run_id, str(summary_path))
            print(f"\n📄 Summary saved to: {summary_path}")

    except KeyboardInterrupt:
        print("\n\n⏹️ Processing interrupted by user")
        tracker.update_run_status(run_id, 'paused')

    except Exception as e:
        print(f"\n❌ Error during processing: {str(e)}")
        tracker.update_run_status(run_id, 'failed')
        raise

    finally:
        # Clean up
        print("\nClosing browsers...")
        await pool.close_all()
        print("✅ Cleanup complete")


async def process_and_release(browser, record, saver, tracker, run_id, logger, pool):
    """Process record and release browser back to pool."""
    try:
        result = await process_record_worker(
            browser, record, saver, tracker, run_id, logger
        )
        return result
    finally:
        await pool.release_browser(browser)


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="D365 Record Saver - Standalone Processing Script"
    )
    parser.add_argument(
        'run_id',
        type=int,
        help='Run ID to process (from database)'
    )
    parser.add_argument(
        '--environment-url',
        required=True,
        help='D365 environment URL'
    )
    parser.add_argument(
        '--browsers',
        type=int,
        default=10,
        help='Number of parallel browsers (default: 10)'
    )
    parser.add_argument(
        '--headless',
        action='store_true',
        help='Run browsers in headless mode'
    )
    parser.add_argument(
        '--form-timeout',
        type=int,
        default=60,
        help='Form load timeout in seconds (default: 60)'
    )
    parser.add_argument(
        '--save-timeout',
        type=int,
        default=30,
        help='Save timeout in seconds (default: 30)'
    )
    parser.add_argument(
        '--delay',
        type=int,
        default=2,
        help='Delay between saves in seconds (default: 2)'
    )

    args = parser.parse_args()

    # Build config
    config = {
        'parallel_browsers': args.browsers,
        'headless': args.headless,
        'form_load_timeout': args.form_timeout,
        'save_timeout': args.save_timeout,
        'delay_between_saves': args.delay,
        'screenshot_on_error': True,
        'retry_failed': True
    }

    # Run processing
    try:
        asyncio.run(process_records_parallel(
            args.run_id,
            args.environment_url,
            config
        ))
    except KeyboardInterrupt:
        print("\n\nExiting...")
        sys.exit(0)
    except Exception as e:
        print(f"\n❌ Fatal error: {str(e)}")
        sys.exit(1)


if __name__ == "__main__":
    main()

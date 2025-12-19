"""Core record saver automation logic."""

import asyncio
import time
from pathlib import Path
from typing import Dict, Optional
from dataclasses import dataclass
from playwright.async_api import Page, TimeoutError as PlaywrightTimeout
from utils.logging_config import get_logger

logger = get_logger(__name__)


# D365 UI Selectors (may vary by version)
SELECTORS = {
    # Form loaded indicators
    'command_bar': '[data-id="form-header-title"]',
    'form_container': '[data-id="form-component-container"]',
    'loading_spinner': '.ms-Spinner',

    # Save button options (try in order)
    'save_button_primary': 'button[data-id="form-save-btn"]',
    'save_button_aria': 'button[aria-label="Save"]',
    'save_button_command': '[data-id="edit-form-save-btn"]',

    # Save status indicators
    'save_notification': '[data-id="notificationWrapper"]',
    'error_notification': '[data-id="errorDialogdialog"]',
    'validation_error': '.validation-error-message',
    'error_dialog': '[role="dialog"][aria-label*="Error"]',

    # Login detection (for session expired)
    'login_page': 'input[name="loginfmt"]',
    'mfa_prompt': '#idDiv_SAOTCC_Description'
}


@dataclass
class SaveResult:
    """Result of a save operation."""
    status: str  # 'success', 'failed', 'skipped', 'session_expired'
    error_message: Optional[str] = None
    screenshot_path: Optional[str] = None
    duration: float = 0.0


class RecordSaver:
    """Handles opening and saving individual D365 records."""

    def __init__(self, environment_url: str, config: Dict):
        """
        Initialize record saver.

        Args:
            environment_url: D365 environment URL
            config: Configuration dictionary with timeouts, etc.
        """
        self.environment_url = environment_url.rstrip('/')
        self.config = config

        # Timeouts
        self.form_load_timeout = config.get('form_load_timeout', 60) * 1000  # ms
        self.save_timeout = config.get('save_timeout', 30) * 1000  # ms
        self.delay_between_saves = config.get('delay_between_saves', 2)  # seconds

        # Options
        self.screenshot_on_error = config.get('screenshot_on_error', True)

        # Screenshots directory
        self.screenshots_dir = Path("screenshots")
        self.screenshots_dir.mkdir(exist_ok=True)

    def build_record_url(self, entity_name: str, record_guid: str) -> str:
        """
        Build URL for D365 record form.

        Args:
            entity_name: Entity logical name
            record_guid: Record GUID

        Returns:
            Full URL to record form
        """
        return (f"{self.environment_url}/main.aspx?"
                f"etn={entity_name}&id={record_guid}&pagetype=entityrecord")

    async def save_record(self, page: Page, record: Dict,
                         browser_id: int) -> SaveResult:
        """
        Open and save a single D365 record.

        Args:
            page: Playwright page object
            record: Record dictionary with 'id', 'name', 'entity'
            browser_id: ID of browser performing save

        Returns:
            SaveResult with status and details
        """
        start_time = time.time()
        record_guid = record['id']
        record_name = record.get('name', 'Unnamed')
        entity_name = record['entity']

        try:
            # Build URL
            url = self.build_record_url(entity_name, record_guid)

            logger.debug(f"Browser-{browser_id:02d} | Navigating to {entity_name} record")

            # Navigate to record
            try:
                await page.goto(url, wait_until='networkidle',
                              timeout=self.form_load_timeout)
            except PlaywrightTimeout:
                return SaveResult(
                    status='failed',
                    error_message='Timeout waiting for page to load',
                    duration=time.time() - start_time
                )

            # Check if we got redirected to login (session expired)
            if await self._check_session_expired(page):
                return SaveResult(
                    status='session_expired',
                    error_message='Session expired - re-authentication required',
                    duration=time.time() - start_time
                )

            # Wait for form to fully load
            load_success = await self._wait_for_form_load(page)
            if not load_success:
                screenshot_path = await self._capture_screenshot(
                    page, browser_id, record_guid, "form_load_failed"
                )
                return SaveResult(
                    status='failed',
                    error_message='Form failed to load properly',
                    screenshot_path=screenshot_path,
                    duration=time.time() - start_time
                )

            # Check for blocking errors before save
            blocking_error = await self._check_blocking_errors(page)
            if blocking_error:
                screenshot_path = await self._capture_screenshot(
                    page, browser_id, record_guid, "pre_save_error"
                )
                return SaveResult(
                    status='skipped',
                    error_message=f'Blocking error on form: {blocking_error}',
                    screenshot_path=screenshot_path,
                    duration=time.time() - start_time
                )

            # Perform save
            save_success = await self._perform_save(page)
            if not save_success:
                screenshot_path = await self._capture_screenshot(
                    page, browser_id, record_guid, "save_failed"
                )
                return SaveResult(
                    status='failed',
                    error_message='Failed to trigger save (could not find save button)',
                    screenshot_path=screenshot_path,
                    duration=time.time() - start_time
                )

            # Wait for save to complete
            save_result = await self._wait_for_save_complete(page)

            if save_result['success']:
                # Add delay between saves
                await asyncio.sleep(self.delay_between_saves)

                return SaveResult(
                    status='success',
                    duration=time.time() - start_time
                )
            else:
                # Save failed - capture error
                screenshot_path = await self._capture_screenshot(
                    page, browser_id, record_guid, "save_error"
                )
                return SaveResult(
                    status='failed',
                    error_message=save_result['error'],
                    screenshot_path=screenshot_path,
                    duration=time.time() - start_time
                )

        except Exception as e:
            logger.error(f"Browser-{browser_id:02d} | Unexpected error: {str(e)}")
            screenshot_path = await self._capture_screenshot(
                page, browser_id, record_guid, "exception"
            )
            return SaveResult(
                status='failed',
                error_message=f'Unexpected error: {str(e)}',
                screenshot_path=screenshot_path,
                duration=time.time() - start_time
            )

    async def _check_session_expired(self, page: Page) -> bool:
        """Check if we got redirected to login page."""
        try:
            # Check URL
            if 'login.microsoftonline.com' in page.url:
                return True

            # Check for login form elements
            login_input = await page.query_selector(SELECTORS['login_page'])
            if login_input:
                return True

            return False

        except Exception:
            return False

    async def _wait_for_form_load(self, page: Page) -> bool:
        """Wait for D365 form to fully load."""
        try:
            # Wait for command bar
            await page.wait_for_selector(
                SELECTORS['command_bar'],
                timeout=self.form_load_timeout,
                state='visible'
            )

            # Wait for form container
            await page.wait_for_selector(
                SELECTORS['form_container'],
                timeout=10000,
                state='visible'
            )

            # Wait for loading spinners to disappear
            await page.wait_for_selector(
                SELECTORS['loading_spinner'],
                state='hidden',
                timeout=10000
            )

            # Additional wait for JS initialization
            await asyncio.sleep(2)

            return True

        except PlaywrightTimeout:
            logger.warning("Timeout waiting for form to load")
            return False
        except Exception as e:
            logger.warning(f"Error waiting for form load: {str(e)}")
            return False

    async def _check_blocking_errors(self, page: Page) -> Optional[str]:
        """Check for errors that would prevent save."""
        try:
            # Check for error dialogs
            error_dialog = await page.query_selector(SELECTORS['error_dialog'])
            if error_dialog:
                error_text = await error_dialog.text_content()
                return error_text[:200] if error_text else "Unknown error dialog"

            # Check for validation errors
            validation_error = await page.query_selector(SELECTORS['validation_error'])
            if validation_error:
                error_text = await validation_error.text_content()
                return error_text[:200] if error_text else "Validation error"

            return None

        except Exception:
            return None

    async def _perform_save(self, page: Page) -> bool:
        """Click the save button."""
        try:
            # Try primary save button
            save_btn = await page.query_selector(SELECTORS['save_button_primary'])
            if save_btn:
                await save_btn.click()
                return True

            # Try aria-label save button
            save_btn = await page.query_selector(SELECTORS['save_button_aria'])
            if save_btn:
                await save_btn.click()
                return True

            # Try command bar save button
            save_btn = await page.query_selector(SELECTORS['save_button_command'])
            if save_btn:
                await save_btn.click()
                return True

            # Fallback: keyboard shortcut
            await page.keyboard.press('Control+S')
            await asyncio.sleep(0.5)

            return True

        except Exception as e:
            logger.error(f"Error performing save: {str(e)}")
            return False

    async def _wait_for_save_complete(self, page: Page) -> Dict:
        """
        Wait for save operation to complete.

        Returns:
            Dictionary with 'success' and optional 'error'
        """
        try:
            # Wait for save spinner to appear and disappear
            await asyncio.sleep(1)  # Give it time to appear

            # Wait for spinner to disappear (indicates save processing done)
            try:
                await page.wait_for_selector(
                    SELECTORS['loading_spinner'],
                    state='hidden',
                    timeout=self.save_timeout
                )
            except PlaywrightTimeout:
                return {
                    'success': False,
                    'error': 'Save operation timed out'
                }

            # Check for error notifications
            await asyncio.sleep(1)  # Wait for error to appear if any

            error_notification = await page.query_selector(SELECTORS['error_notification'])
            if error_notification:
                error_text = await error_notification.text_content()
                return {
                    'success': False,
                    'error': error_text[:200] if error_text else 'Unknown save error'
                }

            # Check for validation errors
            validation_error = await page.query_selector(SELECTORS['validation_error'])
            if validation_error:
                error_text = await validation_error.text_content()
                return {
                    'success': False,
                    'error': f'Validation error: {error_text[:200]}'
                }

            # Check for general error dialogs
            error_dialog = await page.query_selector(SELECTORS['error_dialog'])
            if error_dialog:
                error_text = await error_dialog.text_content()
                return {
                    'success': False,
                    'error': error_text[:200] if error_text else 'Error dialog appeared'
                }

            # If no errors detected, assume success
            return {'success': True}

        except Exception as e:
            logger.error(f"Error waiting for save complete: {str(e)}")
            return {
                'success': False,
                'error': f'Error checking save status: {str(e)}'
            }

    async def _capture_screenshot(self, page: Page, browser_id: int,
                                  record_guid: str, suffix: str) -> Optional[str]:
        """Capture screenshot on error."""
        if not self.screenshot_on_error:
            return None

        try:
            timestamp = time.strftime("%Y%m%d_%H%M%S")
            filename = f"browser{browser_id:02d}_{record_guid[:8]}_{suffix}_{timestamp}.png"
            filepath = self.screenshots_dir / filename

            await page.screenshot(path=str(filepath), full_page=True)
            logger.debug(f"Screenshot saved: {filepath}")

            return str(filepath)

        except Exception as e:
            logger.error(f"Failed to capture screenshot: {str(e)}")
            return None

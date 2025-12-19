"""Browser pool manager for parallel automation."""

import asyncio
from typing import List, Optional
from pathlib import Path
from playwright.async_api import async_playwright, Browser, Page, BrowserContext
from utils.logging_config import get_logger

logger = get_logger(__name__)


class BrowserInstance:
    """Represents a single browser instance in the pool."""

    def __init__(self, browser_id: int, page: Page, context: BrowserContext):
        """
        Initialize browser instance.

        Args:
            browser_id: Unique ID for this browser
            page: Playwright Page object
            context: Browser context
        """
        self.id = browser_id
        self.page = page
        self.context = context
        self.is_available = True
        self.current_record = None

    async def close(self):
        """Close this browser instance."""
        try:
            if self.page:
                await self.page.close()
            if self.context:
                await self.context.close()
        except Exception as e:
            logger.error(f"Error closing browser {self.id}: {str(e)}")


class BrowserPool:
    """Manages multiple parallel Playwright browser instances."""

    def __init__(self):
        """Initialize browser pool."""
        self.browsers: List[BrowserInstance] = []
        self.playwright = None
        self._lock = asyncio.Lock()

    async def initialize(self, count: int, headless: bool = False,
                        profile_path: str = "browser_data") -> bool:
        """
        Launch multiple browser instances.

        Args:
            count: Number of browsers to launch
            headless: Whether to run browsers in headless mode
            profile_path: Path to persistent browser profile

        Returns:
            True if successful, False otherwise
        """
        try:
            logger.info(f"Initializing browser pool with {count} browsers")

            # Start playwright
            self.playwright = await async_playwright().start()

            # Launch browsers
            for i in range(count):
                try:
                    # Each browser gets its own context but shares the profile
                    context = await self.playwright.chromium.launch_persistent_context(
                        user_data_dir=str(Path(profile_path)),
                        headless=headless,
                        args=[
                            '--disable-blink-features=AutomationControlled',
                            '--disable-dev-shm-usage',
                            '--no-first-run',
                            '--no-default-browser-check'
                        ],
                        # Each browser in its own viewport
                        viewport={'width': 1280, 'height': 720}
                    )

                    # Create a new page
                    page = await context.new_page()

                    # Create browser instance
                    browser = BrowserInstance(
                        browser_id=i + 1,
                        page=page,
                        context=context
                    )

                    self.browsers.append(browser)
                    logger.info(f"Browser {i + 1} initialized")

                except Exception as e:
                    logger.error(f"Failed to initialize browser {i + 1}: {str(e)}")
                    return False

            logger.info(f"Browser pool initialized with {len(self.browsers)} browsers")
            return True

        except Exception as e:
            logger.error(f"Failed to initialize browser pool: {str(e)}")
            return False

    async def get_available_browser(self) -> Optional[BrowserInstance]:
        """
        Get next available browser from pool.

        Returns:
            BrowserInstance if available, None otherwise
        """
        async with self._lock:
            for browser in self.browsers:
                if browser.is_available:
                    browser.is_available = False
                    return browser

            return None

    async def wait_for_available_browser(self) -> BrowserInstance:
        """
        Wait for a browser to become available.

        Returns:
            BrowserInstance when one becomes available
        """
        while True:
            browser = await self.get_available_browser()
            if browser:
                return browser

            # Wait a bit before checking again
            await asyncio.sleep(0.5)

    async def release_browser(self, browser: BrowserInstance):
        """
        Mark browser as available for next record.

        Args:
            browser: Browser instance to release
        """
        async with self._lock:
            browser.is_available = True
            browser.current_record = None

    async def check_browser_health(self, browser: BrowserInstance) -> bool:
        """
        Check if browser is still responsive.

        Args:
            browser: Browser instance to check

        Returns:
            True if healthy, False otherwise
        """
        try:
            # Try to evaluate simple JavaScript
            result = await browser.page.evaluate("() => true")
            return result is True
        except Exception as e:
            logger.error(f"Browser {browser.id} health check failed: {str(e)}")
            return False

    async def restart_browser(self, browser_id: int) -> bool:
        """
        Restart a specific browser instance.

        Args:
            browser_id: ID of browser to restart

        Returns:
            True if successful, False otherwise
        """
        async with self._lock:
            for i, browser in enumerate(self.browsers):
                if browser.id == browser_id:
                    try:
                        logger.info(f"Restarting browser {browser_id}")

                        # Close old instance
                        await browser.close()

                        # Create new context and page
                        context = await self.playwright.chromium.launch_persistent_context(
                            user_data_dir="browser_data",
                            headless=False,
                            args=['--disable-blink-features=AutomationControlled']
                        )

                        page = await context.new_page()

                        # Create new browser instance
                        new_browser = BrowserInstance(
                            browser_id=browser_id,
                            page=page,
                            context=context
                        )

                        # Replace in pool
                        self.browsers[i] = new_browser

                        logger.info(f"Browser {browser_id} restarted successfully")
                        return True

                    except Exception as e:
                        logger.error(f"Failed to restart browser {browser_id}: {str(e)}")
                        return False

            return False

    async def close_all(self):
        """Gracefully shutdown all browsers."""
        logger.info("Closing all browsers")

        for browser in self.browsers:
            await browser.close()

        if self.playwright:
            await self.playwright.stop()

        self.browsers.clear()
        logger.info("All browsers closed")

    def get_status(self) -> dict:
        """
        Get current status of browser pool.

        Returns:
            Dictionary with pool status
        """
        available = sum(1 for b in self.browsers if b.is_available)
        in_use = len(self.browsers) - available

        return {
            'total_browsers': len(self.browsers),
            'available': available,
            'in_use': in_use,
            'browsers': [
                {
                    'id': b.id,
                    'available': b.is_available,
                    'current_record': b.current_record
                }
                for b in self.browsers
            ]
        }

    def get_active_records(self) -> List[dict]:
        """
        Get list of currently processing records.

        Returns:
            List of records being processed
        """
        active = []
        for browser in self.browsers:
            if not browser.is_available and browser.current_record:
                active.append({
                    'browser_id': browser.id,
                    'record': browser.current_record
                })
        return active

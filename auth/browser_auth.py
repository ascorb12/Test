"""Browser authentication management for D365."""

import asyncio
from pathlib import Path
from typing import Optional
from playwright.async_api import async_playwright, Browser, Page, BrowserContext
from utils.logging_config import get_logger

logger = get_logger(__name__)


class BrowserAuthManager:
    """Manages browser session authentication for D365."""

    def __init__(self, environment_url: str, profile_dir: str = "browser_data"):
        """
        Initialize browser auth manager.

        Args:
            environment_url: D365 environment URL
            profile_dir: Directory to store persistent browser profile
        """
        self.environment_url = environment_url.rstrip('/')
        self.profile_dir = Path(profile_dir)
        self.profile_dir.mkdir(exist_ok=True)

        self.playwright = None
        self.browser: Optional[Browser] = None
        self.context: Optional[BrowserContext] = None

    async def setup_authentication(self, headless: bool = False) -> bool:
        """
        Open browser for user to authenticate manually.

        Args:
            headless: Whether to run browser in headless mode

        Returns:
            True if authentication successful, False otherwise
        """
        try:
            logger.info("Starting browser authentication setup")

            # Start playwright
            self.playwright = await async_playwright().start()

            # Launch browser with persistent context
            self.context = await self.playwright.chromium.launch_persistent_context(
                user_data_dir=str(self.profile_dir),
                headless=headless,
                args=[
                    '--disable-blink-features=AutomationControlled',
                    '--disable-dev-shm-usage'
                ]
            )

            # Open new page
            page = await self.context.new_page()

            # Navigate to D365
            logger.info(f"Navigating to {self.environment_url}")
            await page.goto(self.environment_url, wait_until='networkidle',
                          timeout=60000)

            # Wait for user to login
            logger.info("Waiting for user to complete login (checking for D365 navbar)...")

            # Wait for D365 to be loaded (look for common D365 elements)
            try:
                # Wait for either the navbar or command bar (indicators of successful login)
                await page.wait_for_selector(
                    'div[data-id="navbar-container"], [role="navigation"]',
                    timeout=300000  # 5 minutes for user to login
                )

                logger.info("Login successful - D365 UI detected")

                # Verify we're actually logged in by checking URL
                current_url = page.url
                if 'login.microsoftonline.com' in current_url:
                    logger.error("Still on login page")
                    return False

                # Close the page but keep context
                await page.close()

                return True

            except Exception as e:
                logger.error(f"Login verification failed: {str(e)}")
                return False

        except Exception as e:
            logger.error(f"Browser authentication setup failed: {str(e)}")
            return False

        finally:
            # Close browser after setup
            if self.context:
                await self.context.close()
            if self.playwright:
                await self.playwright.stop()

            self.context = None
            self.playwright = None

    async def verify_session(self) -> bool:
        """
        Verify that stored browser session is still valid.

        Returns:
            True if session is valid, False otherwise
        """
        try:
            logger.info("Verifying browser session")

            # Start playwright
            self.playwright = await async_playwright().start()

            # Launch browser with persistent context
            self.context = await self.playwright.chromium.launch_persistent_context(
                user_data_dir=str(self.profile_dir),
                headless=True,
                args=[
                    '--disable-blink-features=AutomationControlled',
                    '--disable-dev-shm-usage'
                ]
            )

            # Open new page
            page = await self.context.new_page()

            # Navigate to D365
            await page.goto(self.environment_url, wait_until='networkidle',
                          timeout=60000)

            # Check if we're logged in
            current_url = page.url

            # If redirected to login, session is invalid
            if 'login.microsoftonline.com' in current_url:
                logger.warning("Session expired - redirected to login")
                await page.close()
                return False

            # Try to find D365 UI elements
            navbar = await page.query_selector('div[data-id="navbar-container"]')
            if navbar:
                logger.info("Session verified - user is logged in")
                await page.close()
                return True

            logger.warning("Could not verify D365 UI elements")
            await page.close()
            return False

        except Exception as e:
            logger.error(f"Session verification failed: {str(e)}")
            return False

        finally:
            if self.context:
                await self.context.close()
            if self.playwright:
                await self.playwright.stop()

            self.context = None
            self.playwright = None

    def get_profile_path(self) -> Path:
        """Get path to browser profile directory."""
        return self.profile_dir

    def session_exists(self) -> bool:
        """
        Check if browser session data exists.

        Returns:
            True if profile directory has data, False otherwise
        """
        if not self.profile_dir.exists():
            return False

        # Check if directory has any files
        return any(self.profile_dir.iterdir())


# Convenience function for Streamlit
async def setup_browser_login(environment_url: str) -> bool:
    """
    Setup browser authentication (convenience function).

    Args:
        environment_url: D365 environment URL

    Returns:
        True if successful, False otherwise
    """
    manager = BrowserAuthManager(environment_url)
    return await manager.setup_authentication(headless=False)


async def verify_browser_session(environment_url: str) -> bool:
    """
    Verify browser session is valid (convenience function).

    Args:
        environment_url: D365 environment URL

    Returns:
        True if valid, False otherwise
    """
    manager = BrowserAuthManager(environment_url)
    return await manager.verify_session()

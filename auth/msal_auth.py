"""MSAL authentication for Dataverse Web API."""

import msal
from typing import Optional, Dict
from utils.logging_config import get_logger

logger = get_logger(__name__)


class DataverseAuthenticator:
    """Handles OAuth authentication for Dataverse Web API using MSAL."""

    def __init__(self, tenant_id: str, client_id: str, client_secret: str,
                 environment_url: str):
        """
        Initialize authenticator.

        Args:
            tenant_id: Azure AD Tenant ID
            client_id: Azure AD Application (client) ID
            client_secret: Client secret for the app
            environment_url: D365 environment URL (e.g., https://org.crm.dynamics.com)
        """
        self.tenant_id = tenant_id
        self.client_id = client_id
        self.client_secret = client_secret
        self.environment_url = environment_url.rstrip('/')

        # MSAL authority
        self.authority = f"https://login.microsoftonline.com/{tenant_id}"

        # Dataverse scope
        self.scope = [f"{self.environment_url}/.default"]

        # Create MSAL confidential client
        self.app = msal.ConfidentialClientApplication(
            client_id=self.client_id,
            client_credential=self.client_secret,
            authority=self.authority
        )

        self._access_token: Optional[str] = None

    def get_access_token(self) -> str:
        """
        Get a valid access token, refreshing if necessary.

        Returns:
            Access token string

        Raises:
            Exception: If authentication fails
        """
        # Try to get token from cache first
        result = self.app.acquire_token_silent(self.scope, account=None)

        if not result:
            logger.info("No token in cache, acquiring new token")
            result = self.app.acquire_token_for_client(scopes=self.scope)

        if "access_token" in result:
            self._access_token = result["access_token"]
            logger.debug("Access token acquired successfully")
            return self._access_token
        else:
            error = result.get("error", "Unknown error")
            error_description = result.get("error_description", "No description")
            logger.error(f"Authentication failed: {error} - {error_description}")
            raise Exception(f"Authentication failed: {error} - {error_description}")

    def get_auth_headers(self) -> Dict[str, str]:
        """
        Get headers with authorization token for API requests.

        Returns:
            Dictionary with Authorization header
        """
        token = self.get_access_token()
        return {
            "Authorization": f"Bearer {token}",
            "OData-MaxVersion": "4.0",
            "OData-Version": "4.0",
            "Accept": "application/json",
            "Content-Type": "application/json; charset=utf-8"
        }

    def test_connection(self) -> Dict:
        """
        Test connection to Dataverse by getting WhoAmI.

        Returns:
            Dictionary with user info

        Raises:
            Exception: If connection test fails
        """
        import requests

        try:
            headers = self.get_auth_headers()
            url = f"{self.environment_url}/api/data/v9.2/WhoAmI"

            response = requests.get(url, headers=headers)
            response.raise_for_status()

            logger.info("Connection test successful")
            return response.json()

        except requests.exceptions.RequestException as e:
            logger.error(f"Connection test failed: {str(e)}")
            raise Exception(f"Connection test failed: {str(e)}")

    def get_organization_info(self) -> Dict:
        """
        Get organization information.

        Returns:
            Dictionary with org details
        """
        import requests

        try:
            headers = self.get_auth_headers()
            url = f"{self.environment_url}/api/data/v9.2/organizations"

            response = requests.get(url, headers=headers)
            response.raise_for_status()

            orgs = response.json().get('value', [])
            if orgs:
                return orgs[0]
            return {}

        except requests.exceptions.RequestException as e:
            logger.error(f"Failed to get organization info: {str(e)}")
            return {}

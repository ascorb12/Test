"""Dataverse Web API client."""

import aiohttp
import asyncio
from typing import List, Dict, Optional
from urllib.parse import quote
from auth.msal_auth import DataverseAuthenticator
from utils.logging_config import get_logger

logger = get_logger(__name__)


class DataverseClient:
    """Client for interacting with Dataverse Web API."""

    def __init__(self, authenticator: DataverseAuthenticator):
        """
        Initialize Dataverse client.

        Args:
            authenticator: DataverseAuthenticator instance
        """
        self.auth = authenticator
        self.base_url = f"{authenticator.environment_url}/api/data/v9.2"

    async def _make_request(self, method: str, url: str,
                           params: Dict = None, json_data: Dict = None) -> Dict:
        """
        Make async HTTP request to Dataverse API.

        Args:
            method: HTTP method (GET, POST, etc.)
            url: Full URL to request
            params: Query parameters
            json_data: JSON body for POST/PATCH

        Returns:
            Response JSON

        Raises:
            Exception: If request fails
        """
        headers = self.auth.get_auth_headers()

        async with aiohttp.ClientSession() as session:
            try:
                async with session.request(
                    method=method,
                    url=url,
                    headers=headers,
                    params=params,
                    json=json_data,
                    timeout=aiohttp.ClientTimeout(total=30)
                ) as response:
                    if response.status == 429:
                        # Throttling detected
                        logger.warning("API throttling detected (429)")
                        raise Exception("API_THROTTLING")

                    response.raise_for_status()

                    # Some requests don't return content
                    if response.status == 204:
                        return {}

                    return await response.json()

            except aiohttp.ClientError as e:
                logger.error(f"API request failed: {str(e)}")
                raise

    async def get_entities(self) -> List[Dict]:
        """
        Get list of all entities in the environment.

        Returns:
            List of entity metadata dictionaries
        """
        url = f"{self.base_url}/EntityDefinitions"
        params = {
            "$select": "LogicalName,DisplayName,PrimaryIdAttribute,PrimaryNameAttribute,IsCustomEntity,ObjectTypeCode",
            "$filter": "IsValidForAdvancedFind eq true"
        }

        try:
            result = await self._make_request("GET", url, params=params)
            entities = result.get('value', [])

            # Format for easier use
            formatted = []
            for entity in entities:
                display_name = entity.get('DisplayName', {}).get('UserLocalizedLabel', {}).get('Label', '')
                logical_name = entity.get('LogicalName', '')

                formatted.append({
                    'logical_name': logical_name,
                    'display_name': display_name or logical_name,
                    'primary_id': entity.get('PrimaryIdAttribute', ''),
                    'primary_name': entity.get('PrimaryNameAttribute', ''),
                    'is_custom': entity.get('IsCustomEntity', False),
                    'object_type_code': entity.get('ObjectTypeCode', 0)
                })

            # Sort by display name
            formatted.sort(key=lambda x: x['display_name'])

            logger.info(f"Retrieved {len(formatted)} entities")
            return formatted

        except Exception as e:
            logger.error(f"Failed to get entities: {str(e)}")
            raise

    async def get_record_count(self, entity_name: str,
                              fetch_xml: str = None) -> int:
        """
        Get count of records in an entity.

        Args:
            entity_name: Logical name of entity
            fetch_xml: Optional FetchXML filter

        Returns:
            Count of records
        """
        try:
            if fetch_xml:
                # Use FetchXML with count
                url = f"{self.base_url}/{entity_name}"
                params = {
                    "fetchXml": fetch_xml,
                    "$count": "true"
                }
            else:
                # Simple count
                url = f"{self.base_url}/{entity_name}/$count"
                params = {}

            result = await self._make_request("GET", url, params=params)

            # Handle different response formats
            if isinstance(result, dict):
                return result.get('@odata.count', 0)
            elif isinstance(result, int):
                return result
            else:
                return 0

        except Exception as e:
            logger.error(f"Failed to get record count for {entity_name}: {str(e)}")
            return 0

    async def get_records(self, entity_name: str, primary_id: str,
                         primary_name: str, fetch_xml: str = None,
                         max_records: int = None) -> List[Dict]:
        """
        Get records from an entity.

        Args:
            entity_name: Logical name of entity
            primary_id: Primary ID attribute name
            primary_name: Primary name attribute name
            fetch_xml: Optional FetchXML filter
            max_records: Maximum number of records to fetch

        Returns:
            List of records with id and name
        """
        records = []

        try:
            if fetch_xml:
                # Use FetchXML
                url = f"{self.base_url}/{entity_name}"
                params = {"fetchXml": fetch_xml}

                result = await self._make_request("GET", url, params=params)
                raw_records = result.get('value', [])

            else:
                # Use OData query
                url = f"{self.base_url}/{entity_name}"
                params = {
                    "$select": f"{primary_id},{primary_name}",
                    "$top": max_records if max_records else 5000
                }

                result = await self._make_request("GET", url, params=params)
                raw_records = result.get('value', [])

                # Handle pagination for large datasets
                next_link = result.get('@odata.nextLink')
                while next_link and (not max_records or len(raw_records) < max_records):
                    result = await self._make_request("GET", next_link)
                    raw_records.extend(result.get('value', []))
                    next_link = result.get('@odata.nextLink')

                    if max_records and len(raw_records) >= max_records:
                        raw_records = raw_records[:max_records]
                        break

            # Format records
            for record in raw_records:
                records.append({
                    'id': record.get(primary_id, ''),
                    'name': record.get(primary_name, 'Unnamed'),
                    'entity': entity_name
                })

            logger.info(f"Retrieved {len(records)} records from {entity_name}")
            return records

        except Exception as e:
            logger.error(f"Failed to get records from {entity_name}: {str(e)}")
            raise

    async def get_saved_views(self, entity_type_code: int) -> List[Dict]:
        """
        Get saved views (savedqueries) for an entity.

        Args:
            entity_type_code: ObjectTypeCode of the entity

        Returns:
            List of saved views
        """
        try:
            url = f"{self.base_url}/savedqueries"
            params = {
                "$select": "name,savedqueryid,fetchxml",
                "$filter": f"returnedtypecode eq {entity_type_code} and querytype eq 0",
                "$orderby": "name"
            }

            result = await self._make_request("GET", url, params=params)
            views = result.get('value', [])

            formatted = []
            for view in views:
                formatted.append({
                    'id': view.get('savedqueryid', ''),
                    'name': view.get('name', ''),
                    'fetchxml': view.get('fetchxml', '')
                })

            logger.info(f"Retrieved {len(formatted)} saved views")
            return formatted

        except Exception as e:
            logger.error(f"Failed to get saved views: {str(e)}")
            return []

    async def get_entity_attributes(self, entity_name: str) -> List[Dict]:
        """
        Get attributes/fields for an entity.

        Args:
            entity_name: Logical name of entity

        Returns:
            List of attribute metadata
        """
        try:
            url = f"{self.base_url}/EntityDefinitions(LogicalName='{entity_name}')/Attributes"
            params = {
                "$select": "LogicalName,DisplayName,AttributeType"
            }

            result = await self._make_request("GET", url, params=params)
            attributes = result.get('value', [])

            formatted = []
            for attr in attributes:
                display_name = attr.get('DisplayName', {}).get('UserLocalizedLabel', {}).get('Label', '')
                logical_name = attr.get('LogicalName', '')

                formatted.append({
                    'logical_name': logical_name,
                    'display_name': display_name or logical_name,
                    'type': attr.get('AttributeType', '')
                })

            formatted.sort(key=lambda x: x['display_name'])

            logger.info(f"Retrieved {len(formatted)} attributes for {entity_name}")
            return formatted

        except Exception as e:
            logger.error(f"Failed to get attributes for {entity_name}: {str(e)}")
            return []

    def build_fetchxml_filter(self, entity_name: str, primary_id: str,
                             filters: Dict) -> str:
        """
        Build FetchXML query from filter criteria.

        Args:
            entity_name: Entity logical name
            primary_id: Primary ID attribute
            filters: Dictionary of filter criteria

        Returns:
            FetchXML string
        """
        # Start FetchXML
        fetchxml = f'<fetch><entity name="{entity_name}">'

        # Add attribute selection
        fetchxml += f'<attribute name="{primary_id}"/>'
        if filters.get('primary_name'):
            fetchxml += f'<attribute name="{filters["primary_name"]}"/>'

        # Add filters
        if any([filters.get('date_field'), filters.get('field_filter')]):
            fetchxml += '<filter type="and">'

            # Date filter
            if filters.get('date_field'):
                date_field = filters['date_field']
                if filters.get('date_from'):
                    fetchxml += f'<condition attribute="{date_field}" operator="ge" value="{filters["date_from"]}" />'
                if filters.get('date_to'):
                    fetchxml += f'<condition attribute="{date_field}" operator="le" value="{filters["date_to"]}" />'

            # Field filter
            if filters.get('field_filter'):
                field = filters['field_filter'].get('field')
                operator = filters['field_filter'].get('operator', 'eq')
                value = filters['field_filter'].get('value', '')

                if operator in ['null', 'not-null']:
                    fetchxml += f'<condition attribute="{field}" operator="{operator}" />'
                else:
                    fetchxml += f'<condition attribute="{field}" operator="{operator}" value="{value}" />'

            fetchxml += '</filter>'

        fetchxml += '</entity></fetch>'

        return fetchxml

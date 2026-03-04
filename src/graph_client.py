"""Microsoft Graph API client for email monitoring."""

import os
import asyncio
from datetime import datetime, timedelta
from typing import Optional, AsyncIterator
import json

from azure.identity import ClientSecretCredential, DeviceCodeCredential
from msgraph import GraphServiceClient
from msgraph.generated.users.item.messages.messages_request_builder import MessagesRequestBuilder
from msgraph.generated.models.message import Message


class GraphEmailClient:
    """
    Client for monitoring M365 inbox via Microsoft Graph API.
    
    Watches for Acme Power outage report emails and retrieves their content
    for processing by the agent.
    """
    
    # Email filter patterns for Acme Power outage reports
    DEFAULT_SUBJECT_PATTERNS = [
        "Daily Outage Report",
        "Acme Power Outage",
        "DSO Incident Report",
    ]
    
    DEFAULT_SENDER_DOMAINS = [
        "acmepower.org",
        "psegliny.com",
    ]
    
    def __init__(
        self,
        client_id: Optional[str] = None,
        tenant_id: Optional[str] = None,
        client_secret: Optional[str] = None,
        user_email: Optional[str] = None,
    ):
        """
        Initialize the Graph API client.
        
        Args:
            client_id: Azure AD app client ID
            tenant_id: Azure AD tenant ID
            client_secret: Azure AD app client secret (for app-only auth)
            user_email: User email to monitor (for delegated auth)
        """
        self.client_id = client_id or os.getenv("AZURE_CLIENT_ID")
        self.tenant_id = tenant_id or os.getenv("AZURE_TENANT_ID")
        self.client_secret = client_secret or os.getenv("AZURE_CLIENT_SECRET")
        self.user_email = user_email or os.getenv("GRAPH_USER_EMAIL", "me")
        
        self._client: Optional[GraphServiceClient] = None
        self._processed_ids: set[str] = set()
        
        # Load processed IDs from file to persist across restarts
        self._processed_ids_file = os.path.join(
            os.path.dirname(__file__), "..", "data", "processed_emails.json"
        )
        self._load_processed_ids()
    
    def _load_processed_ids(self):
        """Load previously processed email IDs."""
        try:
            if os.path.exists(self._processed_ids_file):
                with open(self._processed_ids_file, "r") as f:
                    data = json.load(f)
                    self._processed_ids = set(data.get("processed_ids", []))
        except (json.JSONDecodeError, FileNotFoundError):
            self._processed_ids = set()
    
    def _save_processed_ids(self):
        """Save processed email IDs to file."""
        os.makedirs(os.path.dirname(self._processed_ids_file), exist_ok=True)
        with open(self._processed_ids_file, "w") as f:
            json.dump({"processed_ids": list(self._processed_ids)}, f)
    
    async def connect(self) -> bool:
        """
        Establish connection to Microsoft Graph API.
        
        Returns:
            True if connection successful
        """
        if not self.client_id or not self.tenant_id:
            raise ValueError(
                "AZURE_CLIENT_ID and AZURE_TENANT_ID must be set. "
                "See README.md for Azure AD app registration instructions."
            )
        
        try:
            if self.client_secret:
                # App-only authentication (daemon/service)
                credential = ClientSecretCredential(
                    tenant_id=self.tenant_id,
                    client_id=self.client_id,
                    client_secret=self.client_secret,
                )
            else:
                # Delegated authentication (interactive)
                credential = DeviceCodeCredential(
                    tenant_id=self.tenant_id,
                    client_id=self.client_id,
                )
            
            self._client = GraphServiceClient(
                credentials=credential,
                scopes=["https://graph.microsoft.com/.default"]
            )
            
            # Test connection
            if self.user_email == "me":
                await self._client.me.get()
            
            print(f"✅ Connected to Microsoft Graph API")
            return True
            
        except Exception as e:
            print(f"❌ Failed to connect to Graph API: {e}")
            return False
    
    async def get_outage_emails(
        self,
        since: Optional[datetime] = None,
        subject_patterns: Optional[list[str]] = None,
        sender_domains: Optional[list[str]] = None,
        limit: int = 50,
    ) -> list[dict]:
        """
        Retrieve outage report emails from inbox.
        
        Args:
            since: Only get emails received after this datetime
            subject_patterns: Subject line patterns to match
            sender_domains: Sender domain patterns to match
            limit: Maximum number of emails to retrieve
            
        Returns:
            List of email dictionaries with id, subject, body, received_time
        """
        if not self._client:
            await self.connect()
        
        subject_patterns = subject_patterns or self.DEFAULT_SUBJECT_PATTERNS
        sender_domains = sender_domains or self.DEFAULT_SENDER_DOMAINS
        
        # Build OData filter
        filters = []
        
        # Date filter
        if since:
            since_str = since.strftime("%Y-%m-%dT%H:%M:%SZ")
            filters.append(f"receivedDateTime ge {since_str}")
        
        # Subject filter (OR conditions)
        subject_filters = [f"contains(subject, '{p}')" for p in subject_patterns]
        if subject_filters:
            filters.append(f"({' or '.join(subject_filters)})")
        
        filter_str = " and ".join(filters) if filters else None
        
        # Build request
        query_params = MessagesRequestBuilder.MessagesRequestBuilderGetQueryParameters(
            filter=filter_str,
            top=limit,
            orderby=["receivedDateTime desc"],
            select=["id", "subject", "body", "from", "receivedDateTime", "hasAttachments"],
        )
        
        request_config = MessagesRequestBuilder.MessagesRequestBuilderGetRequestConfiguration(
            query_parameters=query_params
        )
        
        try:
            # Get messages
            if self.user_email == "me":
                messages = await self._client.me.messages.get(request_configuration=request_config)
            else:
                messages = await self._client.users.by_user_id(self.user_email).messages.get(
                    request_configuration=request_config
                )
            
            # Filter by sender domain and exclude already processed
            results = []
            for msg in messages.value or []:
                # Skip if already processed
                if msg.id in self._processed_ids:
                    continue
                
                # Check sender domain
                sender_email = msg.from_.email_address.address if msg.from_ else ""
                sender_domain = sender_email.split("@")[-1].lower() if "@" in sender_email else ""
                
                if sender_domains and not any(d.lower() in sender_domain for d in sender_domains):
                    continue
                
                results.append({
                    "id": msg.id,
                    "subject": msg.subject,
                    "body_html": msg.body.content if msg.body else "",
                    "body_type": msg.body.content_type if msg.body else "text",
                    "sender": sender_email,
                    "received_time": msg.received_date_time,
                    "has_attachments": msg.has_attachments,
                })
            
            return results
            
        except Exception as e:
            print(f"❌ Error fetching emails: {e}")
            return []
    
    async def mark_as_processed(self, email_id: str):
        """
        Mark an email as processed to avoid reprocessing.
        
        Args:
            email_id: The email ID to mark
        """
        self._processed_ids.add(email_id)
        self._save_processed_ids()
    
    async def get_email_attachments(self, email_id: str) -> list[dict]:
        """
        Get attachments from an email (for Excel-based reports).
        
        Args:
            email_id: The email ID
            
        Returns:
            List of attachment dictionaries with name, content_type, content_bytes
        """
        if not self._client:
            await self.connect()
        
        try:
            if self.user_email == "me":
                attachments = await self._client.me.messages.by_message_id(email_id).attachments.get()
            else:
                attachments = await self._client.users.by_user_id(self.user_email).messages.by_message_id(
                    email_id
                ).attachments.get()
            
            results = []
            for att in attachments.value or []:
                results.append({
                    "id": att.id,
                    "name": att.name,
                    "content_type": att.content_type,
                    "size": att.size,
                    "content_bytes": getattr(att, "content_bytes", None),
                })
            
            return results
            
        except Exception as e:
            print(f"❌ Error fetching attachments: {e}")
            return []
    
    async def watch_inbox(
        self,
        callback,
        poll_interval: int = 60,
        since: Optional[datetime] = None,
    ):
        """
        Continuously watch inbox for new outage emails.
        
        Args:
            callback: Async function to call with each new email
            poll_interval: Seconds between inbox checks
            since: Start watching from this datetime (default: now)
        """
        last_check = since or datetime.utcnow()
        
        print(f"👁️ Watching inbox for outage reports (polling every {poll_interval}s)")
        
        while True:
            try:
                emails = await self.get_outage_emails(since=last_check)
                
                for email in emails:
                    print(f"📧 New outage email: {email['subject']}")
                    await callback(email)
                    await self.mark_as_processed(email["id"])
                
                last_check = datetime.utcnow()
                
            except Exception as e:
                print(f"⚠️ Error during inbox watch: {e}")
            
            await asyncio.sleep(poll_interval)


# Standalone testing
async def _test_client():
    """Test the Graph client (requires credentials)."""
    client = GraphEmailClient()
    
    if await client.connect():
        # Get recent emails
        emails = await client.get_outage_emails(
            since=datetime.utcnow() - timedelta(days=7),
            limit=10
        )
        
        print(f"\nFound {len(emails)} matching emails:")
        for email in emails:
            print(f"  - {email['subject']} ({email['received_time']})")


if __name__ == "__main__":
    asyncio.run(_test_client())

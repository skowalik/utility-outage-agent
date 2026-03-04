#!/usr/bin/env python
"""
Utility Outage Agent - Production Inbox Monitor

This script continuously monitors the shared mailbox for new outage report emails,
processes PDF attachments through Document Intelligence, runs multi-agent analysis,
and sends alerts to Teams.

Production Usage:
    python monitor.py                    # Run continuously
    python monitor.py --once             # Process once and exit
    python monitor.py --interval 300     # Check every 5 minutes

Environment Variables Required:
    AZURE_CLIENT_ID          - Azure AD app client ID
    AZURE_TENANT_ID          - Azure AD tenant ID  
    AZURE_CLIENT_SECRET      - Azure AD app client secret
    GRAPH_USER_EMAIL         - Mailbox to monitor
    TEAMS_WEBHOOK_URL        - (Optional) Teams webhook for alerts
"""

import asyncio
import argparse
import os
import sys
import json
import base64
import signal
from datetime import datetime, timedelta
from typing import Optional
import httpx
from dotenv import load_dotenv

load_dotenv()

# Import our modules
from src.pdf_parser import PDFParser
from src.email_parser import parse_csv_file, parse_html_table
from src.triage_analyzer import TriageAnalyzer
from src.capital_projects import CapitalProjectsAnalyzer
from src.teams_notifier import TeamsNotifier
from src.models import OutageIncident


class ProductionMonitor:
    """
    Production-grade inbox monitor for Acme Power outage reports.
    
    Features:
    - Continuous polling with configurable interval
    - Processes PDF, CSV, and HTML email formats
    - Tracks processed emails to avoid duplicates
    - Sends Teams alerts for priority circuits
    - Graceful shutdown handling
    - Error recovery and logging
    """
    
    def __init__(
        self,
        check_interval: int = 300,  # 5 minutes default
        lookback_hours: int = 24,
    ):
        """
        Initialize the production monitor.
        
        Args:
            check_interval: Seconds between inbox checks
            lookback_hours: How far back to look for emails on startup
        """
        self.check_interval = check_interval
        self.lookback_hours = lookback_hours
        
        # Azure credentials
        self.client_id = os.getenv("AZURE_CLIENT_ID")
        self.tenant_id = os.getenv("AZURE_TENANT_ID")
        self.client_secret = os.getenv("AZURE_CLIENT_SECRET")
        self.mailbox = os.getenv("GRAPH_USER_EMAIL")
        
        # Validate configuration
        if not all([self.client_id, self.tenant_id, self.client_secret, self.mailbox]):
            raise ValueError("Missing required Azure credentials in environment")
        
        # Initialize components
        self.pdf_parser = PDFParser()
        self.triage = TriageAnalyzer()
        self.capital = CapitalProjectsAnalyzer()
        self.teams = TeamsNotifier() if os.getenv("TEAMS_WEBHOOK_URL") else None
        
        # State tracking
        self.processed_ids: set[str] = set()
        self.processed_ids_file = "data/processed_emails.json"
        self._load_processed_ids()
        
        # Shutdown flag
        self._shutdown = False
        
    def _load_processed_ids(self):
        """Load previously processed email IDs from disk."""
        try:
            if os.path.exists(self.processed_ids_file):
                with open(self.processed_ids_file, "r") as f:
                    data = json.load(f)
                    self.processed_ids = set(data.get("processed_ids", []))
                    print(f"📂 Loaded {len(self.processed_ids)} previously processed email IDs")
        except Exception as e:
            print(f"⚠️  Could not load processed IDs: {e}")
            self.processed_ids = set()
    
    def _save_processed_ids(self):
        """Save processed email IDs to disk."""
        try:
            os.makedirs(os.path.dirname(self.processed_ids_file), exist_ok=True)
            with open(self.processed_ids_file, "w") as f:
                json.dump({
                    "processed_ids": list(self.processed_ids),
                    "last_updated": datetime.now().isoformat()
                }, f, indent=2)
        except Exception as e:
            print(f"⚠️  Could not save processed IDs: {e}")
    
    async def _get_access_token(self, client: httpx.AsyncClient) -> str:
        """Get OAuth2 access token for Graph API."""
        response = await client.post(
            f"https://login.microsoftonline.com/{self.tenant_id}/oauth2/v2.0/token",
            data={
                "client_id": self.client_id,
                "client_secret": self.client_secret,
                "scope": "https://graph.microsoft.com/.default",
                "grant_type": "client_credentials"
            }
        )
        response.raise_for_status()
        return response.json()["access_token"]
    
    async def _get_new_emails(
        self,
        client: httpx.AsyncClient,
        token: str,
        since: Optional[datetime] = None
    ) -> list[dict]:
        """
        Fetch new outage report emails from the mailbox.
        
        Args:
            client: HTTP client
            token: Access token
            since: Only get emails received after this time
            
        Returns:
            List of email objects with attachments
        """
        headers = {"Authorization": f"Bearer {token}"}
        
        # Build filter for outage reports
        filters = [
            "isRead eq false",  # Only unread emails
        ]
        
        if since:
            since_str = since.strftime("%Y-%m-%dT%H:%M:%SZ")
            filters.append(f"receivedDateTime ge {since_str}")
        
        # Search for outage-related subjects
        subject_keywords = ["outage", "incident", "daily report", "dso"]
        
        params = {
            "$filter": " and ".join(filters),
            "$select": "id,subject,from,receivedDateTime,hasAttachments,body",
            "$orderby": "receivedDateTime desc",
            "$top": "50"
        }
        
        response = await client.get(
            f"https://graph.microsoft.com/v1.0/users/{self.mailbox}/messages",
            headers=headers,
            params=params
        )
        response.raise_for_status()
        
        emails = []
        for msg in response.json().get("value", []):
            # Skip already processed
            if msg["id"] in self.processed_ids:
                continue
            
            # Check if subject matches outage patterns
            subject = msg.get("subject", "").lower()
            if any(kw in subject for kw in subject_keywords):
                # Get attachments if present
                if msg.get("hasAttachments"):
                    att_response = await client.get(
                        f"https://graph.microsoft.com/v1.0/users/{self.mailbox}/messages/{msg['id']}/attachments",
                        headers=headers
                    )
                    msg["attachments"] = att_response.json().get("value", [])
                else:
                    msg["attachments"] = []
                
                emails.append(msg)
        
        return emails
    
    async def _mark_as_read(self, client: httpx.AsyncClient, token: str, email_id: str):
        """Mark an email as read."""
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json"
        }
        await client.patch(
            f"https://graph.microsoft.com/v1.0/users/{self.mailbox}/messages/{email_id}",
            headers=headers,
            json={"isRead": True}
        )
    
    def _extract_incidents_from_email(self, email: dict) -> list[OutageIncident]:
        """
        Extract outage incidents from an email.
        
        Supports:
        - PDF attachments (via Document Intelligence)
        - CSV attachments
        - HTML tables in email body
        """
        incidents = []
        
        # Try PDF attachments first
        for att in email.get("attachments", []):
            name = att.get("name", "").lower()
            content_type = att.get("contentType", "").lower()
            
            if name.endswith(".pdf") or "pdf" in content_type:
                try:
                    pdf_bytes = base64.b64decode(att.get("contentBytes", ""))
                    pdf_incidents = self.pdf_parser.parse_pdf_bytes(pdf_bytes)
                    incidents.extend(pdf_incidents)
                    print(f"   📄 Extracted {len(pdf_incidents)} incidents from PDF: {att.get('name')}")
                except Exception as e:
                    print(f"   ⚠️  Failed to parse PDF {att.get('name')}: {e}")
            
            elif name.endswith(".csv") or "csv" in content_type:
                try:
                    csv_content = base64.b64decode(att.get("contentBytes", "")).decode("utf-8")
                    # Save temp file and parse
                    temp_path = f"data/temp_{att.get('name')}"
                    with open(temp_path, "w") as f:
                        f.write(csv_content)
                    csv_incidents = parse_csv_file(temp_path)
                    incidents.extend(csv_incidents)
                    os.remove(temp_path)
                    print(f"   📊 Extracted {len(csv_incidents)} incidents from CSV: {att.get('name')}")
                except Exception as e:
                    print(f"   ⚠️  Failed to parse CSV {att.get('name')}: {e}")
        
        # Try HTML body if no attachments worked
        if not incidents:
            body = email.get("body", {}).get("content", "")
            if "<table" in body.lower():
                try:
                    html_incidents = parse_html_table(body)
                    incidents.extend(html_incidents)
                    print(f"   📧 Extracted {len(html_incidents)} incidents from email body")
                except Exception as e:
                    print(f"   ⚠️  Failed to parse HTML body: {e}")
        
        return incidents
    
    async def _process_email(self, email: dict, client: httpx.AsyncClient, token: str):
        """
        Process a single outage report email.
        
        1. Extract incidents from attachments/body
        2. Run triage analysis
        3. Run capital projects analysis
        4. Send Teams alerts if configured
        5. Mark email as read
        """
        email_id = email["id"]
        subject = email.get("subject", "No Subject")
        received = email.get("receivedDateTime", "")[:19]
        
        print(f"\n{'='*60}")
        print(f"📧 Processing: {subject}")
        print(f"   Received: {received}")
        print(f"   From: {email.get('from', {}).get('emailAddress', {}).get('address', 'Unknown')}")
        
        # Extract incidents
        incidents = self._extract_incidents_from_email(email)
        
        if not incidents:
            print("   ℹ️  No incidents found in this email")
            self.processed_ids.add(email_id)
            await self._mark_as_read(client, token, email_id)
            return
        
        print(f"\n🎯 Running Triage Analysis on {len(incidents)} incidents...")
        
        # Run triage
        analysis = self.triage.analyze_daily_report(incidents)
        print(f"   Circuits affected: {analysis.circuits_affected}")
        print(f"   Priority circuits: {len(analysis.circuits_needing_attention)}")
        print(f"   Top priorities: {', '.join(analysis.top_priority_circuits[:3])}")
        
        # Run capital projects analysis
        print(f"\n💰 Checking Capital Projects...")
        invested_failing = []
        for circuit in analysis.circuits_needing_attention:
            enhanced = self.capital.enhance_circuit_analysis(circuit)
            if enhanced.invested_but_failing:
                invested_failing.append(enhanced)
                print(f"   ⚠️  {circuit.circuit_id}: ${enhanced.investment_analysis.total_investment:,.0f} invested, still failing")
        
        # Generate summary
        print(f"\n📋 Summary:")
        print(f"   • {analysis.total_incidents} incidents processed")
        print(f"   • {len(analysis.circuits_needing_attention)} priority circuits identified")
        print(f"   • {len(invested_failing)} 'invested but failing' alerts")
        
        # Send Teams notification if configured
        if self.teams and (len(analysis.circuits_needing_attention) > 0 or len(invested_failing) > 0):
            print(f"\n📱 Sending Teams notification...")
            try:
                # Build a simple notification
                from src.coordinator import CoordinatedAnalysis
                coord_analysis = CoordinatedAnalysis(
                    report_date=datetime.now(),
                    triage_result=analysis,
                    enhanced_circuits=[self.capital.enhance_circuit_analysis(c) for c in analysis.circuits_needing_attention[:5]],
                    invested_but_failing=invested_failing,
                    executive_summary=f"Processed {analysis.total_incidents} incidents. {len(invested_failing)} investment concerns.",
                    key_findings=[f"Top priority: {', '.join(analysis.top_priority_circuits[:3])}"],
                    investment_insights=[f"{len(invested_failing)} circuits with investment concerns"]
                )
                await self.teams.send_daily_summary(coord_analysis)
                print("   ✅ Teams notification sent")
            except Exception as e:
                print(f"   ⚠️  Teams notification failed: {e}")
        
        # Mark as processed
        self.processed_ids.add(email_id)
        await self._mark_as_read(client, token, email_id)
        self._save_processed_ids()
        
        print(f"\n✅ Email processed successfully")
    
    async def run_once(self):
        """Check inbox once and process any new emails."""
        print("\n" + "="*60)
        print("🔍 Utility Outage Agent - Checking Inbox")
        print("="*60)
        print(f"📬 Mailbox: {self.mailbox}")
        print(f"⏰ Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        
        async with httpx.AsyncClient(timeout=60.0) as client:
            # Get token
            token = await self._get_access_token(client)
            
            # Get new emails
            since = datetime.utcnow() - timedelta(hours=self.lookback_hours)
            emails = await self._get_new_emails(client, token, since)
            
            print(f"\n📨 Found {len(emails)} new outage report email(s)")
            
            if not emails:
                print("   No new emails to process")
                return
            
            # Process each email
            for email in emails:
                try:
                    await self._process_email(email, client, token)
                except Exception as e:
                    print(f"\n❌ Error processing email: {e}")
                    # Don't mark as processed so we can retry
        
        print(f"\n✅ Inbox check complete")
    
    async def run_continuous(self):
        """Run continuous monitoring loop."""
        print("\n" + "="*60)
        print("🚀 Utility Outage Agent - Starting Continuous Monitor")
        print("="*60)
        print(f"📬 Mailbox: {self.mailbox}")
        print(f"⏱️  Check interval: {self.check_interval} seconds")
        print(f"📱 Teams alerts: {'Enabled' if self.teams else 'Disabled'}")
        print("\nPress Ctrl+C to stop\n")
        
        # Setup signal handlers
        def handle_shutdown(signum, frame):
            print("\n\n🛑 Shutdown signal received...")
            self._shutdown = True
        
        signal.signal(signal.SIGINT, handle_shutdown)
        signal.signal(signal.SIGTERM, handle_shutdown)
        
        while not self._shutdown:
            try:
                await self.run_once()
            except Exception as e:
                print(f"\n❌ Error during check: {e}")
                print("   Will retry on next interval...")
            
            if not self._shutdown:
                print(f"\n💤 Sleeping for {self.check_interval} seconds...")
                # Sleep in small increments to allow quick shutdown
                for _ in range(self.check_interval):
                    if self._shutdown:
                        break
                    await asyncio.sleep(1)
        
        print("\n👋 Monitor stopped gracefully")
        self._save_processed_ids()


async def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Utility Outage Agent - Production Inbox Monitor"
    )
    parser.add_argument(
        "--once", "-1",
        action="store_true",
        help="Check inbox once and exit"
    )
    parser.add_argument(
        "--interval", "-i",
        type=int,
        default=300,
        help="Seconds between inbox checks (default: 300)"
    )
    parser.add_argument(
        "--lookback", "-l",
        type=int,
        default=24,
        help="Hours to look back for emails on startup (default: 24)"
    )
    
    args = parser.parse_args()
    
    try:
        monitor = ProductionMonitor(
            check_interval=args.interval,
            lookback_hours=args.lookback
        )
        
        if args.once:
            await monitor.run_once()
        else:
            await monitor.run_continuous()
            
    except ValueError as e:
        print(f"❌ Configuration error: {e}")
        sys.exit(1)
    except KeyboardInterrupt:
        print("\n👋 Stopped by user")


if __name__ == "__main__":
    asyncio.run(main())

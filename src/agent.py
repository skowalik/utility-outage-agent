"""Utility Outage Agent - Main Copilot SDK agent implementation."""

import argparse
import asyncio
import os
import sys
from datetime import datetime, timedelta
from typing import Any, Optional

from dotenv import load_dotenv

# Import tools
from .tools.parse_email import parse_outage_email, TOOL_DEFINITION as PARSE_TOOL
from .tools.store_incident import store_incident, TOOL_DEFINITION as STORE_TOOL
from .tools.query_circuit import query_circuit_history, TOOL_DEFINITION as QUERY_TOOL
from .tools.triage_report import triage_daily_report, format_triage_report, TOOL_DEFINITION as TRIAGE_TOOL
from .models import AlertConfig
from .graph_client import GraphEmailClient
from .fabric_client import FabricClient

# Load environment variables
load_dotenv()


class UtilityOutageAgent:
    """
    Copilot SDK-powered agent for monitoring Acme Power outage emails.
    
    This agent:
    1. Monitors the M365 inbox for outage report emails
    2. Parses the HTML tables to extract structured data
    3. Stores incidents in Fabric Lakehouse
    4. **Intelligently triages 30-50 daily incidents to 2-5 priority circuits**
    5. Provides circuit history lookups with trend analysis
    """
    
    def __init__(self, simulation_mode: bool = True):
        """
        Initialize the Utility Outage Agent.
        
        Args:
            simulation_mode: If True, uses local files instead of M365/Fabric
        """
        self.simulation_mode = simulation_mode
        os.environ["SIMULATION_MODE"] = str(simulation_mode).lower()
        
        self.alert_config = AlertConfig(
            min_customers_affected=int(os.getenv("ALERT_MIN_CUSTOMERS", "100")),
            priority_codes=os.getenv("ALERT_PRIORITY_CODES", "B").split(","),
        )
        
        # Register tools for Copilot SDK
        self.tools = {
            "parse_outage_email": parse_outage_email,
            "store_incident": store_incident,
            "query_circuit_history": query_circuit_history,
            "triage_daily_report": triage_daily_report,
        }
        
        self.tool_definitions = [PARSE_TOOL, STORE_TOOL, QUERY_TOOL, TRIAGE_TOOL]
        
        # Initialize clients (lazy connection)
        self._graph_client: Optional[GraphEmailClient] = None
        self._fabric_client: Optional[FabricClient] = None
    
    @property
    def graph_client(self) -> GraphEmailClient:
        """Get or create the Graph API client."""
        if self._graph_client is None:
            self._graph_client = GraphEmailClient()
        return self._graph_client
    
    @property
    def fabric_client(self) -> FabricClient:
        """Get or create the Fabric client."""
        if self._fabric_client is None:
            self._fabric_client = FabricClient()
        return self._fabric_client
    
    async def process_email(self, content: str, content_type: str = "html") -> dict[str, Any]:
        """
        Process an incoming outage report email.
        
        Args:
            content: Email HTML content or path to CSV file
            content_type: "html" or "csv"
            
        Returns:
            Processing results including any alerts triggered
        """
        print(f"\n{'='*60}")
        print(f"📧 Processing outage report ({content_type})")
        print(f"{'='*60}\n")
        
        # Step 1: Parse the email
        parse_result = parse_outage_email(content, content_type)
        print(f"✅ {parse_result['summary']}\n")
        
        # Step 2: Store incidents to Fabric
        if parse_result["incidents"]:
            store_result = store_incident(parse_result["incidents"])
            print(f"💾 {store_result['message']}\n")
        else:
            store_result = {"success": False, "message": "No incidents to store"}
        
        # Step 3: Run intelligent triage (NEW - per operations team requirements)
        print("🧠 Running intelligent triage analysis...\n")
        triage_result = triage_daily_report(content, content_type)
        
        # Print formatted triage report
        print(format_triage_report(triage_result))
        
        # Step 4: Send alerts for priority circuits
        alerts_sent = []
        for circuit_info in triage_result.get("priority_circuits", [])[:self.alert_config.max_focus_circuits]:
            if circuit_info.get("needs_attention"):
                alert = await self._send_circuit_alert(circuit_info)
                alerts_sent.append(alert)
        
        return {
            "parse_result": parse_result,
            "store_result": store_result,
            "triage_result": triage_result,
            "alerts_sent": alerts_sent,
            "timestamp": datetime.now().isoformat()
        }
    
    async def _send_circuit_alert(self, circuit_info: dict) -> dict[str, Any]:
        """
        Send alert for a priority circuit identified by triage.
        
        Args:
            circuit_info: Circuit analysis from triage
            
        Returns:
            Alert status
        """
        circuit_id = circuit_info.get("circuit_id")
        
        # Build alert message
        alert_parts = [
            f"🎯 PRIORITY CIRCUIT ALERT: {circuit_id}",
            "━" * 40,
            f"Priority Score: {circuit_info.get('priority_score')}/100",
            f"Today's Incidents: {circuit_info.get('todays_incidents')}",
            f"Customers Affected: {circuit_info.get('todays_customers')}",
            f"Last 6 Months: {circuit_info.get('incidents_last_6mo')} incidents",
        ]
        
        if circuit_info.get("is_top_10_worst"):
            alert_parts.append(f"⚠️  TOP 10 WORST PERFORMER (Rank #{circuit_info.get('performance_rank')})")
        if circuit_info.get("is_repeat_offender"):
            alert_parts.append("⚠️  REPEAT OFFENDER")
        if circuit_info.get("trend_direction") == "degrading":
            alert_parts.append(f"📉 DEGRADING: {circuit_info.get('trend_details')}")
        
        alert_parts.append("")
        alert_parts.append(f"💡 {circuit_info.get('recommendation')}")
        
        alert_msg = "\n".join(alert_parts)
        print(alert_msg + "\n")
        
        if self.simulation_mode:
            return {
                "status": "simulated",
                "circuit_id": circuit_id,
                "message": "Alert logged (simulation mode)"
            }
        
        # In production, send to Teams/Email
        return {
            "status": "sent",
            "circuit_id": circuit_id
        }
    
    async def query_circuit(self, circuit_id: str) -> dict[str, Any]:
        """
        Query historical data for a circuit.
        
        Args:
            circuit_id: The circuit ID to query
            
        Returns:
            Circuit history and statistics
        """
        print(f"\n🔍 Querying circuit history: {circuit_id}\n")
        
        result = query_circuit_history(circuit_id)
        
        if result.get("incidents"):
            print(f"📊 Found {result['incident_count']} historical incidents")
            print(f"   Total customers affected: {result['stats'].get('total_customers_affected', 0):,}")
            print(f"   Most common cause: {result['stats'].get('most_common_cause', 'N/A')}")
            print(f"\n🔗 Dashboard: {result['dashboard_url']}")
        else:
            print(f"ℹ️  No historical data found for circuit {circuit_id}")
        
        return result
    
    def get_tool_definitions(self) -> list[dict]:
        """Get tool definitions for Copilot SDK registration."""
        return self.tool_definitions
    
    async def monitor_inbox(self, poll_interval: int = 60):
        """
        Start monitoring M365 inbox for outage report emails.
        
        Args:
            poll_interval: Seconds between inbox checks
        """
        print("\n" + "="*60)
        print("📬 Utility Outage Agent - Live Monitoring Mode")
        print("="*60 + "\n")
        
        async def process_email_callback(email: dict):
            """Callback for processing new emails."""
            print(f"\n📧 Processing: {email['subject']}")
            
            # Parse the HTML body
            result = await self.process_email(
                email["body_html"],
                content_type="html"
            )
            
            return result
        
        # Start watching the inbox
        await self.graph_client.watch_inbox(
            callback=process_email_callback,
            poll_interval=poll_interval,
            since=datetime.utcnow() - timedelta(hours=1),
        )
    
    async def run_with_copilot_sdk(self):
        """
        Run the agent using GitHub Copilot SDK.
        
        This method initializes the Copilot SDK client and registers
        our custom tools for the agent to use.
        """
        try:
            from github_copilot_sdk import CopilotClient, Tool
            
            # Create Copilot SDK client
            client = CopilotClient()
            
            # Register custom tools
            for tool_def in self.tool_definitions:
                tool = Tool(
                    name=tool_def["name"],
                    description=tool_def["description"],
                    parameters=tool_def["parameters"],
                    handler=self.tools[tool_def["name"]]
                )
                client.register_tool(tool)
            
            print("🤖 Utility Outage Agent started with Copilot SDK")
            print("   Registered tools:", [t["name"] for t in self.tool_definitions])
            
            # Start the agent loop
            await client.run()
            
        except ImportError:
            print("⚠️  Copilot SDK not installed. Running in standalone mode.")
            print("   Install with: pip install github-copilot-sdk")
            return False
        
        return True


async def main():
    """Main entry point for the Utility Outage Agent."""
    parser = argparse.ArgumentParser(description="Utility Outage Agent")
    parser.add_argument(
        "--simulate",
        action="store_true",
        help="Run in simulation mode with sample data"
    )
    parser.add_argument(
        "--monitor",
        action="store_true",
        help="Start email inbox monitoring"
    )
    parser.add_argument(
        "--process-file",
        type=str,
        help="Process a specific CSV file"
    )
    parser.add_argument(
        "--query-circuit",
        type=str,
        help="Query history for a specific circuit"
    )
    
    args = parser.parse_args()
    
    # Default to simulation mode
    simulation_mode = args.simulate or not args.monitor
    
    agent = UtilityOutageAgent(simulation_mode=simulation_mode)
    
    if args.process_file:
        # Process a specific file
        await agent.process_email(args.process_file, content_type="csv")
    
    elif args.query_circuit:
        # Query circuit history
        await agent.query_circuit(args.query_circuit)
    
    elif args.monitor:
        # Start live email monitoring
        await agent.monitor_inbox(poll_interval=60)
    
    elif args.simulate:
        # Run demo with sample data
        print("\n" + "="*60)
        print("🎮 Utility Outage Agent - Simulation Mode")
        print("="*60 + "\n")
        
        # Process sample data
        sample_csv = os.path.join(
            os.path.dirname(__file__), 
            "..", "data", "sample_outages.csv"
        )
        if os.path.exists(sample_csv):
            await agent.process_email(sample_csv, content_type="csv")
            
            # Demo circuit query
            print("\n" + "-"*40)
            await agent.query_circuit("7ZM-832")
        else:
            print(f"❌ Sample data not found: {sample_csv}")
    
    else:
        # Start with Copilot SDK
        await agent.run_with_copilot_sdk()


if __name__ == "__main__":
    asyncio.run(main())

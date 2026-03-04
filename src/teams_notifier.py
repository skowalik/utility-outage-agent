"""Microsoft Teams Webhook Notifier for Utility Outage Alerts.

Sends formatted adaptive cards to Teams channels with priority circuit alerts
and investment insights.
"""

import os
import json
import httpx
from datetime import datetime
from typing import Optional

from .coordinator import CoordinatedAnalysis
from .models import EnhancedCircuitAnalysis


class TeamsNotifier:
    """
    Sends formatted alerts to Microsoft Teams via incoming webhook.
    
    Usage:
        notifier = TeamsNotifier(webhook_url="https://...")
        await notifier.send_daily_summary(coordinated_analysis)
    """
    
    def __init__(self, webhook_url: Optional[str] = None):
        """
        Initialize Teams notifier.
        
        Args:
            webhook_url: Teams incoming webhook URL. If not provided,
                         reads from TEAMS_WEBHOOK_URL environment variable.
        """
        self.webhook_url = webhook_url or os.getenv("TEAMS_WEBHOOK_URL")
        
    async def send_daily_summary(self, analysis: CoordinatedAnalysis) -> bool:
        """
        Send daily summary to Teams channel.
        
        Args:
            analysis: Coordinated analysis result
            
        Returns:
            True if sent successfully
        """
        if not self.webhook_url:
            print("⚠️  Teams webhook URL not configured")
            return False
            
        card = self._build_summary_card(analysis)
        return await self._send_card(card)
    
    async def send_priority_alert(
        self,
        circuit: EnhancedCircuitAnalysis,
        alert_type: str = "priority"
    ) -> bool:
        """
        Send urgent alert for a specific circuit.
        
        Args:
            circuit: Enhanced circuit analysis
            alert_type: "priority" or "investment_concern"
            
        Returns:
            True if sent successfully
        """
        if not self.webhook_url:
            print("⚠️  Teams webhook URL not configured")
            return False
            
        card = self._build_alert_card(circuit, alert_type)
        return await self._send_card(card)
    
    def _build_summary_card(self, analysis: CoordinatedAnalysis) -> dict:
        """Build adaptive card for daily summary."""
        
        # Color based on severity
        if len(analysis.invested_but_failing) >= 3:
            theme_color = "FF0000"  # Red - critical
        elif len(analysis.invested_but_failing) >= 1:
            theme_color = "FFA500"  # Orange - warning  
        else:
            theme_color = "00FF00"  # Green - ok
            
        # Build priority circuits list
        priority_facts = []
        for i, circuit in enumerate(analysis.enhanced_circuits[:5], 1):
            inv_str = ""
            if circuit.investment_analysis and circuit.investment_analysis.total_investment > 0:
                inv_str = f" (${circuit.investment_analysis.total_investment:,.0f} invested)"
            priority_facts.append({
                "title": f"#{i} {circuit.circuit_id}",
                "value": f"Priority: {circuit.priority_score:.0f}/100{inv_str}"
            })
        
        # Build investment concerns section
        investment_items = []
        for circuit in analysis.invested_but_failing[:3]:
            investment_items.append({
                "type": "TextBlock",
                "text": f"⚠️ **{circuit.circuit_id}**: ${circuit.investment_analysis.total_investment:,.0f} invested, still failing",
                "wrap": True,
                "color": "attention"
            })
        
        card = {
            "type": "message",
            "attachments": [
                {
                    "contentType": "application/vnd.microsoft.card.adaptive",
                    "content": {
                        "$schema": "http://adaptivecards.io/schemas/adaptive-card.json",
                        "type": "AdaptiveCard",
                        "version": "1.4",
                        "body": [
                            {
                                "type": "TextBlock",
                                "size": "Large",
                                "weight": "Bolder",
                                "text": f"⚡ Daily Outage Report - {analysis.report_date.strftime('%Y-%m-%d')}",
                                "color": "accent"
                            },
                            {
                                "type": "FactSet",
                                "facts": [
                                    {"title": "Total Incidents", "value": str(analysis.triage_result.total_incidents)},
                                    {"title": "Circuits Affected", "value": str(analysis.triage_result.unique_circuits_affected)},
                                    {"title": "Priority Alerts", "value": str(len(analysis.enhanced_circuits))},
                                    {"title": "Investment Concerns", "value": str(len(analysis.invested_but_failing))}
                                ]
                            },
                            {
                                "type": "TextBlock",
                                "text": "**Top Priority Circuits**",
                                "weight": "Bolder",
                                "spacing": "Medium"
                            },
                            {
                                "type": "FactSet",
                                "facts": priority_facts
                            }
                        ]
                    }
                }
            ]
        }
        
        # Add investment concerns section if any
        if investment_items:
            card["attachments"][0]["content"]["body"].append({
                "type": "TextBlock",
                "text": "**🚨 Investment Concerns**",
                "weight": "Bolder",
                "spacing": "Medium",
                "color": "attention"
            })
            card["attachments"][0]["content"]["body"].extend(investment_items)
        
        # Add executive summary
        card["attachments"][0]["content"]["body"].append({
            "type": "TextBlock",
            "text": analysis.executive_summary,
            "wrap": True,
            "spacing": "Medium"
        })
        
        # Add action buttons
        card["attachments"][0]["content"]["actions"] = [
            {
                "type": "Action.OpenUrl",
                "title": "View Dashboard",
                "url": os.getenv("POWERBI_DASHBOARD_URL", "https://app.fabric.microsoft.com")
            }
        ]
        
        return card
    
    def _build_alert_card(
        self,
        circuit: EnhancedCircuitAnalysis,
        alert_type: str
    ) -> dict:
        """Build adaptive card for circuit alert."""
        
        if alert_type == "investment_concern":
            title = f"🚨 Investment Alert: {circuit.circuit_id}"
            color = "attention"
        else:
            title = f"⚠️ Priority Alert: {circuit.circuit_id}"
            color = "warning"
        
        facts = [
            {"title": "Priority Score", "value": f"{circuit.priority_score:.0f}/100"},
            {"title": "Incidents Today", "value": str(circuit.todays_incidents)},
            {"title": "Customers Impacted", "value": str(circuit.todays_customers)},
            {"title": "Trend", "value": circuit.trend_direction},
        ]
        
        if circuit.investment_analysis:
            facts.append({
                "title": "Total Investment",
                "value": f"${circuit.investment_analysis.total_investment:,.0f}"
            })
            facts.append({
                "title": "Investment Assessment",
                "value": circuit.combined_recommendation or "Review needed"
            })
        
        card = {
            "type": "message",
            "attachments": [
                {
                    "contentType": "application/vnd.microsoft.card.adaptive",
                    "content": {
                        "$schema": "http://adaptivecards.io/schemas/adaptive-card.json",
                        "type": "AdaptiveCard",
                        "version": "1.4",
                        "body": [
                            {
                                "type": "TextBlock",
                                "size": "Large",
                                "weight": "Bolder",
                                "text": title,
                                "color": color
                            },
                            {
                                "type": "FactSet",
                                "facts": facts
                            },
                            {
                                "type": "TextBlock",
                                "text": f"**Recommendation:** {circuit.recommendation or circuit.combined_recommendation or 'Review needed'}",
                                "wrap": True,
                                "spacing": "Medium"
                            }
                        ],
                        "actions": [
                            {
                                "type": "Action.OpenUrl",
                                "title": f"View {circuit.circuit_id} History",
                                "url": os.getenv("POWERBI_DASHBOARD_URL", "https://app.fabric.microsoft.com")
                            }
                        ]
                    }
                }
            ]
        }
        
        return card
    
    async def _send_card(self, card: dict) -> bool:
        """Send adaptive card to Teams webhook."""
        try:
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    self.webhook_url,
                    json=card,
                    headers={"Content-Type": "application/json"},
                    timeout=30.0
                )
                
                if response.status_code == 200:
                    print("✅ Teams notification sent successfully")
                    return True
                else:
                    print(f"❌ Teams notification failed: {response.status_code}")
                    print(f"   Response: {response.text}")
                    return False
                    
        except Exception as e:
            print(f"❌ Failed to send Teams notification: {e}")
            return False
    
    def preview_card(self, card: dict) -> str:
        """Return JSON preview of card (for testing)."""
        return json.dumps(card, indent=2)


# Convenience function
async def send_teams_alert(
    analysis: CoordinatedAnalysis,
    webhook_url: Optional[str] = None
) -> bool:
    """
    Send Teams alert for a coordinated analysis.
    
    Args:
        analysis: Coordinated analysis result
        webhook_url: Optional webhook URL (uses env var if not provided)
        
    Returns:
        True if sent successfully
    """
    notifier = TeamsNotifier(webhook_url)
    return await notifier.send_daily_summary(analysis)

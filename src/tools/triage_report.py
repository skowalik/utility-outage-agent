"""Custom tool: Intelligent triage of daily outage report.

This implements the operations team's key requirement:
"Out of these 50 outages, here's the 2 you really need to focus on"
"""

from typing import Any
from datetime import datetime

from ..triage_analyzer import TriageAnalyzer, analyze_daily_incidents
from ..email_parser import parse_csv_file, parse_html_table
from ..models import AlertConfig


def triage_daily_report(
    content: str,
    content_type: str = "csv",
    lookback_days: int = 180,
    max_focus_circuits: int = 5,
) -> dict[str, Any]:
    """
    Analyze a daily outage report and identify priority circuits.
    
    This tool processes the daily outage email/file and returns:
    1. Executive summary for quick review
    2. Top 2-5 circuits that need attention
    3. Detailed analysis for each priority circuit
    4. Recommendations for action
    
    Args:
        content: Email HTML content or path to CSV file
        content_type: "html" or "csv"
        lookback_days: Days of history to consider (default: 180 = 6 months)
        max_focus_circuits: Maximum circuits to highlight (default: 5)
        
    Returns:
        Dictionary with executive summary, priority circuits, and recommendations
    """
    # Configure the analyzer
    config = AlertConfig(
        lookback_days=lookback_days,
        max_focus_circuits=max_focus_circuits,
    )
    
    # Parse incidents
    if content_type == "csv":
        incidents = parse_csv_file(content)
    else:
        incidents = parse_html_table(content)
    
    # Run triage analysis
    analyzer = TriageAnalyzer(config)
    analysis = analyzer.analyze_daily_report(incidents)
    
    # Format output
    result = {
        "executive_summary": analysis.executive_summary,
        "key_findings": analysis.key_findings,
        "report_date": analysis.report_date.isoformat(),
        
        # High-level stats
        "stats": {
            "total_incidents": analysis.total_incidents,
            "circuits_affected": analysis.circuits_affected,
            "substations_affected": analysis.substations_affected,
            "total_customers_affected": analysis.total_customers_affected,
            "total_customer_minutes": analysis.total_customer_minutes,
            "emergency_incidents": analysis.emergency_incidents,
            "planned_incidents": analysis.planned_incidents,
            "service_incidents": analysis.service_incidents,
        },
        
        # Priority circuits (the key output!)
        "priority_circuits": [
            {
                "circuit_id": c.circuit_id,
                "substation": c.substation,
                "priority_score": c.priority_score,
                "needs_attention": c.needs_attention,
                "todays_incidents": c.todays_incidents,
                "todays_customers": c.todays_customers,
                "todays_customer_minutes": c.todays_customer_minutes,
                "incidents_last_6mo": c.incidents_last_6mo,
                "is_top_10_worst": c.is_top_10_worst,
                "is_repeat_offender": c.is_repeat_offender,
                "performance_rank": c.performance_rank,
                "trend_direction": c.trend_direction,
                "trend_details": c.trend_details,
                "priority_reasons": c.priority_reasons,
                "recommendation": c.recommendation,
            }
            for c in analysis.circuits_needing_attention
        ],
        
        # Simple list of circuit IDs to focus on
        "focus_on_these": analysis.top_priority_circuits,
        
        # Count of circuits needing attention
        "circuits_needing_attention_count": len(analysis.circuits_needing_attention),
    }
    
    return result


def format_triage_report(analysis_result: dict) -> str:
    """
    Format the triage analysis as a readable text report.
    
    Args:
        analysis_result: Output from triage_daily_report()
        
    Returns:
        Formatted text report
    """
    lines = []
    lines.append("=" * 70)
    lines.append("Acme Power DAILY OUTAGE REPORT - INTELLIGENT TRIAGE")
    lines.append("=" * 70)
    lines.append("")
    
    # Executive Summary
    lines.append("📋 EXECUTIVE SUMMARY")
    lines.append("-" * 40)
    lines.append(analysis_result["executive_summary"])
    lines.append("")
    
    # Key Findings
    if analysis_result["key_findings"]:
        lines.append("🔍 KEY FINDINGS")
        lines.append("-" * 40)
        for finding in analysis_result["key_findings"]:
            lines.append(f"  • {finding}")
        lines.append("")
    
    # Focus Circuits
    if analysis_result["focus_on_these"]:
        lines.append("🎯 CIRCUITS TO FOCUS ON TODAY")
        lines.append("-" * 40)
        for circuit in analysis_result["focus_on_these"]:
            lines.append(f"  → {circuit}")
        lines.append("")
    
    # Detailed Analysis
    if analysis_result["priority_circuits"]:
        lines.append("📊 DETAILED CIRCUIT ANALYSIS")
        lines.append("-" * 40)
        
        for i, circuit in enumerate(analysis_result["priority_circuits"][:5], 1):
            lines.append(f"\n{i}. Circuit: {circuit['circuit_id']} (Substation: {circuit['substation']})")
            lines.append(f"   Priority Score: {circuit['priority_score']}/100")
            lines.append(f"   Today: {circuit['todays_incidents']} incidents, {circuit['todays_customers']} customers")
            lines.append(f"   Last 6 months: {circuit['incidents_last_6mo']} incidents")
            
            if circuit['is_top_10_worst']:
                lines.append(f"   ⚠️  TOP 10 WORST (Rank #{circuit['performance_rank']})")
            if circuit['is_repeat_offender']:
                lines.append(f"   ⚠️  REPEAT OFFENDER")
            if circuit['trend_direction'] == 'degrading':
                lines.append(f"   📉 DEGRADING: {circuit['trend_details']}")
            
            lines.append(f"   💡 {circuit['recommendation']}")
    
    # Stats Summary
    stats = analysis_result["stats"]
    lines.append("")
    lines.append("📈 DAILY STATISTICS")
    lines.append("-" * 40)
    lines.append(f"  Total Incidents: {stats['total_incidents']}")
    lines.append(f"  Circuits Affected: {stats['circuits_affected']}")
    lines.append(f"  Substations Affected: {stats['substations_affected']}")
    lines.append(f"  Total Customers: {stats['total_customers_affected']:,}")
    lines.append(f"  Total Customer-Minutes: {stats['total_customer_minutes']:,}")
    lines.append(f"  Emergency (B): {stats['emergency_incidents']}")
    lines.append(f"  Planned (PI): {stats['planned_incidents']}")
    lines.append(f"  Service (S): {stats['service_incidents']}")
    
    lines.append("")
    lines.append("=" * 70)
    
    return "\n".join(lines)


# Tool definition for Copilot SDK registration
TOOL_DEFINITION = {
    "name": "triage_daily_report",
    "description": (
        "Analyze a Acme Power daily outage report and identify the top 2-5 circuits "
        "that need attention. Compares today's incidents against 6 months of "
        "history to find repeat offenders, worst performers, and degrading circuits. "
        "Returns executive summary and prioritized recommendations."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "content": {
                "type": "string",
                "description": "Email HTML content or path to CSV file"
            },
            "content_type": {
                "type": "string",
                "enum": ["html", "csv"],
                "description": "Type of content being analyzed",
                "default": "csv"
            },
            "lookback_days": {
                "type": "integer",
                "description": "Days of history to consider for trends",
                "default": 180
            },
            "max_focus_circuits": {
                "type": "integer",
                "description": "Maximum number of priority circuits to return",
                "default": 5
            }
        },
        "required": ["content"]
    }
}

#!/usr/bin/env python
"""
Utility Outage Agent - Demo Script

This script demonstrates the complete multi-agent workflow:
1. Parse an outage email/CSV
2. Triage Agent identifies priority circuits
3. Capital Projects Agent adds investment context
4. Coordinator generates executive summary
5. (Optional) Send Teams notification

Usage:
    python demo.py                    # Run with sample data
    python demo.py --file path.csv    # Run with custom file
    python demo.py --teams            # Also send Teams notification
"""

import asyncio
import argparse
import os
from datetime import datetime

from src.coordinator import MultiAgentCoordinator
from src.teams_notifier import TeamsNotifier


def print_banner():
    """Print demo banner."""
    print("\n" + "=" * 70)
    print("""
    ⚡ INTELLIGENT OUTAGE AGENT ⚡
    
    Multi-Agent System Demo
    - Triage Agent: Identifies priority circuits from 30-50 daily incidents
    - Capital Projects Agent: Cross-references with $500M/year investments
    - Coordinator: Generates actionable insights for engineers
    """)
    print("=" * 70)


async def run_demo(
    input_file: str = "data/sample_outages.csv",
    send_teams: bool = False
):
    """Run the full multi-agent demo."""
    
    print_banner()
    
    # Initialize coordinator (which initializes both agents)
    print("\n🤖 Initializing Multi-Agent System...")
    coordinator = MultiAgentCoordinator()
    print("   ✅ Triage Agent ready")
    print("   ✅ Capital Projects Agent ready")
    print("   ✅ Coordinator ready")
    
    # Run analysis
    print(f"\n📧 Processing: {input_file}")
    report = await coordinator.analyze_daily_report(input_file, "csv")
    
    # Display detailed results
    print("\n" + "=" * 70)
    print("📊 DETAILED ANALYSIS RESULTS")
    print("=" * 70)
    
    # Summary stats
    print(f"\n📈 Summary Statistics:")
    print(f"   • Report Date: {report.report_date.strftime('%Y-%m-%d')}")
    print(f"   • Total Incidents: {report.triage_result.total_incidents}")
    print(f"   • Unique Circuits: {report.triage_result.circuits_affected}")
    print(f"   • Total Customers Affected: {report.triage_result.total_customer_minutes:,}")
    print(f"   • Priority Circuits Identified: {len(report.enhanced_circuits)}")
    print(f"   • Investment Concerns: {len(report.invested_but_failing)}")
    
    # Priority circuits breakdown
    print(f"\n🎯 Priority Circuit Analysis:")
    print("-" * 60)
    for i, circuit in enumerate(report.enhanced_circuits[:5], 1):
        status_icon = "🔴" if circuit.invested_but_failing else "🟡"
        if circuit.has_planned_investment:
            status_icon = "🟢"
        
        print(f"\n{status_icon} #{i} Circuit: {circuit.circuit_id}")
        print(f"   Priority Score: {circuit.priority_score:.0f}/100")
        print(f"   Incidents Today: {circuit.todays_incidents}")
        print(f"   Customers Affected: {circuit.todays_customers:,}")
        print(f"   Performance Trend: {circuit.trend_direction}")
        
        if circuit.investment_analysis:
            inv = circuit.investment_analysis
            if inv.total_investment > 0:
                print(f"   💰 Total Investment: ${inv.total_investment:,.0f}")
                print(f"   📅 Completed Projects: {inv.investment_count}")
                print(f"   📋 Planned Projects: {len(inv.planned_projects)}")
                print(f"   📊 Effectiveness: {inv.effectiveness_score:.1f}/100")
            else:
                print(f"   💰 No previous investment found")
        
        print(f"   📝 Assessment: {circuit.combined_recommendation or 'N/A'}")
        rec = circuit.recommendation or circuit.combined_recommendation or 'Review needed'
        print(f"   💡 Recommendation: {rec}")
    
    # Investment concerns section
    if report.invested_but_failing:
        print(f"\n" + "=" * 70)
        print("🚨 INVESTMENT CONCERNS - Action Required")
        print("=" * 70)
        print("\nThese circuits received significant investment but are still underperforming:")
        
        total_at_risk = 0
        for circuit in report.invested_but_failing:
            inv_amount = circuit.investment_analysis.total_investment
            total_at_risk += inv_amount
            project_types = ", ".join(circuit.investment_analysis.project_types[:2]) or "Various"
            print(f"\n⚠️  {circuit.circuit_id}")
            print(f"    Investment: ${inv_amount:,.0f}")
            print(f"    Project Types: {project_types}")
            print(f"    Current Status: Priority Score {circuit.priority_score:.0f}/100")
        
        print(f"\n💸 Total Investment at Risk: ${total_at_risk:,.0f}")
    
    # Key findings and recommendations
    print(f"\n" + "=" * 70)
    print("📋 KEY FINDINGS")
    print("=" * 70)
    for finding in report.key_findings:
        print(f"   • {finding}")
    
    print(f"\n💰 INVESTMENT INSIGHTS")
    print("-" * 60)
    for insight in report.investment_insights:
        print(f"   {insight}")
    
    # Executive summary
    print(f"\n" + "=" * 70)
    print("📝 EXECUTIVE SUMMARY")
    print("=" * 70)
    print(report.executive_summary)
    
    # Teams notification
    if send_teams:
        print(f"\n" + "=" * 70)
        print("📱 TEAMS NOTIFICATION")
        print("=" * 70)
        
        webhook_url = os.getenv("TEAMS_WEBHOOK_URL")
        if webhook_url:
            notifier = TeamsNotifier(webhook_url)
            success = await notifier.send_daily_summary(report)
            if success:
                print("   ✅ Daily summary sent to Teams channel")
            
            # Also send individual alerts for investment concerns
            for circuit in report.invested_but_failing[:2]:
                await notifier.send_priority_alert(circuit, "investment_concern")
        else:
            print("   ⚠️  TEAMS_WEBHOOK_URL not set in environment")
            print("   To enable Teams notifications, set:")
            print("   export TEAMS_WEBHOOK_URL='https://...'")
            
            # Show preview of what would be sent
            notifier = TeamsNotifier("preview")
            card = notifier._build_summary_card(report)
            print("\n   📋 Preview of Teams card (first 500 chars):")
            preview = notifier.preview_card(card)[:500]
            print(f"   {preview}...")
    
    print(f"\n" + "=" * 70)
    print("✅ DEMO COMPLETE")
    print("=" * 70)
    print(f"\nThe multi-agent system successfully:")
    print(f"   ✓ Triaged {report.triage_result.total_incidents} incidents → {len(report.enhanced_circuits)} priority circuits")
    print(f"   ✓ Cross-referenced with capital projects database")
    print(f"   ✓ Identified {len(report.invested_but_failing)} 'invested but failing' circuits")
    print(f"   ✓ Generated executive summary with recommendations")
    
    return report


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Utility Outage Agent Demo - Multi-Agent Outage Analysis"
    )
    parser.add_argument(
        "--file", "-f",
        default="data/sample_outages.csv",
        help="Path to outage data file (CSV)"
    )
    parser.add_argument(
        "--teams", "-t",
        action="store_true",
        help="Send notification to Teams channel"
    )
    
    args = parser.parse_args()
    
    # Run async demo
    asyncio.run(run_demo(args.file, args.teams))


if __name__ == "__main__":
    main()

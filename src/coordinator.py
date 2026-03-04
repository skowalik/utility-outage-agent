"""Multi-Agent Coordinator for Acme Power Outage Analysis.

This module orchestrates the workflow between:
1. Triage Agent - Identifies priority circuits from daily report
2. Capital Projects Agent - Cross-references with investment data
3. Generates combined insights report

Per operations team requirements:
- Analyze 30-50 daily incidents → 2-5 priority circuits
- For each priority circuit, check investment history
- Flag "invested but still failing" situations
"""

import asyncio
from datetime import datetime
from typing import Optional, Any

from .triage_analyzer import TriageAnalyzer, analyze_daily_incidents
from .capital_projects import CapitalProjectsAnalyzer
from .email_parser import parse_csv_file, parse_html_table
from .models import (
    OutageIncident,
    CircuitAnalysis,
    DailyReportAnalysis,
    EnhancedCircuitAnalysis,
    AlertConfig,
)


class CoordinatedAnalysis:
    """Result of the multi-agent coordinated analysis."""
    
    def __init__(
        self,
        report_date: datetime,
        triage_result: DailyReportAnalysis,
        enhanced_circuits: list[EnhancedCircuitAnalysis],
        invested_but_failing: list[EnhancedCircuitAnalysis],
        executive_summary: str,
        key_findings: list[str],
        investment_insights: list[str],
    ):
        self.report_date = report_date
        self.triage_result = triage_result
        self.enhanced_circuits = enhanced_circuits
        self.invested_but_failing = invested_but_failing
        self.executive_summary = executive_summary
        self.key_findings = key_findings
        self.investment_insights = investment_insights


class MultiAgentCoordinator:
    """
    Coordinates multiple agents to provide comprehensive outage analysis.
    
    Workflow:
    1. Triage Agent analyzes daily report → priority circuits
    2. For each priority circuit:
       - Capital Projects Agent checks investment history
       - Determines if "invested but failing"
    3. Generates combined insights report
    """
    
    def __init__(self, config: Optional[AlertConfig] = None):
        self.config = config or AlertConfig()
        self.triage_agent = TriageAnalyzer(config)
        self.capital_agent = CapitalProjectsAnalyzer()
    
    async def analyze_daily_report(
        self,
        content: str,
        content_type: str = "csv",
    ) -> CoordinatedAnalysis:
        """
        Run coordinated analysis on a daily outage report.
        
        Args:
            content: Email HTML content or path to CSV file
            content_type: "html" or "csv"
            
        Returns:
            CoordinatedAnalysis with combined insights
        """
        print("\n" + "=" * 70)
        print("🤖 MULTI-AGENT COORDINATOR - Starting Analysis")
        print("=" * 70)
        
        # Step 1: Parse incidents
        print("\n📧 Step 1: Parsing outage report...")
        if content_type == "csv":
            incidents = parse_csv_file(content)
        else:
            incidents = parse_html_table(content)
        print(f"   Parsed {len(incidents)} incidents")
        
        # Step 2: Triage Agent - Identify priority circuits
        print("\n🎯 Step 2: Triage Agent analyzing priorities...")
        triage_result = self.triage_agent.analyze_daily_report(incidents)
        print(f"   Identified {len(triage_result.circuits_needing_attention)} circuits needing attention")
        print(f"   Top priority: {', '.join(triage_result.top_priority_circuits[:3])}")
        
        # Step 3: Capital Projects Agent - Enhance with investment context
        print("\n💰 Step 3: Capital Projects Agent checking investments...")
        enhanced_circuits = []
        invested_but_failing = []
        
        for circuit_analysis in triage_result.circuits_needing_attention:
            # Get investment context
            enhanced = self.capital_agent.enhance_circuit_analysis(circuit_analysis)
            enhanced_circuits.append(enhanced)
            
            if enhanced.invested_but_failing:
                invested_but_failing.append(enhanced)
                print(f"   ⚠️  {circuit_analysis.circuit_id}: INVESTED BUT FAILING "
                      f"(${enhanced.investment_analysis.total_investment:,.0f} spent)")
            elif enhanced.has_planned_investment:
                print(f"   ✅ {circuit_analysis.circuit_id}: Has planned investment")
            else:
                print(f"   ℹ️  {circuit_analysis.circuit_id}: No investment history")
        
        # Step 4: Generate combined insights
        print("\n📊 Step 4: Generating combined insights...")
        executive_summary = self._generate_executive_summary(
            triage_result, enhanced_circuits, invested_but_failing
        )
        key_findings = self._generate_key_findings(
            triage_result, enhanced_circuits, invested_but_failing
        )
        investment_insights = self._generate_investment_insights(
            enhanced_circuits, invested_but_failing
        )
        
        print("   ✅ Analysis complete")
        
        return CoordinatedAnalysis(
            report_date=triage_result.report_date,
            triage_result=triage_result,
            enhanced_circuits=enhanced_circuits,
            invested_but_failing=invested_but_failing,
            executive_summary=executive_summary,
            key_findings=key_findings,
            investment_insights=investment_insights,
        )
    
    def _generate_executive_summary(
        self,
        triage: DailyReportAnalysis,
        enhanced: list[EnhancedCircuitAnalysis],
        failing: list[EnhancedCircuitAnalysis],
    ) -> str:
        """Generate executive summary for the operations team."""
        date_str = triage.report_date.strftime("%B %d, %Y")
        
        parts = [
            f"**Daily Outage Analysis for {date_str}**\n",
            f"Processed {triage.total_incidents} incidents affecting {triage.circuits_affected} circuits.",
        ]
        
        # Priority circuits
        if triage.top_priority_circuits:
            parts.append(
                f"\n\n**Focus Circuits Today:** {', '.join(triage.top_priority_circuits[:3])}"
            )
        
        # Investment concerns
        if failing:
            circuits = ", ".join(c.circuit_id for c in failing)
            total_invested = sum(c.investment_analysis.total_investment for c in failing)
            parts.append(
                f"\n\n🔴 **INVESTMENT ALERT:** {len(failing)} circuit(s) have received significant "
                f"investment (${total_invested:,.0f} total) but are still underperforming: {circuits}"
            )
        
        return "".join(parts)
    
    def _generate_key_findings(
        self,
        triage: DailyReportAnalysis,
        enhanced: list[EnhancedCircuitAnalysis],
        failing: list[EnhancedCircuitAnalysis],
    ) -> list[str]:
        """Generate key findings list."""
        findings = []
        
        # Add triage findings
        findings.extend(triage.key_findings[:3])
        
        # Add investment findings
        if failing:
            for circuit in failing[:2]:
                inv = circuit.investment_analysis
                findings.append(
                    f"🔴 {circuit.circuit_id}: ${inv.total_investment:,.0f} invested, "
                    f"but effectiveness score only {inv.effectiveness_score}/100"
                )
        
        # Circuits with planned investment
        with_planned = [c for c in enhanced if c.has_planned_investment and c not in failing]
        if with_planned:
            circuits = ", ".join(c.circuit_id for c in with_planned[:3])
            findings.append(f"🟢 Circuits with planned investment: {circuits}")
        
        return findings
    
    def _generate_investment_insights(
        self,
        enhanced: list[EnhancedCircuitAnalysis],
        failing: list[EnhancedCircuitAnalysis],
    ) -> list[str]:
        """Generate investment-specific insights."""
        insights = []
        
        # Total investment in priority circuits
        total_invested = sum(
            c.investment_analysis.total_investment 
            for c in enhanced 
            if c.investment_analysis
        )
        if total_invested > 0:
            insights.append(
                f"💰 Total past investment in priority circuits: ${total_invested:,.0f}"
            )
        
        # Invested but failing
        if failing:
            failing_total = sum(c.investment_analysis.total_investment for c in failing)
            insights.append(
                f"⚠️ Investment at risk: ${failing_total:,.0f} spent on {len(failing)} "
                f"circuits that are still underperforming"
            )
        
        # Circuits needing investment
        no_investment = [
            c for c in enhanced 
            if c.investment_analysis and c.investment_analysis.total_investment == 0
            and (c.is_top_10_worst or c.is_repeat_offender)
        ]
        if no_investment:
            circuits = ", ".join(c.circuit_id for c in no_investment[:3])
            insights.append(
                f"❌ Circuits needing investment consideration: {circuits}"
            )
        
        return insights


def format_coordinated_report(analysis: CoordinatedAnalysis) -> str:
    """Format the coordinated analysis as a readable report."""
    lines = []
    
    lines.append("=" * 70)
    lines.append("Acme Power OUTAGE ANALYSIS - MULTI-AGENT COORDINATED REPORT")
    lines.append("=" * 70)
    lines.append("")
    
    # Executive Summary
    lines.append("📋 EXECUTIVE SUMMARY")
    lines.append("-" * 40)
    lines.append(analysis.executive_summary)
    lines.append("")
    
    # Key Findings
    lines.append("🔍 KEY FINDINGS")
    lines.append("-" * 40)
    for finding in analysis.key_findings:
        lines.append(f"  • {finding}")
    lines.append("")
    
    # Investment Insights
    if analysis.investment_insights:
        lines.append("💰 INVESTMENT INSIGHTS")
        lines.append("-" * 40)
        for insight in analysis.investment_insights:
            lines.append(f"  • {insight}")
        lines.append("")
    
    # Invested But Failing
    if analysis.invested_but_failing:
        lines.append("🔴 INVESTED BUT FAILING - REQUIRES ATTENTION")
        lines.append("-" * 40)
        for circuit in analysis.invested_but_failing:
            inv = circuit.investment_analysis
            lines.append(f"\n  Circuit: {circuit.circuit_id}")
            lines.append(f"  Investment: ${inv.total_investment:,.0f} in {inv.investment_count} projects")
            lines.append(f"  Current Rank: #{circuit.performance_rank} worst")
            lines.append(f"  Incidents (6mo): {circuit.incidents_last_6mo}")
            lines.append(f"  Effectiveness Score: {inv.effectiveness_score}/100")
            lines.append(f"  💡 {inv.recommendation}")
        lines.append("")
    
    # Top Priority Circuits
    lines.append("🎯 TOP PRIORITY CIRCUITS")
    lines.append("-" * 40)
    for i, circuit in enumerate(analysis.enhanced_circuits[:5], 1):
        lines.append(f"\n{i}. {circuit.circuit_id} (Substation: {circuit.substation})")
        lines.append(f"   Priority Score: {circuit.priority_score}/100")
        lines.append(f"   Today: {circuit.todays_incidents} incidents, {circuit.todays_customers} customers")
        
        if circuit.investment_analysis:
            inv = circuit.investment_analysis
            if inv.total_investment > 0:
                lines.append(f"   Investment: ${inv.total_investment:,.0f}")
            if inv.has_planned_investment:
                lines.append(f"   📋 Has planned investment")
            if inv.invested_but_failing:
                lines.append(f"   ⚠️ INVESTED BUT FAILING")
        
        lines.append(f"   💡 {circuit.combined_recommendation[:200]}...")
    
    lines.append("")
    lines.append("=" * 70)
    
    return "\n".join(lines)


# Convenience function for direct use
async def run_coordinated_analysis(
    content: str,
    content_type: str = "csv",
    config: Optional[AlertConfig] = None,
) -> CoordinatedAnalysis:
    """
    Run the full multi-agent coordinated analysis.
    
    Args:
        content: Email HTML or path to CSV
        content_type: "html" or "csv"
        config: Optional alert configuration
        
    Returns:
        CoordinatedAnalysis with all insights
    """
    coordinator = MultiAgentCoordinator(config)
    return await coordinator.analyze_daily_report(content, content_type)

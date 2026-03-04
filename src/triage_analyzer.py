"""Intelligent triage analyzer for Acme Power outage incidents.

This module implements the operations team's key requirement:
"Out of these 50 outages, here's the 2 you really need to focus on"

The analyzer considers:
1. Historical incident frequency on the circuit
2. Circuit ranking (top 10 worst performers)
3. Trend analysis (improving vs degrading)
4. Segment-level repeat incidents
5. Customer impact severity
"""

from datetime import datetime, timedelta
from typing import Optional
from collections import defaultdict
import json
import os

from .models import (
    OutageIncident,
    CircuitAnalysis,
    DailyReportAnalysis,
    AlertConfig,
)


class TriageAnalyzer:
    """
    Analyzes daily outage reports and identifies circuits needing attention.
    
    Implements intelligent filtering to reduce 30-50 daily incidents down to
    2-5 actionable items for engineering review.
    """
    
    def __init__(self, config: Optional[AlertConfig] = None):
        self.config = config or AlertConfig()
        self._historical_data: list[dict] = []
        self._circuit_rankings: dict[str, int] = {}
        self._load_historical_data()
    
    def _load_historical_data(self):
        """Load historical incident data for trend analysis."""
        # Try multiple data sources
        data_paths = [
            os.path.join(os.path.dirname(__file__), "..", "data", "incidents_store.json"),
            os.path.join(os.path.dirname(__file__), "..", "data", "outage_incidents.json"),
        ]
        
        for path in data_paths:
            path = os.path.normpath(path)
            if os.path.exists(path):
                try:
                    with open(path, "r") as f:
                        self._historical_data = json.load(f)
                    break
                except (json.JSONDecodeError, FileNotFoundError):
                    continue
        
        # Calculate circuit rankings based on historical data
        self._calculate_circuit_rankings()
    
    def _calculate_circuit_rankings(self):
        """Rank circuits by total customer minutes (worst = rank 1)."""
        circuit_stats = defaultdict(lambda: {"customer_minutes": 0, "incidents": 0})
        
        cutoff = datetime.now() - timedelta(days=self.config.lookback_days)
        
        for incident in self._historical_data:
            # Parse creation time
            creation = incident.get("creation_time") or incident.get("CREATION_TIME")
            if creation:
                try:
                    if isinstance(creation, str):
                        dt = datetime.fromisoformat(creation.replace(" ", "T").replace("Z", ""))
                    else:
                        dt = creation
                    if dt < cutoff:
                        continue
                except ValueError:
                    pass
            
            circuit = incident.get("circuit") or incident.get("CIRCUIT")
            if circuit:
                cm = incident.get("customer_minutes") or incident.get("CUSTOMER_MINUTES") or 0
                circuit_stats[circuit]["customer_minutes"] += int(cm) if cm else 0
                circuit_stats[circuit]["incidents"] += 1
        
        # Sort by customer minutes descending
        sorted_circuits = sorted(
            circuit_stats.items(),
            key=lambda x: x[1]["customer_minutes"],
            reverse=True
        )
        
        # Assign ranks (1 = worst)
        self._circuit_rankings = {
            circuit: rank + 1
            for rank, (circuit, _) in enumerate(sorted_circuits)
        }
    
    def analyze_daily_report(
        self,
        incidents: list[OutageIncident],
        report_date: Optional[datetime] = None
    ) -> DailyReportAnalysis:
        """
        Analyze a daily outage report and identify priority circuits.
        
        Args:
            incidents: List of today's incidents
            report_date: Date of the report (defaults to today)
            
        Returns:
            DailyReportAnalysis with prioritized circuits and recommendations
        """
        report_date = report_date or datetime.now()
        
        # Basic statistics
        total_customers = sum(i.customers_affected for i in incidents)
        total_cm = sum(i.customer_minutes for i in incidents)
        emergency = sum(1 for i in incidents if i.job_priority == "B")
        planned = sum(1 for i in incidents if i.job_priority == "PI")
        service = sum(1 for i in incidents if i.job_priority == "S")
        
        circuits = set(i.circuit for i in incidents)
        substations = set(i.substation for i in incidents if i.substation)
        
        # Analyze each circuit
        circuit_analyses = []
        for circuit in circuits:
            circuit_incidents = [i for i in incidents if i.circuit == circuit]
            analysis = self._analyze_circuit(circuit, circuit_incidents, report_date)
            circuit_analyses.append(analysis)
        
        # Sort by priority score (highest first)
        circuit_analyses.sort(key=lambda x: x.priority_score, reverse=True)
        
        # Filter to circuits needing attention
        attention_needed = [a for a in circuit_analyses if a.needs_attention]
        
        # Top priority (limit to max_focus_circuits)
        top_priority = [a.circuit_id for a in attention_needed[:self.config.max_focus_circuits]]
        
        # Generate executive summary
        summary, findings = self._generate_summary(
            incidents, circuit_analyses, attention_needed, report_date
        )
        
        return DailyReportAnalysis(
            report_date=report_date,
            total_incidents=len(incidents),
            total_customers_affected=total_customers,
            total_customer_minutes=total_cm,
            emergency_incidents=emergency,
            planned_incidents=planned,
            service_incidents=service,
            circuits_affected=len(circuits),
            substations_affected=len(substations),
            circuits_needing_attention=attention_needed,
            top_priority_circuits=top_priority,
            executive_summary=summary,
            key_findings=findings,
        )
    
    def _analyze_circuit(
        self,
        circuit_id: str,
        todays_incidents: list[OutageIncident],
        report_date: datetime
    ) -> CircuitAnalysis:
        """Analyze a single circuit's incidents against historical data."""
        
        # Extract substation
        substation = circuit_id.split("-")[0] if "-" in circuit_id else circuit_id[:2]
        
        # Today's stats
        todays_customers = sum(i.customers_affected for i in todays_incidents)
        todays_cm = sum(i.customer_minutes for i in todays_incidents)
        
        # Historical analysis
        cutoff_6mo = report_date - timedelta(days=180)
        cutoff_30d = report_date - timedelta(days=30)
        
        incidents_6mo = 0
        incidents_30d = 0
        monthly_counts = defaultdict(int)
        
        for incident in self._historical_data:
            hist_circuit = incident.get("circuit") or incident.get("CIRCUIT")
            if hist_circuit != circuit_id:
                continue
            
            creation = incident.get("creation_time") or incident.get("CREATION_TIME")
            if creation:
                try:
                    if isinstance(creation, str):
                        dt = datetime.fromisoformat(creation.replace(" ", "T").replace("Z", ""))
                    else:
                        dt = creation
                    
                    if dt >= cutoff_6mo:
                        incidents_6mo += 1
                        month_key = dt.strftime("%Y-%m")
                        monthly_counts[month_key] += 1
                    
                    if dt >= cutoff_30d:
                        incidents_30d += 1
                except ValueError:
                    pass
        
        # Add today's incidents to counts
        incidents_6mo += len(todays_incidents)
        incidents_30d += len(todays_incidents)
        
        # Calculate average monthly incidents
        avg_monthly = incidents_6mo / 6 if incidents_6mo > 0 else 0
        
        # Get ranking
        rank = self._circuit_rankings.get(circuit_id)
        is_top_10 = rank is not None and rank <= self.config.top_n_worst_circuits
        
        # Determine if repeat offender
        is_repeat = incidents_6mo >= self.config.repeat_offender_threshold
        
        # Trend analysis
        trend, trend_details = self._analyze_trend(circuit_id, monthly_counts)
        
        # Calculate priority score (0-100)
        priority_score, reasons = self._calculate_priority_score(
            circuit_id=circuit_id,
            todays_incidents=len(todays_incidents),
            todays_customers=todays_customers,
            todays_cm=todays_cm,
            incidents_6mo=incidents_6mo,
            is_top_10=is_top_10,
            is_repeat=is_repeat,
            trend=trend,
            rank=rank,
        )
        
        # Determine if needs attention
        needs_attention = (
            priority_score >= 50 or
            is_top_10 or
            is_repeat or
            todays_customers >= self.config.min_customers_affected
        )
        
        # Generate recommendation
        recommendation = self._generate_recommendation(
            circuit_id, is_top_10, is_repeat, trend, incidents_6mo, todays_cm
        )
        
        return CircuitAnalysis(
            circuit_id=circuit_id,
            substation=substation,
            todays_incidents=len(todays_incidents),
            todays_customers=todays_customers,
            todays_customer_minutes=todays_cm,
            incidents_last_6mo=incidents_6mo,
            incidents_last_30d=incidents_30d,
            avg_monthly_incidents=round(avg_monthly, 1),
            performance_rank=rank,
            is_top_10_worst=is_top_10,
            is_repeat_offender=is_repeat,
            trend_direction=trend,
            trend_details=trend_details,
            priority_score=round(priority_score, 1),
            priority_reasons=reasons,
            needs_attention=needs_attention,
            recommendation=recommendation,
        )
    
    def _analyze_trend(
        self,
        circuit_id: str,
        monthly_counts: dict[str, int]
    ) -> tuple[str, str]:
        """Analyze if circuit performance is improving, stable, or degrading."""
        if len(monthly_counts) < 2:
            return "stable", "Insufficient historical data for trend analysis"
        
        # Sort months
        sorted_months = sorted(monthly_counts.keys())
        
        # Compare recent 3 months vs prior 3 months
        if len(sorted_months) >= 4:
            recent = sum(monthly_counts[m] for m in sorted_months[-3:])
            prior = sum(monthly_counts[m] for m in sorted_months[:-3][:3]) or 1
            
            change_pct = ((recent - prior) / prior) * 100
            
            if change_pct > 25:
                return "degrading", f"Incidents up {change_pct:.0f}% vs prior period"
            elif change_pct < -25:
                return "improving", f"Incidents down {abs(change_pct):.0f}% vs prior period"
        
        return "stable", "No significant trend detected"
    
    def _calculate_priority_score(
        self,
        circuit_id: str,
        todays_incidents: int,
        todays_customers: int,
        todays_cm: int,
        incidents_6mo: int,
        is_top_10: bool,
        is_repeat: bool,
        trend: str,
        rank: Optional[int],
    ) -> tuple[float, list[str]]:
        """Calculate a priority score from 0-100."""
        score = 0.0
        reasons = []
        
        # Multiple incidents today (max 20 points)
        if todays_incidents > 1:
            score += min(todays_incidents * 10, 20)
            reasons.append(f"{todays_incidents} incidents today")
        
        # High customer impact (max 25 points)
        if todays_customers >= 100:
            score += min(todays_customers / 10, 25)
            reasons.append(f"{todays_customers} customers affected")
        
        # Top 10 worst circuit (25 points)
        if is_top_10:
            score += 25
            reasons.append(f"Top 10 worst performing (rank #{rank})")
        
        # Repeat offender (20 points)
        if is_repeat:
            score += 20
            reasons.append(f"{incidents_6mo} incidents in last 6 months")
        
        # Degrading trend (10 points)
        if trend == "degrading":
            score += 10
            reasons.append("Performance degrading")
        
        return min(score, 100), reasons
    
    def _generate_recommendation(
        self,
        circuit_id: str,
        is_top_10: bool,
        is_repeat: bool,
        trend: str,
        incidents_6mo: int,
        todays_cm: int,
    ) -> str:
        """Generate a natural language recommendation."""
        parts = []
        
        if is_top_10:
            parts.append(f"Circuit {circuit_id} is in the top 10 worst performers.")
        
        if is_repeat:
            parts.append(f"This circuit has had {incidents_6mo} incidents in the past 6 months, indicating a chronic issue.")
        
        if trend == "degrading":
            parts.append("Performance is declining - consider root cause investigation.")
        
        if todays_cm > 5000:
            parts.append(f"High customer impact today ({todays_cm:,} customer-minutes).")
        
        if not parts:
            return "No immediate action required."
        
        parts.append("Recommend reviewing segment-level history and checking for planned capital projects.")
        
        return " ".join(parts)
    
    def _generate_summary(
        self,
        incidents: list[OutageIncident],
        all_analyses: list[CircuitAnalysis],
        attention_needed: list[CircuitAnalysis],
        report_date: datetime,
    ) -> tuple[str, list[str]]:
        """Generate executive summary and key findings."""
        
        date_str = report_date.strftime("%B %d, %Y")
        total = len(incidents)
        attention_count = len(attention_needed)
        
        if attention_count == 0:
            summary = f"Daily Outage Report for {date_str}: {total} incidents processed. No circuits require immediate attention."
            findings = ["All circuits within normal operating parameters"]
        else:
            top_circuits = ", ".join(a.circuit_id for a in attention_needed[:3])
            summary = (
                f"Daily Outage Report for {date_str}: {total} incidents processed. "
                f"**{attention_count} circuits require attention**, with priority focus on: {top_circuits}."
            )
            
            findings = []
            for analysis in attention_needed[:5]:
                if analysis.is_top_10_worst:
                    findings.append(f"🔴 {analysis.circuit_id}: Top 10 worst performer (rank #{analysis.performance_rank})")
                elif analysis.is_repeat_offender:
                    findings.append(f"🟠 {analysis.circuit_id}: Repeat offender ({analysis.incidents_last_6mo} incidents in 6 months)")
                elif analysis.trend_direction == "degrading":
                    findings.append(f"🟡 {analysis.circuit_id}: Performance degrading - {analysis.trend_details}")
                else:
                    findings.append(f"⚪ {analysis.circuit_id}: {analysis.todays_customers} customers affected")
        
        return summary, findings


# Convenience function for direct use
def analyze_daily_incidents(
    incidents: list[OutageIncident],
    config: Optional[AlertConfig] = None
) -> DailyReportAnalysis:
    """
    Analyze a list of daily incidents and return prioritized results.
    
    This is the main entry point for the triage system.
    
    Args:
        incidents: List of OutageIncident objects from today's report
        config: Optional configuration for thresholds
        
    Returns:
        DailyReportAnalysis with executive summary and priority circuits
    """
    analyzer = TriageAnalyzer(config)
    return analyzer.analyze_daily_report(incidents)

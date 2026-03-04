"""Capital Projects Analyzer for Acme Power circuits.

This module cross-references outage data with capital investment data
to identify:
1. Circuits that received investment but are still failing
2. Circuits with planned projects
3. Investment effectiveness analysis

Per operations team requirements:
"If we did spend [money] and it's still not improving, that's also bad"
"""

import os
import json
from datetime import datetime, timedelta
from typing import Optional
from collections import defaultdict

import pandas as pd

from .models import (
    CapitalProject,
    CircuitInvestment,
    CircuitInvestmentAnalysis,
    CircuitAnalysis,
    EnhancedCircuitAnalysis,
)


class CapitalProjectsAnalyzer:
    """
    Analyzes capital investments against circuit performance.
    
    Identifies circuits where:
    - We invested but performance is still poor ("invested but failing")
    - There are planned projects coming
    - Additional investment may be needed
    """
    
    def __init__(self, projects_data_path: Optional[str] = None):
        """
        Initialize with capital projects data.
        
        Args:
            projects_data_path: Path to CSV or JSON with project data
        """
        self._projects: list[CapitalProject] = []
        self._investments_by_circuit: dict[str, list[CapitalProject]] = defaultdict(list)
        
        # Load data
        if projects_data_path:
            self._load_projects(projects_data_path)
        else:
            self._load_default_data()
    
    def _load_default_data(self):
        """Load from default sample data location."""
        default_path = os.path.join(
            os.path.dirname(__file__),
            "..", "data", "sample_projects.csv"
        )
        default_path = os.path.normpath(default_path)
        
        if os.path.exists(default_path):
            self._load_projects(default_path)
    
    def _load_projects(self, path: str):
        """Load projects from CSV or JSON file."""
        if path.endswith(".csv"):
            self._load_csv(path)
        elif path.endswith(".json"):
            self._load_json(path)
    
    def _load_csv(self, path: str):
        """Load projects from CSV."""
        try:
            df = pd.read_csv(path)
            
            for _, row in df.iterrows():
                project = CapitalProject(
                    project_id=str(row.get("project_id", "")),
                    project_name=str(row.get("project_name", "")),
                    circuit_id=str(row.get("circuit_id", "")) or None,
                    substation=str(row.get("substation", "")) or None,
                    project_type=str(row.get("project_type", "Unknown")),
                    budget=float(row.get("budget", 0)) if pd.notna(row.get("budget")) else 0,
                    actual_cost=float(row.get("actual_cost", 0)) if pd.notna(row.get("actual_cost")) else 0,
                    status=str(row.get("status", "Unknown")),
                    start_date=pd.to_datetime(row.get("start_date")).to_pydatetime() if pd.notna(row.get("start_date")) else None,
                    completion_date=pd.to_datetime(row.get("completion_date")).to_pydatetime() if pd.notna(row.get("completion_date")) else None,
                    category=str(row.get("category", "Other")),
                )
                self._projects.append(project)
                
                # Index by circuit
                if project.circuit_id and project.circuit_id != "nan":
                    self._investments_by_circuit[project.circuit_id].append(project)
                    
        except Exception as e:
            print(f"Warning: Failed to load projects from {path}: {e}")
    
    def _load_json(self, path: str):
        """Load projects from JSON."""
        try:
            with open(path, "r") as f:
                data = json.load(f)
            
            for item in data:
                project = CapitalProject(**item)
                self._projects.append(project)
                
                if project.circuit_id:
                    self._investments_by_circuit[project.circuit_id].append(project)
                    
        except Exception as e:
            print(f"Warning: Failed to load projects from {path}: {e}")
    
    def get_circuit_investments(self, circuit_id: str) -> list[CapitalProject]:
        """
        Get all investments made on a circuit.
        
        Args:
            circuit_id: The circuit ID to query
            
        Returns:
            List of CapitalProject objects
        """
        return self._investments_by_circuit.get(circuit_id, [])
    
    def get_planned_projects(self, circuit_id: str) -> list[CapitalProject]:
        """
        Get planned (not yet completed) projects for a circuit.
        
        Args:
            circuit_id: The circuit ID to query
            
        Returns:
            List of planned CapitalProject objects
        """
        projects = self.get_circuit_investments(circuit_id)
        return [p for p in projects if p.status in ("Planned", "In Progress")]
    
    def get_completed_investments(self, circuit_id: str) -> list[CapitalProject]:
        """
        Get completed investments for a circuit.
        
        Args:
            circuit_id: The circuit ID to query
            
        Returns:
            List of completed CapitalProject objects
        """
        projects = self.get_circuit_investments(circuit_id)
        return [p for p in projects if p.status == "Completed"]
    
    def analyze_circuit_investment(
        self,
        circuit_id: str,
        circuit_analysis: Optional[CircuitAnalysis] = None,
    ) -> CircuitInvestmentAnalysis:
        """
        Analyze investment effectiveness for a circuit.
        
        Args:
            circuit_id: The circuit ID to analyze
            circuit_analysis: Optional triage analysis for the circuit
            
        Returns:
            CircuitInvestmentAnalysis with investment context
        """
        substation = circuit_id.split("-")[0] if "-" in circuit_id else circuit_id[:2]
        
        # Get all investments
        all_projects = self.get_circuit_investments(circuit_id)
        completed = self.get_completed_investments(circuit_id)
        planned = self.get_planned_projects(circuit_id)
        
        # Calculate totals
        total_investment = sum(p.actual_cost for p in completed)
        years_invested = list(set(
            p.completion_date.year for p in completed 
            if p.completion_date
        ))
        project_types = list(set(p.category for p in all_projects))
        
        # Determine if invested but failing
        invested_but_failing = False
        needs_additional = False
        effectiveness_score = 100.0
        
        if circuit_analysis and completed:
            # Check if still in top 10 worst despite investment
            if circuit_analysis.is_top_10_worst and total_investment > 100000:
                invested_but_failing = True
                effectiveness_score = max(0, 100 - (circuit_analysis.priority_score * 1.5))
            
            # Check if repeat offender despite investment
            if circuit_analysis.is_repeat_offender and total_investment > 100000:
                invested_but_failing = True
                effectiveness_score = min(effectiveness_score, 40)
            
            # Degrading trend despite investment is bad
            if circuit_analysis.trend_direction == "degrading" and total_investment > 50000:
                needs_additional = True
                effectiveness_score = min(effectiveness_score, 50)
        
        # Generate recommendation
        recommendation = self._generate_investment_recommendation(
            circuit_id=circuit_id,
            total_investment=total_investment,
            completed_projects=completed,
            planned_projects=planned,
            invested_but_failing=invested_but_failing,
            needs_additional=needs_additional,
            circuit_analysis=circuit_analysis,
        )
        
        return CircuitInvestmentAnalysis(
            circuit_id=circuit_id,
            substation=substation,
            total_investment=total_investment,
            investment_count=len(completed),
            years_invested=sorted(years_invested),
            project_types=project_types,
            incidents_since_investment=circuit_analysis.incidents_last_6mo if circuit_analysis else 0,
            customer_minutes_since_investment=circuit_analysis.todays_customer_minutes if circuit_analysis else 0,
            current_performance_rank=circuit_analysis.performance_rank if circuit_analysis else None,
            investment_effective=not invested_but_failing,
            effectiveness_score=round(effectiveness_score, 1),
            planned_projects=planned,
            has_planned_investment=len(planned) > 0,
            invested_but_failing=invested_but_failing,
            needs_additional_investment=needs_additional,
            recommendation=recommendation,
        )
    
    def _generate_investment_recommendation(
        self,
        circuit_id: str,
        total_investment: float,
        completed_projects: list[CapitalProject],
        planned_projects: list[CapitalProject],
        invested_but_failing: bool,
        needs_additional: bool,
        circuit_analysis: Optional[CircuitAnalysis],
    ) -> str:
        """Generate investment recommendation."""
        parts = []
        
        if invested_but_failing:
            parts.append(
                f"⚠️ RED FLAG: Circuit {circuit_id} has received ${total_investment:,.0f} in investment "
                f"but is still in the top 10 worst performers. Root cause investigation needed."
            )
        
        if needs_additional and not planned_projects:
            parts.append(
                "Performance is degrading despite past investment. Consider additional capital allocation."
            )
        
        if planned_projects:
            planned_total = sum(p.budget for p in planned_projects)
            project_names = ", ".join(p.project_name for p in planned_projects[:2])
            parts.append(
                f"✅ Planned investment: ${planned_total:,.0f} ({project_names})"
            )
        
        if completed_projects and not invested_but_failing:
            recent = max(completed_projects, key=lambda p: p.completion_date or datetime.min)
            parts.append(
                f"Last investment: {recent.project_name} (${recent.actual_cost:,.0f}, completed {recent.completion_date.strftime('%Y-%m') if recent.completion_date else 'N/A'})"
            )
        
        if not completed_projects and not planned_projects:
            if circuit_analysis and (circuit_analysis.is_top_10_worst or circuit_analysis.is_repeat_offender):
                parts.append(
                    f"❌ No capital investment history. Circuit may need to be added to capital program."
                )
            else:
                parts.append("No investment history on file.")
        
        return " ".join(parts) if parts else "Investment analysis complete."
    
    def flag_ineffective_investments(
        self,
        circuit_analyses: list[CircuitAnalysis],
        min_investment: float = 100000,
    ) -> list[CircuitInvestmentAnalysis]:
        """
        Identify circuits where investment hasn't improved performance.
        
        Args:
            circuit_analyses: List of circuit analyses from triage
            min_investment: Minimum investment to consider ($)
            
        Returns:
            List of circuits with ineffective investments
        """
        ineffective = []
        
        for analysis in circuit_analyses:
            investment = self.analyze_circuit_investment(analysis.circuit_id, analysis)
            
            if investment.invested_but_failing and investment.total_investment >= min_investment:
                ineffective.append(investment)
        
        # Sort by investment amount (highest first)
        ineffective.sort(key=lambda x: x.total_investment, reverse=True)
        
        return ineffective
    
    def enhance_circuit_analysis(
        self,
        circuit_analysis: CircuitAnalysis,
    ) -> EnhancedCircuitAnalysis:
        """
        Enhance a circuit analysis with investment context.
        
        Args:
            circuit_analysis: Base triage analysis
            
        Returns:
            EnhancedCircuitAnalysis with investment data
        """
        # Get investment analysis
        investment = self.analyze_circuit_investment(
            circuit_analysis.circuit_id,
            circuit_analysis
        )
        
        # Build combined recommendation
        combined_parts = []
        
        # Start with triage recommendation
        if circuit_analysis.recommendation:
            combined_parts.append(circuit_analysis.recommendation)
        
        # Add investment context
        if investment.invested_but_failing:
            combined_parts.append(
                f"🔴 INVESTED BUT FAILING: ${investment.total_investment:,.0f} spent, "
                f"but circuit still underperforming."
            )
        elif investment.has_planned_investment:
            combined_parts.append(
                f"🟢 Investment planned: {len(investment.planned_projects)} project(s) in pipeline."
            )
        elif investment.total_investment > 0:
            combined_parts.append(
                f"💰 Past investment: ${investment.total_investment:,.0f}"
            )
        
        # Create enhanced analysis
        enhanced = EnhancedCircuitAnalysis(
            **circuit_analysis.model_dump(),
            investment_analysis=investment,
            combined_recommendation=" ".join(combined_parts),
            invested_but_failing=investment.invested_but_failing,
            has_planned_investment=investment.has_planned_investment,
        )
        
        return enhanced


# Convenience function
def analyze_circuit_investments(
    circuit_id: str,
    circuit_analysis: Optional[CircuitAnalysis] = None,
    projects_path: Optional[str] = None,
) -> CircuitInvestmentAnalysis:
    """
    Analyze investments for a specific circuit.
    
    Args:
        circuit_id: Circuit to analyze
        circuit_analysis: Optional triage analysis
        projects_path: Optional path to projects data
        
    Returns:
        CircuitInvestmentAnalysis
    """
    analyzer = CapitalProjectsAnalyzer(projects_path)
    return analyzer.analyze_circuit_investment(circuit_id, circuit_analysis)

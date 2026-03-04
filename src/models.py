"""Data models for Acme Power outage incidents."""

from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field


class OutageIncident(BaseModel):
    """Represents a single outage incident from the daily report."""

    incident_id: str = Field(..., description="Unique incident ID (e.g., ESD-20251029-0302)")
    cad_job_number: str = Field(..., description="CAD system job number")
    circuit: str = Field(..., description="Circuit ID (e.g., 5U-8K6)")
    substation: Optional[str] = Field(None, description="Substation code extracted from circuit (e.g., 5U)")
    division: int = Field(..., description="Division number")
    creation_time: datetime = Field(..., description="When incident was created")
    energized_time: Optional[datetime] = Field(None, description="When power was restored")
    lead_call_location: str = Field(..., description="Location description")
    device_address: Optional[str] = Field(None, description="Device address")
    repair_category: str = Field(..., description="Branchline, Transformer, Secondary, etc.")
    job_priority: str = Field(..., description="B (emergency), S (service), PI (planned)")
    cause_code: str = Field(..., description="Cause classification")
    occurrence_effect: Optional[str] = Field(None, description="Effect description")
    damage_description: Optional[str] = Field(None, description="What was damaged")
    repair_description: Optional[str] = Field(None, description="Repair action taken")
    customers_affected: int = Field(0, description="Number of customers affected")
    customer_minutes: int = Field(0, description="Total outage minutes × customers")
    lag_duration: float = Field(0.0, description="Lag duration in hours")
    processed_date: Optional[datetime] = Field(default_factory=datetime.now)
    
    # Derived fields for analysis
    is_underground: Optional[bool] = Field(None, description="True if underground cable failure")
    is_equipment_related: Optional[bool] = Field(None, description="True if equipment failure")
    is_weather_related: Optional[bool] = Field(None, description="True if weather-related")
    is_animal_related: Optional[bool] = Field(None, description="True if animal contact")
    is_planned: Optional[bool] = Field(None, description="True if planned outage (PI)")

    def __init__(self, **data):
        super().__init__(**data)
        # Extract substation from circuit (e.g., "5U-8K6" -> "5U")
        if self.circuit and "-" in self.circuit:
            self.substation = self.circuit.split("-")[0]
        # Derive boolean flags from cause code
        cause_upper = (self.cause_code or "").upper()
        self.is_underground = "UNDERGROUND" in cause_upper or "UG" in cause_upper
        self.is_equipment_related = any(x in cause_upper for x in ["EQUIPMENT", "TRANSFORMER", "CABLE", "WIRE", "CONNECTOR"])
        self.is_weather_related = any(x in cause_upper for x in ["STORM", "LIGHTNING", "WIND", "ICE", "SNOW"])
        self.is_animal_related = "ANIMAL" in cause_upper
        self.is_planned = self.job_priority == "PI"

    class Config:
        json_schema_extra = {
            "example": {
                "incident_id": "ESD-20251029-0302",
                "cad_job_number": "2005518314",
                "circuit": "5U-8K6",
                "substation": "5U",
                "division": 2,
                "creation_time": "2025-10-29T15:03:41",
                "energized_time": "2025-10-29T18:30:15",
                "lead_call_location": "NO ADDRESS: LOC 2005403919 / RIVERSIDE",
                "device_address": None,
                "repair_category": "Branchline",
                "job_priority": "B",
                "cause_code": "WIRE - PRIMARY UNDERGROUND CABLE FAILURE",
                "occurrence_effect": "LINE FUSE\\BLOWN (NO WIRES DOWN) DUE TO:",
                "damage_description": "ug cable bg41029 to bg 43165",
                "repair_description": "Bg-43165 lifted a/w BG-41029 to isolate...",
                "customers_affected": 12,
                "customer_minutes": 2479,
                "lag_duration": 206.6
            }
        }


class Circuit(BaseModel):
    """Represents a circuit with aggregated statistics."""

    circuit_id: str = Field(..., description="Circuit ID (primary key)")
    substation: Optional[str] = Field(None, description="Substation code")
    division: int = Field(..., description="Division number")
    region: Optional[str] = Field(None, description="Geographic region")
    total_incidents: int = Field(0, description="Total number of incidents")
    total_incidents_6mo: int = Field(0, description="Incidents in last 6 months")
    avg_restoration_time: float = Field(0.0, description="Average hours to restore")
    total_customers_affected: int = Field(0, description="Total customers affected historically")
    total_customer_minutes: int = Field(0, description="Total customer minutes historically")
    last_incident_date: Optional[datetime] = Field(None, description="Date of most recent incident")
    performance_rank: Optional[int] = Field(None, description="Rank among all circuits (1=worst)")
    trend_direction: Optional[str] = Field(None, description="improving, stable, or degrading")


class CircuitAnalysis(BaseModel):
    """Analysis result for a single circuit from the daily report."""
    
    circuit_id: str
    substation: str
    todays_incidents: int = Field(0, description="Number of incidents in today's report")
    todays_customers: int = Field(0, description="Customers affected today")
    todays_customer_minutes: int = Field(0, description="Customer minutes today")
    
    # Historical context
    incidents_last_6mo: int = Field(0, description="Incidents in last 6 months")
    incidents_last_30d: int = Field(0, description="Incidents in last 30 days")
    avg_monthly_incidents: float = Field(0, description="Average incidents per month")
    
    # Rankings
    performance_rank: Optional[int] = Field(None, description="Rank (1=worst performing)")
    is_top_10_worst: bool = Field(False, description="In top 10 worst circuits")
    is_repeat_offender: bool = Field(False, description="3+ incidents in last 6 months")
    
    # Trend analysis  
    trend_direction: str = Field("stable", description="improving, stable, degrading")
    trend_details: Optional[str] = Field(None, description="Explanation of trend")
    
    # Priority score (higher = needs more attention)
    priority_score: float = Field(0.0, description="Calculated priority 0-100")
    priority_reasons: list[str] = Field(default_factory=list)
    
    # Recommendation
    needs_attention: bool = Field(False, description="Should be reviewed by engineer")
    recommendation: Optional[str] = Field(None, description="Agent's recommendation")


class DailyReportAnalysis(BaseModel):
    """Analysis summary of an entire daily outage report."""
    
    report_date: datetime
    total_incidents: int
    total_customers_affected: int
    total_customer_minutes: int
    
    # Breakdown
    emergency_incidents: int = Field(0, description="Priority B count")
    planned_incidents: int = Field(0, description="Priority PI count")
    service_incidents: int = Field(0, description="Priority S count")
    
    circuits_affected: int = Field(0)
    substations_affected: int = Field(0)
    
    # Agent's prioritized output
    circuits_needing_attention: list[CircuitAnalysis] = Field(default_factory=list)
    top_priority_circuits: list[str] = Field(default_factory=list, description="Top 2-5 circuits to focus on")
    
    # Summary for the operations team
    executive_summary: str = Field("", description="Natural language summary")
    key_findings: list[str] = Field(default_factory=list)


class AlertConfig(BaseModel):
    """Configuration for high-priority incident alerts."""

    min_customers_affected: int = Field(100, description="Alert if customers affected >= this")
    priority_codes: list[str] = Field(default=["B"], description="Alert on these priority codes")
    enable_teams_notification: bool = Field(True, description="Send Teams notification")
    enable_email_notification: bool = Field(False, description="Send email notification")
    dashboard_base_url: str = Field(
        "https://app.powerbi.com/groups/",
        description="Base URL for Power BI dashboard links"
    )
    
    # New intelligent triage settings
    lookback_days: int = Field(180, description="Days to look back for history (6 months)")
    repeat_offender_threshold: int = Field(3, description="Incidents to be flagged as repeat offender")
    top_n_worst_circuits: int = Field(10, description="Track top N worst performing circuits")
    max_focus_circuits: int = Field(5, description="Max circuits to highlight in daily summary")


# =============================================================================
# CAPITAL PROJECTS MODELS (Phase 8)
# =============================================================================

class CapitalProject(BaseModel):
    """Represents a capital improvement project."""
    
    project_id: str = Field(..., description="Unique project identifier")
    project_name: str = Field(..., description="Project name/description")
    circuit_id: Optional[str] = Field(None, description="Associated circuit (if applicable)")
    substation: Optional[str] = Field(None, description="Associated substation")
    project_type: str = Field(..., description="Upgrade, Replacement, New Construction")
    budget: float = Field(0, description="Project budget ($)")
    actual_cost: float = Field(0, description="Actual spend to date ($)")
    status: str = Field("Planned", description="Planned, In Progress, Completed, Cancelled")
    start_date: Optional[datetime] = Field(None, description="Project start date")
    completion_date: Optional[datetime] = Field(None, description="Completion date")
    category: str = Field(..., description="Storm Hardening, Reliability, Capacity, etc.")
    
    class Config:
        json_schema_extra = {
            "example": {
                "project_id": "CP-2024-0042",
                "project_name": "5U-8K6 Underground Cable Replacement",
                "circuit_id": "5U-8K6",
                "substation": "5U",
                "project_type": "Replacement",
                "budget": 850000,
                "actual_cost": 720000,
                "status": "Completed",
                "start_date": "2024-03-15",
                "completion_date": "2024-09-30",
                "category": "Reliability"
            }
        }


class CircuitInvestment(BaseModel):
    """Represents an investment made on a specific circuit."""
    
    circuit_id: str = Field(..., description="Circuit ID")
    project_id: str = Field(..., description="Project ID")
    investment_amount: float = Field(0, description="Amount invested ($)")
    investment_year: int = Field(..., description="Year of investment")
    work_type: str = Field(..., description="Cable replacement, Transformer upgrade, etc.")


class CircuitInvestmentAnalysis(BaseModel):
    """Analysis of investments vs performance for a circuit."""
    
    circuit_id: str
    substation: str
    
    # Investment summary
    total_investment: float = Field(0, description="Total $ invested")
    investment_count: int = Field(0, description="Number of projects")
    years_invested: list[int] = Field(default_factory=list)
    project_types: list[str] = Field(default_factory=list)
    
    # Current performance
    incidents_since_investment: int = Field(0, description="Incidents after last investment")
    customer_minutes_since_investment: int = Field(0)
    current_performance_rank: Optional[int] = Field(None)
    
    # Analysis
    investment_effective: bool = Field(True, description="Is investment paying off?")
    effectiveness_score: float = Field(0, description="0-100, higher = more effective")
    
    # Planned projects
    planned_projects: list[CapitalProject] = Field(default_factory=list)
    has_planned_investment: bool = Field(False)
    
    # Flags
    invested_but_failing: bool = Field(False, description="Red flag: invested but still in top 10 worst")
    needs_additional_investment: bool = Field(False)
    
    # Recommendation
    recommendation: str = Field("")


class EnhancedCircuitAnalysis(CircuitAnalysis):
    """Extended circuit analysis including capital projects context."""
    
    # Investment context (from CapitalProjectsAgent)
    investment_analysis: Optional[CircuitInvestmentAnalysis] = Field(None)
    
    # Combined recommendation
    combined_recommendation: str = Field("")
    
    # Flags
    invested_but_failing: bool = Field(False)
    has_planned_investment: bool = Field(False)

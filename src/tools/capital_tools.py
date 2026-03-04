"""Custom tools for capital projects analysis."""

from typing import Any, Optional

from ..capital_projects import CapitalProjectsAnalyzer, analyze_circuit_investments
from ..models import CircuitAnalysis


def query_circuit_investments(circuit_id: str) -> dict[str, Any]:
    """
    Query investment history for a circuit.
    
    Args:
        circuit_id: The circuit ID to query (e.g., "5U-8K6")
        
    Returns:
        Dictionary with investment details
    """
    analyzer = CapitalProjectsAnalyzer()
    projects = analyzer.get_circuit_investments(circuit_id)
    completed = analyzer.get_completed_investments(circuit_id)
    planned = analyzer.get_planned_projects(circuit_id)
    
    total_invested = sum(p.actual_cost for p in completed)
    total_planned = sum(p.budget for p in planned)
    
    return {
        "circuit_id": circuit_id,
        "total_invested": total_invested,
        "total_planned": total_planned,
        "completed_projects": [
            {
                "project_id": p.project_id,
                "project_name": p.project_name,
                "actual_cost": p.actual_cost,
                "completion_date": p.completion_date.isoformat() if p.completion_date else None,
                "category": p.category,
            }
            for p in completed
        ],
        "planned_projects": [
            {
                "project_id": p.project_id,
                "project_name": p.project_name,
                "budget": p.budget,
                "start_date": p.start_date.isoformat() if p.start_date else None,
                "status": p.status,
                "category": p.category,
            }
            for p in planned
        ],
        "has_investment_history": len(completed) > 0,
        "has_planned_investment": len(planned) > 0,
        "summary": (
            f"Circuit {circuit_id}: ${total_invested:,.0f} invested in {len(completed)} completed projects. "
            f"${total_planned:,.0f} planned in {len(planned)} upcoming projects."
        ),
    }


def check_planned_projects(circuit_id: str) -> dict[str, Any]:
    """
    Check if there are planned capital projects for a circuit.
    
    Args:
        circuit_id: The circuit ID to query
        
    Returns:
        Dictionary with planned project details
    """
    analyzer = CapitalProjectsAnalyzer()
    planned = analyzer.get_planned_projects(circuit_id)
    
    if not planned:
        return {
            "circuit_id": circuit_id,
            "has_planned_projects": False,
            "projects": [],
            "message": f"No planned capital projects found for circuit {circuit_id}."
        }
    
    total_budget = sum(p.budget for p in planned)
    
    return {
        "circuit_id": circuit_id,
        "has_planned_projects": True,
        "project_count": len(planned),
        "total_budget": total_budget,
        "projects": [
            {
                "project_id": p.project_id,
                "project_name": p.project_name,
                "budget": p.budget,
                "status": p.status,
                "start_date": p.start_date.isoformat() if p.start_date else None,
                "category": p.category,
            }
            for p in planned
        ],
        "message": f"Found {len(planned)} planned project(s) for circuit {circuit_id} totaling ${total_budget:,.0f}."
    }


def analyze_investment_effectiveness(
    circuit_id: str,
    incidents_last_6mo: int = 0,
    is_top_10_worst: bool = False,
    is_repeat_offender: bool = False,
    trend_direction: str = "stable",
    performance_rank: Optional[int] = None,
) -> dict[str, Any]:
    """
    Analyze if investment in a circuit has been effective.
    
    Args:
        circuit_id: The circuit ID
        incidents_last_6mo: Number of incidents in last 6 months
        is_top_10_worst: Is this a top 10 worst performer?
        is_repeat_offender: Has 3+ incidents in 6 months?
        trend_direction: improving, stable, or degrading
        performance_rank: Current performance rank (1=worst)
        
    Returns:
        Dictionary with effectiveness analysis
    """
    # Create a minimal circuit analysis for context
    from ..models import CircuitAnalysis
    
    circuit_analysis = CircuitAnalysis(
        circuit_id=circuit_id,
        substation=circuit_id.split("-")[0] if "-" in circuit_id else circuit_id[:2],
        incidents_last_6mo=incidents_last_6mo,
        is_top_10_worst=is_top_10_worst,
        is_repeat_offender=is_repeat_offender,
        trend_direction=trend_direction,
        performance_rank=performance_rank,
    )
    
    # Analyze
    analyzer = CapitalProjectsAnalyzer()
    result = analyzer.analyze_circuit_investment(circuit_id, circuit_analysis)
    
    return {
        "circuit_id": circuit_id,
        "total_investment": result.total_investment,
        "investment_count": result.investment_count,
        "effectiveness_score": result.effectiveness_score,
        "investment_effective": result.investment_effective,
        "invested_but_failing": result.invested_but_failing,
        "needs_additional_investment": result.needs_additional_investment,
        "has_planned_investment": result.has_planned_investment,
        "recommendation": result.recommendation,
    }


# Tool definitions for Copilot SDK

QUERY_INVESTMENTS_TOOL = {
    "name": "query_circuit_investments",
    "description": (
        "Query the investment history for a specific circuit. Returns completed "
        "and planned capital projects, total dollars invested, and summary."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "circuit_id": {
                "type": "string",
                "description": "The circuit ID to query (e.g., '5U-8K6')"
            }
        },
        "required": ["circuit_id"]
    }
}

CHECK_PROJECTS_TOOL = {
    "name": "check_planned_projects",
    "description": (
        "Check if there are planned capital projects coming for a circuit. "
        "Returns project details, budgets, and expected start dates."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "circuit_id": {
                "type": "string",
                "description": "The circuit ID to query (e.g., '5U-8K6')"
            }
        },
        "required": ["circuit_id"]
    }
}

ANALYZE_EFFECTIVENESS_TOOL = {
    "name": "analyze_investment_effectiveness",
    "description": (
        "Analyze if past investment in a circuit has been effective. "
        "Identifies 'invested but failing' situations where money was spent "
        "but the circuit is still underperforming."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "circuit_id": {
                "type": "string",
                "description": "The circuit ID to analyze"
            },
            "incidents_last_6mo": {
                "type": "integer",
                "description": "Number of incidents in last 6 months",
                "default": 0
            },
            "is_top_10_worst": {
                "type": "boolean",
                "description": "Is this a top 10 worst performer?",
                "default": False
            },
            "is_repeat_offender": {
                "type": "boolean",
                "description": "Has 3+ incidents in 6 months?",
                "default": False
            },
            "trend_direction": {
                "type": "string",
                "enum": ["improving", "stable", "degrading"],
                "description": "Performance trend",
                "default": "stable"
            },
            "performance_rank": {
                "type": "integer",
                "description": "Current performance rank (1=worst)"
            }
        },
        "required": ["circuit_id"]
    }
}

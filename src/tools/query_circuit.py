"""Custom tool: Query circuit history from Fabric Lakehouse."""

import os
import json
from datetime import datetime
from typing import Any, Optional


def query_circuit_history(
    circuit_id: str,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    limit: int = 50
) -> dict[str, Any]:
    """
    Query historical incidents for a specific circuit.
    
    Args:
        circuit_id: The circuit ID to query (e.g., "5U-8K6")
        start_date: Optional start date filter (ISO format)
        end_date: Optional end date filter (ISO format)
        limit: Maximum number of records to return
        
    Returns:
        Dictionary containing:
        - circuit_id: The queried circuit
        - incidents: List of historical incidents
        - stats: Aggregated statistics for the circuit
        - dashboard_url: Link to Power BI dashboard
    """
    # Check if running in simulation mode
    simulation_mode = os.getenv("SIMULATION_MODE", "true").lower() == "true"
    
    if simulation_mode:
        return _query_local(circuit_id, start_date, end_date, limit)
    else:
        return _query_fabric(circuit_id, start_date, end_date, limit)


def _query_local(
    circuit_id: str,
    start_date: Optional[str],
    end_date: Optional[str],
    limit: int
) -> dict[str, Any]:
    """Query from local JSON storage for simulation."""
    storage_path = os.path.join(
        os.path.dirname(__file__),
        "..", "..", "data", "incidents_store.json"
    )
    storage_path = os.path.normpath(storage_path)
    
    # Load stored incidents
    incidents = []
    if os.path.exists(storage_path):
        try:
            with open(storage_path, "r") as f:
                all_incidents = json.load(f)
            # Filter by circuit
            incidents = [i for i in all_incidents if i.get("circuit") == circuit_id]
        except (json.JSONDecodeError, FileNotFoundError):
            incidents = []
    
    # Also check sample data
    sample_path = os.path.join(
        os.path.dirname(__file__),
        "..", "..", "data", "sample_outages.csv"
    )
    sample_path = os.path.normpath(sample_path)
    
    if os.path.exists(sample_path) and not incidents:
        import pandas as pd
        try:
            df = pd.read_csv(sample_path)
            circuit_df = df[df["CIRCUIT"] == circuit_id]
            for _, row in circuit_df.iterrows():
                incidents.append(row.to_dict())
        except Exception:
            pass
    
    # Apply date filters if provided
    if start_date or end_date:
        filtered = []
        for i in incidents:
            creation = i.get("creation_time") or i.get("CREATION_TIME")
            if creation:
                try:
                    if isinstance(creation, str):
                        dt = datetime.fromisoformat(creation.replace(" ", "T"))
                    else:
                        dt = creation
                    
                    if start_date and dt < datetime.fromisoformat(start_date):
                        continue
                    if end_date and dt > datetime.fromisoformat(end_date):
                        continue
                    filtered.append(i)
                except ValueError:
                    filtered.append(i)
            else:
                filtered.append(i)
        incidents = filtered
    
    # Limit results
    incidents = incidents[:limit]
    
    # Calculate statistics
    stats = _calculate_circuit_stats(incidents, circuit_id)
    
    # Generate dashboard URL
    dashboard_base = os.getenv(
        "POWERBI_DASHBOARD_URL",
        "https://app.powerbi.com/groups/me/reports/utility-outages"
    )
    dashboard_url = f"{dashboard_base}?filter=circuit eq '{circuit_id}'"
    
    return {
        "circuit_id": circuit_id,
        "incidents": incidents,
        "incident_count": len(incidents),
        "stats": stats,
        "dashboard_url": dashboard_url,
        "mode": "simulation"
    }


def _query_fabric(
    circuit_id: str,
    start_date: Optional[str],
    end_date: Optional[str],
    limit: int
) -> dict[str, Any]:
    """Query from Fabric Lakehouse using SQL endpoint."""
    try:
        # In production, this would use Fabric SQL endpoint or Spark
        # For now, return a placeholder
        return {
            "circuit_id": circuit_id,
            "incidents": [],
            "incident_count": 0,
            "stats": {},
            "dashboard_url": "",
            "mode": "fabric",
            "error": "Fabric query not yet implemented - use simulation mode"
        }
    except Exception as e:
        return {
            "circuit_id": circuit_id,
            "incidents": [],
            "error": str(e)
        }


def _calculate_circuit_stats(incidents: list[dict], circuit_id: str) -> dict[str, Any]:
    """Calculate aggregated statistics for a circuit."""
    if not incidents:
        return {
            "total_incidents": 0,
            "total_customers_affected": 0,
            "total_customer_minutes": 0,
            "avg_restoration_time_minutes": 0,
            "most_common_cause": None,
            "priority_breakdown": {}
        }
    
    total_customers = 0
    total_minutes = 0
    causes = {}
    priorities = {}
    restoration_times = []
    
    for i in incidents:
        # Handle both dict formats (from JSON and CSV)
        customers = i.get("customers_affected") or i.get("CUSTOMERS") or 0
        minutes = i.get("customer_minutes") or i.get("CUSTOMER_MINUTES") or 0
        cause = i.get("cause_code") or i.get("CAUSE_CODE") or "Unknown"
        priority = i.get("job_priority") or i.get("JOB_PRIORITY") or "Unknown"
        lag = i.get("lag_duration") or i.get("LAG_DURATION") or 0
        
        total_customers += int(customers) if customers else 0
        total_minutes += int(minutes) if minutes else 0
        causes[cause] = causes.get(cause, 0) + 1
        priorities[priority] = priorities.get(priority, 0) + 1
        if lag:
            restoration_times.append(float(lag))
    
    most_common_cause = max(causes, key=causes.get) if causes else None
    avg_restoration = sum(restoration_times) / len(restoration_times) if restoration_times else 0
    
    return {
        "total_incidents": len(incidents),
        "total_customers_affected": total_customers,
        "total_customer_minutes": total_minutes,
        "avg_restoration_time_hours": round(avg_restoration, 2),
        "most_common_cause": most_common_cause,
        "cause_breakdown": causes,
        "priority_breakdown": priorities
    }


# Tool definition for Copilot SDK registration
TOOL_DEFINITION = {
    "name": "query_circuit_history",
    "description": "Query historical incidents for a specific circuit. Returns past incidents, statistics, and a link to the Power BI dashboard.",
    "parameters": {
        "type": "object",
        "properties": {
            "circuit_id": {
                "type": "string",
                "description": "The circuit ID to query (e.g., '5U-8K6')"
            },
            "start_date": {
                "type": "string",
                "description": "Optional start date filter (ISO format: YYYY-MM-DD)"
            },
            "end_date": {
                "type": "string",
                "description": "Optional end date filter (ISO format: YYYY-MM-DD)"
            },
            "limit": {
                "type": "integer",
                "description": "Maximum number of records to return",
                "default": 50
            }
        },
        "required": ["circuit_id"]
    }
}

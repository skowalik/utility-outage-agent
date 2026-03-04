"""Custom tool: Parse outage email content."""

from typing import Any

from ..email_parser import parse_html_table, parse_csv_file, extract_high_priority_incidents
from ..models import OutageIncident


def parse_outage_email(content: str, content_type: str = "html") -> dict[str, Any]:
    """
    Parse an outage report email and extract structured incident data.
    
    This tool is used by the Copilot SDK agent to process incoming
    outage report emails from Acme Power's monitoring system.
    
    Args:
        content: The email content (HTML or file path to CSV)
        content_type: "html" for HTML email body, "csv" for CSV file path
        
    Returns:
        Dictionary containing:
        - incidents: List of parsed incident dictionaries
        - high_priority: List of high-priority incidents requiring alerts
        - summary: Brief summary of the parsing results
    """
    # Parse based on content type
    if content_type == "csv":
        incidents = parse_csv_file(content)
    else:
        incidents = parse_html_table(content)
    
    # Identify high-priority incidents
    high_priority = extract_high_priority_incidents(incidents)
    
    # Generate summary
    total_customers = sum(i.customers_affected for i in incidents)
    total_minutes = sum(i.customer_minutes for i in incidents)
    
    circuits_affected = set(i.circuit for i in incidents)
    priority_breakdown = {}
    for i in incidents:
        priority_breakdown[i.job_priority] = priority_breakdown.get(i.job_priority, 0) + 1
    
    summary = (
        f"Parsed {len(incidents)} incidents affecting {len(circuits_affected)} circuits. "
        f"Total customers affected: {total_customers:,}. "
        f"Total customer-minutes: {total_minutes:,}. "
        f"Priority breakdown: {priority_breakdown}. "
        f"High-priority alerts: {len(high_priority)}."
    )
    
    return {
        "incidents": [i.model_dump() for i in incidents],
        "high_priority": [i.model_dump() for i in high_priority],
        "summary": summary,
        "stats": {
            "total_incidents": len(incidents),
            "total_customers": total_customers,
            "total_customer_minutes": total_minutes,
            "circuits_affected": list(circuits_affected),
            "priority_breakdown": priority_breakdown,
            "high_priority_count": len(high_priority),
        }
    }


# Tool definition for Copilot SDK registration
TOOL_DEFINITION = {
    "name": "parse_outage_email",
    "description": "Parse a Acme Power outage report email and extract structured incident data. Returns incidents, high-priority alerts, and summary statistics.",
    "parameters": {
        "type": "object",
        "properties": {
            "content": {
                "type": "string",
                "description": "The email content (HTML body) or path to CSV file"
            },
            "content_type": {
                "type": "string",
                "enum": ["html", "csv"],
                "description": "Type of content being parsed",
                "default": "html"
            }
        },
        "required": ["content"]
    }
}

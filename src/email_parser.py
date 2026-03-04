"""Parse outage report emails into structured data."""

import re
from datetime import datetime
from typing import Optional
from bs4 import BeautifulSoup
import pandas as pd

from .models import OutageIncident


# Column mapping from email HTML to model fields
COLUMN_MAPPING = {
    "DIV": "division",
    "CAD JOB NUMBER": "cad_job_number",
    "INCIDENT_ID": "incident_id",
    "CREATION_TIME": "creation_time",
    "ENERGIZED_TIME": "energized_time",
    "CIRCUIT": "circuit",
    "LEAD CALL LOCATION": "lead_call_location",
    "DEVICE ADDRESS": "device_address",
    "REPAIR CATEGORY": "repair_category",
    "JOB PRIORITY": "job_priority",
    "CAUSE CODE": "cause_code",
    "OCCURRENCE (EFFECT)": "occurrence_effect",
    "DAMAGE DESCRIPTION": "damage_description",
    "REPAIR DESCRIPTION": "repair_description",
    "CUSTOMERS": "customers_affected",
    "CUSTOMER MINUTES": "customer_minutes",
    "LAG DUR.": "lag_duration",
}


def parse_datetime(value: str) -> Optional[datetime]:
    """Parse datetime string from various formats."""
    if not value or pd.isna(value):
        return None
    
    formats = [
        "%m/%d/%Y %I:%M:%S %p",  # 10/29/2025 3:03:41 PM
        "%m/%d/%Y %H:%M:%S",     # 10/29/2025 15:03:41
        "%Y-%m-%d %H:%M:%S",     # 2025-10-29 15:03:41
        "%Y-%m-%dT%H:%M:%S",     # ISO format
    ]
    
    for fmt in formats:
        try:
            return datetime.strptime(str(value).strip(), fmt)
        except ValueError:
            continue
    return None


def parse_number(value: str, default: float = 0.0) -> float:
    """Parse numeric value, handling commas and empty strings."""
    if not value or pd.isna(value):
        return default
    try:
        # Remove commas and whitespace
        cleaned = str(value).replace(",", "").strip()
        return float(cleaned)
    except ValueError:
        return default


def parse_html_table(html_content: str) -> list[OutageIncident]:
    """
    Parse an HTML email containing an outage report table.
    
    Args:
        html_content: Raw HTML string from the email
        
    Returns:
        List of OutageIncident objects
    """
    soup = BeautifulSoup(html_content, "lxml")
    
    # Find the main data table (usually the largest table with headers)
    tables = soup.find_all("table")
    if not tables:
        raise ValueError("No tables found in HTML content")
    
    # Find table with expected headers
    data_table = None
    for table in tables:
        headers = [th.get_text(strip=True).upper() for th in table.find_all("th")]
        if "CIRCUIT" in headers or "INCIDENT_ID" in headers:
            data_table = table
            break
    
    if data_table is None:
        # Fall back to largest table
        data_table = max(tables, key=lambda t: len(t.find_all("tr")))
    
    # Extract headers
    header_row = data_table.find("tr")
    headers = []
    for cell in header_row.find_all(["th", "td"]):
        header_text = cell.get_text(strip=True).upper()
        headers.append(header_text)
    
    # Extract data rows
    incidents = []
    for row in data_table.find_all("tr")[1:]:  # Skip header row
        cells = row.find_all(["td", "th"])
        if len(cells) < len(headers):
            continue
        
        row_data = {}
        for i, cell in enumerate(cells):
            if i < len(headers):
                header = headers[i]
                value = cell.get_text(strip=True)
                
                # Map to model field name
                field_name = COLUMN_MAPPING.get(header, header.lower().replace(" ", "_"))
                row_data[field_name] = value
        
        # Convert to OutageIncident
        try:
            incident = OutageIncident(
                incident_id=row_data.get("incident_id", ""),
                cad_job_number=row_data.get("cad_job_number", ""),
                circuit=row_data.get("circuit", ""),
                division=int(parse_number(row_data.get("division", "0"))),
                creation_time=parse_datetime(row_data.get("creation_time", "")),
                energized_time=parse_datetime(row_data.get("energized_time", "")),
                lead_call_location=row_data.get("lead_call_location", ""),
                device_address=row_data.get("device_address") or None,
                repair_category=row_data.get("repair_category", ""),
                job_priority=row_data.get("job_priority", ""),
                cause_code=row_data.get("cause_code", ""),
                occurrence_effect=row_data.get("occurrence_effect") or None,
                damage_description=row_data.get("damage_description") or None,
                repair_description=row_data.get("repair_description") or None,
                customers_affected=int(parse_number(row_data.get("customers_affected", "0"))),
                customer_minutes=int(parse_number(row_data.get("customer_minutes", "0"))),
                lag_duration=parse_number(row_data.get("lag_duration", "0")),
            )
            incidents.append(incident)
        except Exception as e:
            # Log but continue parsing other rows
            print(f"Warning: Failed to parse row: {e}")
            continue
    
    return incidents


def parse_csv_file(file_path: str) -> list[OutageIncident]:
    """
    Parse a CSV file containing outage data.
    
    Args:
        file_path: Path to the CSV file
        
    Returns:
        List of OutageIncident objects
    """
    df = pd.read_csv(file_path)
    
    incidents = []
    for _, row in df.iterrows():
        try:
            incident = OutageIncident(
                incident_id=str(row.get("INCIDENT_ID", "")),
                cad_job_number=str(row.get("CAD_JOB_NUMBER", "")),
                circuit=str(row.get("CIRCUIT", "")),
                division=int(parse_number(str(row.get("DIV", "0")))),
                creation_time=parse_datetime(str(row.get("CREATION_TIME", ""))),
                energized_time=parse_datetime(str(row.get("ENERGIZED_TIME", ""))),
                lead_call_location=str(row.get("LEAD_CALL_LOCATION", "")),
                device_address=str(row.get("DEVICE_ADDRESS", "")) or None,
                repair_category=str(row.get("REPAIR_CATEGORY", "")),
                job_priority=str(row.get("JOB_PRIORITY", "")),
                cause_code=str(row.get("CAUSE_CODE", "")),
                occurrence_effect=str(row.get("OCCURRENCE_EFFECT", "")) or None,
                damage_description=str(row.get("DAMAGE_DESCRIPTION", "")) or None,
                repair_description=str(row.get("REPAIR_DESCRIPTION", "")) or None,
                customers_affected=int(parse_number(str(row.get("CUSTOMERS", "0")))),
                customer_minutes=int(parse_number(str(row.get("CUSTOMER_MINUTES", "0")))),
                lag_duration=parse_number(str(row.get("LAG_DURATION", "0"))),
            )
            incidents.append(incident)
        except Exception as e:
            print(f"Warning: Failed to parse row: {e}")
            continue
    
    return incidents


def extract_high_priority_incidents(
    incidents: list[OutageIncident],
    min_customers: int = 100,
    priority_codes: list[str] = None
) -> list[OutageIncident]:
    """
    Filter incidents that meet high-priority alert criteria.
    
    Args:
        incidents: List of all incidents
        min_customers: Minimum customers affected threshold
        priority_codes: List of priority codes to filter (default: ["B"])
        
    Returns:
        List of high-priority incidents
    """
    if priority_codes is None:
        priority_codes = ["B"]
    
    high_priority = []
    for incident in incidents:
        if incident.job_priority in priority_codes or incident.customers_affected >= min_customers:
            high_priority.append(incident)
    
    return high_priority

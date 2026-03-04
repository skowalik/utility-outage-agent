"""PDF Parser using Azure Document Intelligence.

Extracts outage data tables from PDF attachments in emails.
"""

import os
from typing import Optional
from datetime import datetime

from azure.ai.documentintelligence import DocumentIntelligenceClient
from azure.ai.documentintelligence.models import AnalyzeDocumentRequest
from azure.identity import AzureCliCredential
from dotenv import load_dotenv

from .models import OutageIncident

load_dotenv()


class PDFParser:
    """Parse outage report PDFs using Azure Document Intelligence."""
    
    def __init__(self, endpoint: Optional[str] = None):
        """
        Initialize PDF parser.
        
        Args:
            endpoint: Document Intelligence endpoint URL
        """
        self.endpoint = endpoint or os.getenv(
            "DOC_INTELLIGENCE_ENDPOINT",
            "https://your-doc-intelligence.cognitiveservices.azure.com/"
        )
        # Ensure we use custom subdomain for Azure AD auth
        if "eastus.api.cognitive" in self.endpoint:
            self.endpoint = "https://your-doc-intelligence.cognitiveservices.azure.com/"
        
        self.credential = AzureCliCredential()
        self._client = None
    
    @property
    def client(self) -> DocumentIntelligenceClient:
        """Lazy-load the Document Intelligence client."""
        if self._client is None:
            self._client = DocumentIntelligenceClient(
                endpoint=self.endpoint,
                credential=self.credential
            )
        return self._client
    
    def parse_pdf_file(self, pdf_path: str) -> list[OutageIncident]:
        """
        Parse outage incidents from a PDF file.
        
        Args:
            pdf_path: Path to PDF file
            
        Returns:
            List of OutageIncident objects
        """
        with open(pdf_path, "rb") as f:
            return self.parse_pdf_bytes(f.read())
    
    def parse_pdf_bytes(self, pdf_bytes: bytes) -> list[OutageIncident]:
        """
        Parse outage incidents from PDF bytes.
        
        Args:
            pdf_bytes: Raw PDF content
            
        Returns:
            List of OutageIncident objects
        """
        # Analyze the PDF
        poller = self.client.begin_analyze_document(
            "prebuilt-layout",
            body=AnalyzeDocumentRequest(bytes_source=pdf_bytes)
        )
        result = poller.result()
        
        incidents = []
        
        # Process each table found
        if result.tables:
            for table in result.tables:
                incidents.extend(self._parse_table(table))
        
        return incidents
    
    def _parse_table(self, table) -> list[OutageIncident]:
        """Parse a single table into OutageIncident objects."""
        # Build row data
        rows = {}
        for cell in table.cells:
            r, c = cell.row_index, cell.column_index
            if r not in rows:
                rows[r] = {}
            rows[r][c] = cell.content.strip() if cell.content else ""
        
        # Find header row and map columns
        header_row = rows.get(0, {})
        column_map = self._map_columns(header_row)
        
        if not column_map:
            return []
        
        incidents = []
        
        # Parse data rows (skip header)
        for row_idx in sorted(rows.keys())[1:]:
            row = rows[row_idx]
            incident = self._parse_row(row, column_map)
            if incident:
                incidents.append(incident)
        
        return incidents
    
    def _map_columns(self, header_row: dict) -> dict:
        """Map header names to column indices."""
        column_map = {}
        
        # Known header variations
        mappings = {
            "incident_id": ["INCIDENT ID", "INCIDENT", "CAD JOB NUMBER", "JOB NUMBER"],
            "cad_job": ["CAD JOB NUMBER", "JOB NUMBER", "CAD JOB"],
            "circuit": ["CIRCUIT", "CKT", "CIRCUIT ID"],
            "division": ["DIV", "DIVISION"],
            "creation_time": ["CREATION TIME", "CREATED", "DATE", "TIME"],
            "repair_category": ["REPAIR CATEGORY", "CATEGORY", "REPAIR"],
            "job_priority": ["JOB PRIORITY", "PRIORITY", "PRI"],
            "cause_code": ["CAUSE CODE", "CAUSE"],
            "customers": ["CUSTOMERS", "CUST", "CUST AFFECTED"],
            "customer_minutes": ["CUSTOMER MINUTES", "CUST MIN", "MINUTES"],
            "lead_call_location": ["LEAD CALL LOCATION", "LOCATION", "ADDRESS"],
        }
        
        for col_idx, header in header_row.items():
            header_upper = header.upper().strip()
            for field, variations in mappings.items():
                if any(v in header_upper for v in variations):
                    column_map[field] = col_idx
                    break
        
        return column_map
    
    def _parse_row(self, row: dict, column_map: dict) -> Optional[OutageIncident]:
        """Parse a single row into an OutageIncident."""
        try:
            # Get circuit - required field
            circuit_col = column_map.get("circuit")
            if circuit_col is None or circuit_col not in row:
                return None
            
            circuit = row[circuit_col].strip()
            if not circuit or circuit.upper() in ["CIRCUIT", "CKT", ""]:
                return None
            
            # Parse incident ID
            incident_id = row.get(column_map.get("incident_id", -1), "")
            if not incident_id:
                incident_id = f"PDF-{datetime.now().strftime('%Y%m%d')}-{circuit}"
            
            # Parse CAD job number (might be same as incident_id)
            cad_job = row.get(column_map.get("cad_job", -1), "") or incident_id
            
            # Parse division (default to 2)
            div_str = row.get(column_map.get("division", -1), "2")
            try:
                division = int(div_str) if div_str.isdigit() else 2
            except:
                division = 2
            
            # Parse creation time
            creation_time_str = row.get(column_map.get("creation_time", -1), "")
            creation_time = self._parse_datetime(creation_time_str) or datetime.now()
            
            # Parse customers
            customers_str = row.get(column_map.get("customers", -1), "0")
            customers = self._parse_int(customers_str)
            
            # Parse customer minutes
            minutes_str = row.get(column_map.get("customer_minutes", -1), "0")
            customer_minutes = self._parse_int(minutes_str)
            
            # Parse other fields
            repair_category = row.get(column_map.get("repair_category", -1), "Unknown")
            job_priority = row.get(column_map.get("job_priority", -1), "S")
            cause_code = row.get(column_map.get("cause_code", -1), "Unknown")
            location = row.get(column_map.get("lead_call_location", -1), "")
            
            # Extract substation from circuit ID
            substation = circuit.split("-")[0] if "-" in circuit else circuit[:2]
            
            return OutageIncident(
                incident_id=incident_id,
                cad_job_number=cad_job,
                circuit=circuit,
                substation=substation,
                division=division,
                creation_time=creation_time,
                repair_category=repair_category or "Unknown",
                job_priority=job_priority or "S",
                cause_code=cause_code or "Unknown",
                customers_affected=customers,
                customer_minutes=customer_minutes,
                lead_call_location=location or "Unknown",
            )
            
        except Exception as e:
            print(f"Warning: Failed to parse row: {e}")
            return None
    
    def _parse_datetime(self, dt_str: str) -> Optional[datetime]:
        """Parse datetime from various formats."""
        if not dt_str:
            return None
        
        formats = [
            "%m/%d/%Y %H:%M:%S",
            "%m/%d/%Y %H:%M",
            "%Y-%m-%d %H:%M:%S",
            "%Y-%m-%d",
        ]
        
        for fmt in formats:
            try:
                return datetime.strptime(dt_str.strip()[:19], fmt)
            except ValueError:
                continue
        
        return None
    
    def _parse_int(self, value: str) -> int:
        """Parse integer from string, handling commas."""
        try:
            # Remove commas and whitespace
            clean = value.replace(",", "").replace(" ", "").strip()
            return int(float(clean)) if clean else 0
        except (ValueError, TypeError):
            return 0


# Convenience function
def parse_pdf_file(pdf_path: str) -> list[OutageIncident]:
    """Parse outage incidents from a PDF file."""
    parser = PDFParser()
    return parser.parse_pdf_file(pdf_path)

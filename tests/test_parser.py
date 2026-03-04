"""Tests for the email parser module."""

import pytest
from datetime import datetime
import os
import sys

# Add src to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

from src.email_parser import (
    parse_datetime,
    parse_number,
    parse_csv_file,
    extract_high_priority_incidents,
)
from src.models import OutageIncident


class TestParseDatetime:
    """Tests for datetime parsing."""
    
    def test_parse_standard_format(self):
        result = parse_datetime("10/29/2025 3:03:41 PM")
        assert result is not None
        assert result.year == 2025
        assert result.month == 10
        assert result.day == 29
    
    def test_parse_iso_format(self):
        result = parse_datetime("2025-10-29 15:03:41")
        assert result is not None
        assert result.hour == 15
    
    def test_parse_empty_string(self):
        result = parse_datetime("")
        assert result is None
    
    def test_parse_none(self):
        result = parse_datetime(None)
        assert result is None


class TestParseNumber:
    """Tests for number parsing."""
    
    def test_parse_integer(self):
        assert parse_number("42") == 42.0
    
    def test_parse_with_commas(self):
        assert parse_number("10,297") == 10297.0
    
    def test_parse_float(self):
        assert parse_number("206.6") == 206.6
    
    def test_parse_empty(self):
        assert parse_number("") == 0.0
    
    def test_parse_with_default(self):
        assert parse_number("", default=100) == 100


class TestParseCSV:
    """Tests for CSV file parsing."""
    
    @pytest.fixture
    def sample_csv_path(self):
        return os.path.join(
            os.path.dirname(__file__),
            '..', 'data', 'sample_outages.csv'
        )
    
    def test_parse_sample_file(self, sample_csv_path):
        if not os.path.exists(sample_csv_path):
            pytest.skip("Sample CSV file not found")
        
        incidents = parse_csv_file(sample_csv_path)
        
        assert len(incidents) > 0
        assert all(isinstance(i, OutageIncident) for i in incidents)
    
    def test_incident_fields(self, sample_csv_path):
        if not os.path.exists(sample_csv_path):
            pytest.skip("Sample CSV file not found")
        
        incidents = parse_csv_file(sample_csv_path)
        first = incidents[0]
        
        assert first.incident_id.startswith("ESD-")
        assert first.circuit is not None
        assert first.division in [1, 2, 3, 4, 5]
        assert first.job_priority in ["B", "S", "PI"]


class TestHighPriorityFilter:
    """Tests for high-priority incident filtering."""
    
    @pytest.fixture
    def sample_incidents(self):
        return [
            OutageIncident(
                incident_id="ESD-001",
                cad_job_number="123",
                circuit="5U-8K6",
                division=2,
                creation_time=datetime.now(),
                lead_call_location="Test Location",
                repair_category="Branchline",
                job_priority="B",
                cause_code="Test Cause",
                customers_affected=50,
                customer_minutes=500,
            ),
            OutageIncident(
                incident_id="ESD-002",
                cad_job_number="124",
                circuit="5U-8K7",
                division=2,
                creation_time=datetime.now(),
                lead_call_location="Test Location 2",
                repair_category="Transformer",
                job_priority="S",
                cause_code="Test Cause 2",
                customers_affected=150,
                customer_minutes=1500,
            ),
            OutageIncident(
                incident_id="ESD-003",
                cad_job_number="125",
                circuit="5U-8K8",
                division=2,
                creation_time=datetime.now(),
                lead_call_location="Test Location 3",
                repair_category="Secondary",
                job_priority="PI",
                cause_code="Test Cause 3",
                customers_affected=10,
                customer_minutes=100,
            ),
        ]
    
    def test_filter_by_priority(self, sample_incidents):
        result = extract_high_priority_incidents(
            sample_incidents,
            min_customers=1000,
            priority_codes=["B"]
        )
        
        assert len(result) == 1
        assert result[0].job_priority == "B"
    
    def test_filter_by_customers(self, sample_incidents):
        result = extract_high_priority_incidents(
            sample_incidents,
            min_customers=100,
            priority_codes=[]
        )
        
        assert len(result) == 1
        assert result[0].customers_affected == 150
    
    def test_filter_combined(self, sample_incidents):
        result = extract_high_priority_incidents(
            sample_incidents,
            min_customers=100,
            priority_codes=["B"]
        )
        
        # Should include B priority (50 customers) AND high customer count (150)
        assert len(result) == 2


if __name__ == "__main__":
    pytest.main([__file__, "-v"])

"""Tests for the Utility Outage Agent."""

import pytest
import asyncio
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

from src.agent import UtilityOutageAgent


class TestUtilityOutageAgent:
    """Tests for the main agent class."""
    
    @pytest.fixture
    def agent(self):
        return UtilityOutageAgent(simulation_mode=True)
    
    def test_agent_initialization(self, agent):
        assert agent.simulation_mode is True
        assert len(agent.tools) == 3
        assert "parse_outage_email" in agent.tools
        assert "store_incident" in agent.tools
        assert "query_circuit_history" in agent.tools
    
    def test_tool_definitions(self, agent):
        definitions = agent.get_tool_definitions()
        
        assert len(definitions) == 3
        assert all("name" in d for d in definitions)
        assert all("description" in d for d in definitions)
        assert all("parameters" in d for d in definitions)
    
    @pytest.mark.asyncio
    async def test_process_csv_file(self, agent):
        sample_csv = os.path.join(
            os.path.dirname(__file__),
            '..', 'data', 'sample_outages.csv'
        )
        
        if not os.path.exists(sample_csv):
            pytest.skip("Sample CSV not found")
        
        result = await agent.process_email(sample_csv, content_type="csv")
        
        assert "parse_result" in result
        assert "store_result" in result
        assert result["parse_result"]["stats"]["total_incidents"] > 0
    
    @pytest.mark.asyncio
    async def test_query_circuit(self, agent):
        # First process some data
        sample_csv = os.path.join(
            os.path.dirname(__file__),
            '..', 'data', 'sample_outages.csv'
        )
        
        if not os.path.exists(sample_csv):
            pytest.skip("Sample CSV not found")
        
        await agent.process_email(sample_csv, content_type="csv")
        
        # Then query a circuit
        result = await agent.query_circuit("7ZM-832")
        
        assert result["circuit_id"] == "7ZM-832"
        assert "dashboard_url" in result


class TestAlertConfig:
    """Tests for alert configuration."""
    
    def test_default_config(self):
        agent = UtilityOutageAgent(simulation_mode=True)
        
        assert agent.alert_config.min_customers_affected == 100
        assert "B" in agent.alert_config.priority_codes


if __name__ == "__main__":
    pytest.main([__file__, "-v"])

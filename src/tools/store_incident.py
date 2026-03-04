"""Custom tool: Store incident data to Fabric Lakehouse."""

import os
from datetime import datetime
from typing import Any
import json

# For local simulation, we'll use file-based storage
# In production, this would use azure-storage-file-datalake and deltalake


def store_incident(incidents: list[dict], mode: str = "append") -> dict[str, Any]:
    """
    Store outage incidents to the Fabric Lakehouse.
    
    In simulation mode, stores to local Parquet/JSON files.
    In production mode, writes to OneLake Delta tables.
    
    Args:
        incidents: List of incident dictionaries to store
        mode: "append" to add new records, "overwrite" to replace
        
    Returns:
        Dictionary with storage results and any errors
    """
    # Check if running in simulation mode
    simulation_mode = os.getenv("SIMULATION_MODE", "true").lower() == "true"
    
    if simulation_mode:
        return _store_local(incidents, mode)
    else:
        return _store_fabric(incidents, mode)


def _store_local(incidents: list[dict], mode: str) -> dict[str, Any]:
    """Store incidents to local JSON file for simulation."""
    storage_path = os.path.join(
        os.path.dirname(__file__), 
        "..", "..", "data", "incidents_store.json"
    )
    storage_path = os.path.normpath(storage_path)
    
    # Load existing data if appending
    existing = []
    if mode == "append" and os.path.exists(storage_path):
        try:
            with open(storage_path, "r") as f:
                existing = json.load(f)
        except (json.JSONDecodeError, FileNotFoundError):
            existing = []
    
    # Add new incidents
    if mode == "append":
        # Deduplicate by incident_id
        existing_ids = {i.get("incident_id") for i in existing}
        new_incidents = [i for i in incidents if i.get("incident_id") not in existing_ids]
        all_incidents = existing + new_incidents
    else:
        all_incidents = incidents
        new_incidents = incidents
    
    # Write to file
    with open(storage_path, "w") as f:
        json.dump(all_incidents, f, indent=2, default=str)
    
    return {
        "success": True,
        "mode": "simulation",
        "storage_path": storage_path,
        "records_written": len(new_incidents),
        "total_records": len(all_incidents),
        "message": f"Stored {len(new_incidents)} new incidents (simulation mode)"
    }


def _store_fabric(incidents: list[dict], mode: str) -> dict[str, Any]:
    """Store incidents to Fabric Lakehouse via OneLake."""
    try:
        import pandas as pd
        from azure.identity import DefaultAzureCredential
        from azure.storage.filedatalake import DataLakeServiceClient
        
        # Get Fabric configuration from environment
        workspace_id = os.getenv("FABRIC_WORKSPACE_ID")
        lakehouse_id = os.getenv("FABRIC_LAKEHOUSE_ID")
        
        if not workspace_id or not lakehouse_id:
            return {
                "success": False,
                "error": "FABRIC_WORKSPACE_ID and FABRIC_LAKEHOUSE_ID must be set"
            }
        
        # Convert to DataFrame
        df = pd.DataFrame(incidents)
        
        # Connect to OneLake
        credential = DefaultAzureCredential()
        service_client = DataLakeServiceClient(
            account_url="https://onelake.dfs.fabric.microsoft.com",
            credential=credential
        )
        
        # Write as Parquet to Tables folder
        container_name = workspace_id
        file_path = f"{lakehouse_id}/Tables/outage_incidents"
        
        # For Delta Lake, we'd use deltalake library
        # This is simplified for the example
        parquet_buffer = df.to_parquet(index=False)
        
        file_system_client = service_client.get_file_system_client(container_name)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        file_client = file_system_client.get_file_client(f"{file_path}/part_{timestamp}.parquet")
        file_client.upload_data(parquet_buffer, overwrite=True)
        
        return {
            "success": True,
            "mode": "fabric",
            "workspace_id": workspace_id,
            "lakehouse_id": lakehouse_id,
            "records_written": len(incidents),
            "message": f"Stored {len(incidents)} incidents to Fabric Lakehouse"
        }
        
    except ImportError as e:
        return {
            "success": False,
            "error": f"Missing required package: {e}"
        }
    except Exception as e:
        return {
            "success": False,
            "error": str(e)
        }


# Tool definition for Copilot SDK registration
TOOL_DEFINITION = {
    "name": "store_incident",
    "description": "Store outage incidents to the Fabric Lakehouse. Supports append and overwrite modes.",
    "parameters": {
        "type": "object",
        "properties": {
            "incidents": {
                "type": "array",
                "items": {"type": "object"},
                "description": "List of incident objects to store"
            },
            "mode": {
                "type": "string",
                "enum": ["append", "overwrite"],
                "description": "Storage mode - append adds new records, overwrite replaces all",
                "default": "append"
            }
        },
        "required": ["incidents"]
    }
}

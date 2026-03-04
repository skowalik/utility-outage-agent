"""Microsoft Fabric / OneLake client for data storage."""

import os
from datetime import datetime
from typing import Optional, Any
import json

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
from azure.identity import DefaultAzureCredential, ClientSecretCredential
from azure.storage.filedatalake import DataLakeServiceClient, FileSystemClient


class FabricClient:
    """
    Client for storing data in Microsoft Fabric Lakehouse via OneLake.
    
    Supports writing incident data to Delta tables and querying
    historical data for circuit analysis.
    """
    
    ONELAKE_ENDPOINT = "https://onelake.dfs.fabric.microsoft.com"
    
    def __init__(
        self,
        workspace_id: Optional[str] = None,
        lakehouse_id: Optional[str] = None,
        client_id: Optional[str] = None,
        tenant_id: Optional[str] = None,
        client_secret: Optional[str] = None,
    ):
        """
        Initialize the Fabric client.
        
        Args:
            workspace_id: Fabric workspace ID (GUID)
            lakehouse_id: Lakehouse ID (GUID)
            client_id: Azure AD app client ID (optional, uses DefaultAzureCredential if not provided)
            tenant_id: Azure AD tenant ID
            client_secret: Azure AD app client secret
        """
        self.workspace_id = workspace_id or os.getenv("FABRIC_WORKSPACE_ID")
        self.lakehouse_id = lakehouse_id or os.getenv("FABRIC_LAKEHOUSE_ID")
        self.client_id = client_id or os.getenv("AZURE_CLIENT_ID")
        self.tenant_id = tenant_id or os.getenv("AZURE_TENANT_ID")
        self.client_secret = client_secret or os.getenv("AZURE_CLIENT_SECRET")
        
        self._service_client: Optional[DataLakeServiceClient] = None
        self._file_system_client: Optional[FileSystemClient] = None
    
    def _get_credential(self):
        """Get Azure credential for authentication."""
        if self.client_id and self.tenant_id and self.client_secret:
            return ClientSecretCredential(
                tenant_id=self.tenant_id,
                client_id=self.client_id,
                client_secret=self.client_secret,
            )
        return DefaultAzureCredential()
    
    async def connect(self) -> bool:
        """
        Establish connection to OneLake.
        
        Returns:
            True if connection successful
        """
        if not self.workspace_id or not self.lakehouse_id:
            print("⚠️ FABRIC_WORKSPACE_ID and FABRIC_LAKEHOUSE_ID not set - using simulation mode")
            return False
        
        try:
            credential = self._get_credential()
            
            self._service_client = DataLakeServiceClient(
                account_url=self.ONELAKE_ENDPOINT,
                credential=credential,
            )
            
            # The file system (container) is the workspace ID
            self._file_system_client = self._service_client.get_file_system_client(
                self.workspace_id
            )
            
            # Test connection by listing files
            paths = self._file_system_client.get_paths(
                path=f"{self.lakehouse_id}/Tables",
                max_results=1
            )
            list(paths)  # Force evaluation
            
            print(f"✅ Connected to Fabric Lakehouse")
            print(f"   Workspace: {self.workspace_id}")
            print(f"   Lakehouse: {self.lakehouse_id}")
            return True
            
        except Exception as e:
            print(f"❌ Failed to connect to Fabric: {e}")
            return False
    
    async def write_incidents(
        self,
        incidents: list[dict],
        table_name: str = "outage_incidents",
        mode: str = "append",
    ) -> dict[str, Any]:
        """
        Write incidents to a Delta table in the Lakehouse.
        
        Args:
            incidents: List of incident dictionaries
            table_name: Name of the Delta table
            mode: "append" or "overwrite"
            
        Returns:
            Result dictionary with status and details
        """
        if not self._file_system_client:
            connected = await self.connect()
            if not connected:
                return await self._write_local_fallback(incidents, table_name, mode)
        
        try:
            # Convert to DataFrame
            df = pd.DataFrame(incidents)
            
            # Convert datetime columns
            for col in ["creation_time", "energized_time", "processed_date"]:
                if col in df.columns:
                    df[col] = pd.to_datetime(df[col], errors="coerce")
            
            # Convert to PyArrow table
            table = pa.Table.from_pandas(df)
            
            # Write as Parquet file (Delta would require delta-rs library)
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            file_path = f"{self.lakehouse_id}/Tables/{table_name}/part_{timestamp}.parquet"
            
            # Get file client
            file_client = self._file_system_client.get_file_client(file_path)
            
            # Write parquet to buffer and upload
            buffer = pa.BufferOutputStream()
            pq.write_table(table, buffer)
            
            file_client.upload_data(buffer.getvalue().to_pybytes(), overwrite=True)
            
            return {
                "success": True,
                "mode": "fabric",
                "table_name": table_name,
                "file_path": file_path,
                "records_written": len(incidents),
                "message": f"Wrote {len(incidents)} incidents to {table_name}",
            }
            
        except Exception as e:
            print(f"❌ Error writing to Fabric: {e}")
            return await self._write_local_fallback(incidents, table_name, mode)
    
    async def _write_local_fallback(
        self,
        incidents: list[dict],
        table_name: str,
        mode: str,
    ) -> dict[str, Any]:
        """Fallback to local file storage when Fabric is unavailable."""
        storage_path = os.path.join(
            os.path.dirname(__file__),
            "..", "data", f"{table_name}.json"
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
        
        # Deduplicate by incident_id
        if mode == "append":
            existing_ids = {i.get("incident_id") for i in existing}
            new_incidents = [i for i in incidents if i.get("incident_id") not in existing_ids]
            all_incidents = existing + new_incidents
        else:
            all_incidents = incidents
            new_incidents = incidents
        
        # Write to file
        os.makedirs(os.path.dirname(storage_path), exist_ok=True)
        with open(storage_path, "w") as f:
            json.dump(all_incidents, f, indent=2, default=str)
        
        return {
            "success": True,
            "mode": "local_fallback",
            "storage_path": storage_path,
            "records_written": len(new_incidents),
            "total_records": len(all_incidents),
            "message": f"Stored {len(new_incidents)} incidents locally (Fabric unavailable)",
        }
    
    async def query_table(
        self,
        table_name: str = "outage_incidents",
        filters: Optional[dict] = None,
        limit: int = 1000,
    ) -> pd.DataFrame:
        """
        Query data from a Lakehouse table.
        
        Args:
            table_name: Name of the table to query
            filters: Dictionary of column filters (e.g., {"circuit": "5U-8K6"})
            limit: Maximum rows to return
            
        Returns:
            DataFrame with query results
        """
        if not self._file_system_client:
            connected = await self.connect()
            if not connected:
                return await self._query_local_fallback(table_name, filters, limit)
        
        try:
            # List all parquet files in the table directory
            table_path = f"{self.lakehouse_id}/Tables/{table_name}"
            paths = self._file_system_client.get_paths(path=table_path)
            
            dfs = []
            for path in paths:
                if path.name.endswith(".parquet"):
                    file_client = self._file_system_client.get_file_client(path.name)
                    download = file_client.download_file()
                    data = download.readall()
                    
                    # Read parquet from bytes
                    table = pq.read_table(pa.BufferReader(data))
                    dfs.append(table.to_pandas())
            
            if not dfs:
                return pd.DataFrame()
            
            # Combine all files
            df = pd.concat(dfs, ignore_index=True)
            
            # Apply filters
            if filters:
                for col, value in filters.items():
                    if col in df.columns:
                        df = df[df[col] == value]
            
            return df.head(limit)
            
        except Exception as e:
            print(f"⚠️ Error querying Fabric, falling back to local: {e}")
            return await self._query_local_fallback(table_name, filters, limit)
    
    async def _query_local_fallback(
        self,
        table_name: str,
        filters: Optional[dict],
        limit: int,
    ) -> pd.DataFrame:
        """Query from local JSON fallback storage."""
        storage_path = os.path.join(
            os.path.dirname(__file__),
            "..", "data", f"{table_name}.json"
        )
        storage_path = os.path.normpath(storage_path)
        
        if not os.path.exists(storage_path):
            # Try incidents_store.json as fallback
            storage_path = os.path.join(
                os.path.dirname(__file__),
                "..", "data", "incidents_store.json"
            )
            storage_path = os.path.normpath(storage_path)
        
        if not os.path.exists(storage_path):
            return pd.DataFrame()
        
        try:
            with open(storage_path, "r") as f:
                data = json.load(f)
            
            df = pd.DataFrame(data)
            
            # Apply filters
            if filters:
                for col, value in filters.items():
                    if col in df.columns:
                        df = df[df[col] == value]
            
            return df.head(limit)
            
        except Exception as e:
            print(f"❌ Error reading local data: {e}")
            return pd.DataFrame()
    
    async def get_circuit_stats(self, circuit_id: str) -> dict[str, Any]:
        """
        Get aggregated statistics for a circuit.
        
        Args:
            circuit_id: The circuit ID to analyze
            
        Returns:
            Dictionary with circuit statistics
        """
        df = await self.query_table(filters={"circuit": circuit_id})
        
        if df.empty:
            return {
                "circuit_id": circuit_id,
                "total_incidents": 0,
                "total_customers_affected": 0,
                "total_customer_minutes": 0,
                "avg_restoration_hours": 0,
                "most_common_cause": None,
                "incidents": [],
            }
        
        # Calculate statistics
        stats = {
            "circuit_id": circuit_id,
            "total_incidents": len(df),
            "total_customers_affected": int(df["customers_affected"].sum()) if "customers_affected" in df else 0,
            "total_customer_minutes": int(df["customer_minutes"].sum()) if "customer_minutes" in df else 0,
            "avg_restoration_hours": float(df["lag_duration"].mean()) if "lag_duration" in df else 0,
            "most_common_cause": df["cause_code"].mode().iloc[0] if "cause_code" in df and not df["cause_code"].mode().empty else None,
            "priority_breakdown": df["job_priority"].value_counts().to_dict() if "job_priority" in df else {},
            "incidents": df.to_dict(orient="records"),
        }
        
        return stats


# Standalone testing
async def _test_client():
    """Test the Fabric client."""
    client = FabricClient()
    
    # Test with sample data
    sample_incidents = [
        {
            "incident_id": "TEST-001",
            "circuit": "5U-8K6",
            "division": 2,
            "customers_affected": 10,
            "customer_minutes": 100,
            "job_priority": "B",
            "cause_code": "TEST CAUSE",
        }
    ]
    
    result = await client.write_incidents(sample_incidents)
    print(f"\nWrite result: {result}")
    
    stats = await client.get_circuit_stats("5U-8K6")
    print(f"\nCircuit stats: {stats}")


if __name__ == "__main__":
    import asyncio
    asyncio.run(_test_client())

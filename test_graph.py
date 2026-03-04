#!/usr/bin/env python
"""Test Microsoft Graph email connection."""

import asyncio
import os
import httpx
from dotenv import load_dotenv

load_dotenv()


async def test_graph_connection():
    """Test Graph API using app-only authentication."""
    
    client_id = os.getenv("AZURE_CLIENT_ID")
    tenant_id = os.getenv("AZURE_TENANT_ID")
    client_secret = os.getenv("AZURE_CLIENT_SECRET")
    user_email = os.getenv("GRAPH_USER_EMAIL")
    
    print("📧 Testing Microsoft Graph connection...")
    print(f"   App ID: {client_id}")
    print(f"   Tenant: {tenant_id}")
    print(f"   Target mailbox: {user_email}")
    print()
    
    # Get access token using client credentials flow
    print("🔑 Getting access token...")
    token_url = f"https://login.microsoftonline.com/{tenant_id}/oauth2/v2.0/token"
    
    async with httpx.AsyncClient() as client:
        response = await client.post(
            token_url,
            data={
                "client_id": client_id,
                "client_secret": client_secret,
                "scope": "https://graph.microsoft.com/.default",
                "grant_type": "client_credentials"
            }
        )
        
        if response.status_code != 200:
            print(f"   ❌ Failed to get token: {response.text}")
            return False
        
        token = response.json()["access_token"]
        print("   ✅ Got access token")
        
        headers = {"Authorization": f"Bearer {token}"}
        
        # Test: Get mailbox info
        print()
        print(f"📬 Getting mailbox info for {user_email}...")
        response = await client.get(
            f"https://graph.microsoft.com/v1.0/users/{user_email}",
            headers=headers
        )
        
        if response.status_code == 200:
            user = response.json()
            print(f"   ✅ Mailbox: {user.get('displayName')} ({user.get('mail') or user.get('userPrincipalName')})")
        else:
            print(f"   ⚠️  Mailbox not ready yet: {response.status_code}")
            print("   (New mailboxes take ~15 minutes to provision)")
        
        # Test: Get recent emails
        print()
        print("📨 Getting recent emails...")
        response = await client.get(
            f"https://graph.microsoft.com/v1.0/users/{user_email}/messages?$top=5&$select=subject,from,receivedDateTime",
            headers=headers
        )
        
        if response.status_code == 200:
            data = response.json()
            messages = data.get("value", [])
            if messages:
                print(f"   ✅ Found {len(messages)} emails")
                for msg in messages[:3]:
                    subject = msg.get("subject", "(No subject)")[:50]
                    print(f"   📧 {subject}...")
            else:
                print("   ℹ️  Mailbox is empty (no emails yet)")
            print()
            print("=" * 50)
            print("✅ Microsoft Graph API connection successful!")
            print("   The Utility Outage Agent can now monitor this mailbox.")
            return True
        elif response.status_code == 404:
            print("   ⚠️  Mailbox not fully provisioned yet")
            print("   Wait 10-15 minutes and try again")
            return False
        else:
            print(f"   ❌ Error: {response.status_code} - {response.text}")
            return False


if __name__ == "__main__":
    asyncio.run(test_graph_connection())

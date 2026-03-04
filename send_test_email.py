#!/usr/bin/env python
"""Send a test Acme Power outage report email to the shared mailbox."""

import asyncio
import os
import httpx
from datetime import datetime
from dotenv import load_dotenv

load_dotenv()

# Sample outage report HTML (similar to what Acme Power sends)
SAMPLE_OUTAGE_HTML = """
<html>
<head><title>Daily Outage Report</title></head>
<body>
<h2>Daily Outage Report - {date}</h2>
<p>The following outages were reported in the past 24 hours:</p>

<table border="1" cellpadding="5" cellspacing="0">
<tr style="background-color: #4472C4; color: white;">
    <th>Incident #</th>
    <th>Circuit</th>
    <th>Creation Time</th>
    <th>Repair Category</th>
    <th>Priority</th>
    <th>Customers</th>
    <th>Customer Minutes</th>
    <th>Cause</th>
</tr>
<tr>
    <td>ESD-{date_short}-0001</td>
    <td>5U-8K6</td>
    <td>{date} 08:15:00</td>
    <td>Branchline</td>
    <td>B</td>
    <td>145</td>
    <td>8,700</td>
    <td>Tree Contact</td>
</tr>
<tr>
    <td>ESD-{date_short}-0002</td>
    <td>7ZM-832</td>
    <td>{date} 09:30:00</td>
    <td>Transformer</td>
    <td>S</td>
    <td>23</td>
    <td>1,380</td>
    <td>Equipment Failure</td>
</tr>
<tr>
    <td>ESD-{date_short}-0003</td>
    <td>4AH-344</td>
    <td>{date} 11:45:00</td>
    <td>Mainline</td>
    <td>B</td>
    <td>312</td>
    <td>18,720</td>
    <td>Animal Contact</td>
</tr>
<tr>
    <td>ESD-{date_short}-0004</td>
    <td>5U-8K6</td>
    <td>{date} 14:20:00</td>
    <td>Service</td>
    <td>S</td>
    <td>1</td>
    <td>45</td>
    <td>Customer Equipment</td>
</tr>
<tr>
    <td>ESD-{date_short}-0005</td>
    <td>7ZM-832</td>
    <td>{date} 16:00:00</td>
    <td>Branchline</td>
    <td>B</td>
    <td>67</td>
    <td>4,020</td>
    <td>Vehicle Accident</td>
</tr>
</table>

<p><strong>Summary:</strong> 5 incidents, 548 customers affected, 32,865 customer-minutes</p>
<p><em>This is an automated report from the Distribution System Operations center.</em></p>
</body>
</html>
"""


async def send_test_email():
    """Send test outage report email to the shared mailbox."""
    
    client_id = os.getenv("AZURE_CLIENT_ID")
    tenant_id = os.getenv("AZURE_TENANT_ID")
    client_secret = os.getenv("AZURE_CLIENT_SECRET")
    target_mailbox = os.getenv("GRAPH_USER_EMAIL")
    
    print("📧 Sending test Acme Power outage report email...")
    print(f"   To: {target_mailbox}")
    print()
    
    # Get access token
    async with httpx.AsyncClient() as client:
        token_response = await client.post(
            f"https://login.microsoftonline.com/{tenant_id}/oauth2/v2.0/token",
            data={
                "client_id": client_id,
                "client_secret": client_secret,
                "scope": "https://graph.microsoft.com/.default",
                "grant_type": "client_credentials"
            }
        )
        token = token_response.json()["access_token"]
        
        # Format the HTML with today's date
        today = datetime.now()
        date_str = today.strftime("%Y-%m-%d")
        date_short = today.strftime("%Y%m%d")
        html_body = SAMPLE_OUTAGE_HTML.format(date=date_str, date_short=date_short)
        
        # We need Mail.Send permission to send email, which we don't have
        # Instead, let's check if there's a way to create a draft or use a different approach
        
        # For now, just print instructions
        print("⚠️  Note: The app doesn't have Mail.Send permission.")
        print()
        print("To test the agent, please manually send an email to:")
        print(f"   📬 {target_mailbox}")
        print()
        print("With subject: 'Daily Outage Report'")
        print()
        print("You can copy this HTML table and paste it in the email body:")
        print("-" * 60)
        
        # Create a simpler text version for manual testing
        print("""
| Incident | Circuit | Time | Category | Priority | Customers | Minutes | Cause |
|----------|---------|------|----------|----------|-----------|---------|-------|
| ESD-{}-0001 | 5U-8K6 | 08:15 | Branchline | B | 145 | 8,700 | Tree Contact |
| ESD-{}-0002 | 7ZM-832 | 09:30 | Transformer | S | 23 | 1,380 | Equipment Failure |
| ESD-{}-0003 | 4AH-344 | 11:45 | Mainline | B | 312 | 18,720 | Animal Contact |
| ESD-{}-0004 | 5U-8K6 | 14:20 | Service | S | 1 | 45 | Customer Equipment |
| ESD-{}-0005 | 7ZM-832 | 16:00 | Branchline | B | 67 | 4,020 | Vehicle Accident |
        """.format(date_short, date_short, date_short, date_short, date_short))
        print("-" * 60)
        
        # Save the HTML to a file for reference
        html_file = "data/test_email.html"
        os.makedirs("data", exist_ok=True)
        with open(html_file, "w") as f:
            f.write(html_body)
        print(f"\n📄 Full HTML saved to: {html_file}")
        print("   Open this file and copy/paste to send via Outlook")
        
        return True


if __name__ == "__main__":
    asyncio.run(send_test_email())

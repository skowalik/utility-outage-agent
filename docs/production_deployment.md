# Utility Outage Agent - Production Deployment Guide

## Architecture Overview

```
┌─────────────────────────────────────────────────────────────────────────┐
│                         PRODUCTION ARCHITECTURE                          │
└─────────────────────────────────────────────────────────────────────────┘

  ┌──────────────┐         ┌───────────────────────────────────────────┐
  │   Acme Power DSO   │         │              AZURE CLOUD                   │
  │   System     │         │                                           │
  │              │         │  ┌─────────────────────────────────────┐  │
  │  Sends daily │────────▶│  │  Microsoft 365 Exchange Online      │  │
  │  outage      │  Email  │  │  ┌─────────────────────────────┐    │  │
  │  reports     │  (PDF)  │  │  │ outages@yourorg.onmicrosoft.com   │    │  │
  │              │         │  │  │ (Shared Mailbox)            │    │  │
  └──────────────┘         │  │  └──────────────┬──────────────┘    │  │
                           │  └─────────────────┼───────────────────┘  │
                           │                    │ Graph API            │
                           │                    ▼                      │
                           │  ┌─────────────────────────────────────┐  │
                           │  │     Acme Power EMAIL AGENT               │  │
                           │  │     (Azure Container Instance      │  │
                           │  │      or Azure Functions)           │  │
                           │  │                                     │  │
                           │  │  ┌──────────┐  ┌──────────────────┐│  │
                           │  │  │ Monitor  │  │ Multi-Agent      ││  │
                           │  │  │ Service  │─▶│ Coordinator      ││  │
                           │  │  └──────────┘  │                  ││  │
                           │  │                │ ┌──────────────┐ ││  │
                           │  │                │ │Triage Agent  │ ││  │
                           │  │                │ └──────────────┘ ││  │
                           │  │                │ ┌──────────────┐ ││  │
                           │  │                │ │Capital Proj  │ ││  │
                           │  │                │ │Agent         │ ││  │
                           │  │                │ └──────────────┘ ││  │
                           │  │                └──────────────────┘│  │
                           │  └─────────────────┬───────────────────┘  │
                           │                    │                      │
                           │     ┌──────────────┼──────────────┐       │
                           │     │              │              │       │
                           │     ▼              ▼              ▼       │
                           │  ┌──────┐    ┌──────────┐   ┌─────────┐  │
                           │  │Azure │    │Microsoft │   │Microsoft│  │
                           │  │Doc   │    │Fabric    │   │Teams    │  │
                           │  │Intel │    │Lakehouse │   │Channel  │  │
                           │  └──────┘    └──────────┘   └─────────┘  │
                           └───────────────────────────────────────────┘
                                                    │
                                                    ▼
                                          ┌─────────────────┐
                                          │   Acme Power          │
                                          │   Engineers     │
                                          │   (Dashboard +  │
                                          │    Alerts)      │
                                          └─────────────────┘
```

## How It Works

### 1. Email Reception (Automatic)
- Acme Power's DSO system sends daily outage reports to `utility-outages@yourorg.onmicrosoft.com`
- Reports arrive as PDF attachments containing tabular outage data
- Microsoft 365 stores emails in the shared mailbox

### 2. Inbox Monitoring (Every 5 minutes)
```
monitor.py --interval 300
```
- Polls the mailbox using Microsoft Graph API
- Uses OAuth2 client credentials (app-only authentication)
- Filters for unread emails with outage-related subjects
- Tracks processed emails to avoid duplicates

### 3. PDF Extraction (Azure Document Intelligence)
- Downloads PDF attachments from emails
- Sends to Azure Document Intelligence `prebuilt-layout` model
- Extracts tables with 18+ columns of outage data
- Converts to structured `OutageIncident` objects

### 4. Multi-Agent Analysis
```
┌─────────────────────┐
│   Triage Agent      │  → Scores each circuit 0-100
│   (Priority Focus)  │  → Identifies top 10 worst performers
│                     │  → Flags repeat offenders
└─────────┬───────────┘
          │
          ▼
┌─────────────────────┐
│   Capital Projects  │  → Cross-references with $500M/year investments
│   Agent             │  → Identifies "invested but failing" circuits
│                     │  → Calculates investment effectiveness
└─────────┬───────────┘
          │
          ▼
┌─────────────────────┐
│   Coordinator       │  → Combines insights
│                     │  → Generates executive summary
│                     │  → Prioritizes top 2-5 circuits
└─────────────────────┘
```

### 5. Alerting (Microsoft Teams)
- Sends adaptive card to configured Teams channel
- Highlights priority circuits with investment context
- Includes link to Power BI dashboard
- Only alerts when action is needed (not every email)

### 6. Data Storage (Microsoft Fabric)
- Stores all incidents in Lakehouse delta tables
- Enables historical trend analysis
- Powers Power BI dashboards
- Supports circuit history queries

---

## Deployment Options

### Option A: Azure Container Instance (Recommended for POC)

```bash
# Build Docker image
docker build -t utility-outage-agent .

# Push to Azure Container Registry
az acr login --name yourregistry
docker tag utility-outage-agent yourregistry.azurecr.io/utility-outage-agent:latest
docker push yourregistry.azurecr.io/utility-outage-agent:latest

# Deploy to ACI
az container create \
  --resource-group your-resource-group \
  --name utility-outage-agent \
  --image yourregistry.azurecr.io/utility-outage-agent:latest \
  --environment-variables \
    AZURE_CLIENT_ID=your-client-id-guid \
    AZURE_TENANT_ID=your-tenant-id-guid \
    GRAPH_USER_EMAIL=utility-outages@yourorg.onmicrosoft.com \
  --secure-environment-variables \
    AZURE_CLIENT_SECRET=<your-secret> \
  --restart-policy Always
```

### Option B: Azure Functions (Event-Driven)

For true event-driven processing, use Microsoft Graph webhooks:

```python
# Azure Function triggered by Graph webhook
@app.function_name("ProcessOutageEmail")
@app.route(route="webhook")
def process_email(req: func.HttpRequest) -> func.HttpResponse:
    # Validate webhook
    # Extract email ID from notification
    # Process with multi-agent system
    pass
```

### Option C: Azure Logic Apps (Low-Code)

1. Trigger: "When a new email arrives" (Office 365 connector)
2. Condition: Subject contains "outage" or "incident"
3. Action: Call Azure Function or Container Instance API

---

## Configuration

### Required Environment Variables

```bash
# Azure AD App (for Graph API access)
AZURE_CLIENT_ID=your-client-id-guid
AZURE_TENANT_ID=your-tenant-id-guid
AZURE_CLIENT_SECRET=<your-secret>

# Mailbox to monitor
GRAPH_USER_EMAIL=utility-outages@yourorg.onmicrosoft.com

# Azure Document Intelligence (for PDF parsing)
DOC_INTELLIGENCE_ENDPOINT=https://your-doc-intelligence.cognitiveservices.azure.com/

# Microsoft Fabric (for data storage)
FABRIC_WORKSPACE_ID=your-workspace-id-guid
FABRIC_LAKEHOUSE_ID=your-lakehouse-id-guid

# Teams Webhook (optional, for alerts)
TEAMS_WEBHOOK_URL=https://outlook.office.com/webhook/...
```

### Azure Resources Required

| Resource | Purpose | SKU/Tier |
|----------|---------|----------|
| Azure AD App Registration | Graph API auth | Free |
| Exchange Online (M365) | Shared mailbox | E5/E3 |
| Document Intelligence | PDF extraction | F0 (free) or S0 |
| Microsoft Fabric | Data storage | Capacity (your-fabric-capacity) |
| Container Instance | Run monitor | 1 vCPU, 1.5 GB |

---

## Monitoring & Operations

### Health Checks

```bash
# Check if monitor is running
az container show --name utility-outage-agent --resource-group your-resource-group --query "instanceView.state"

# View logs
az container logs --name utility-outage-agent --resource-group your-resource-group --follow
```

### Metrics to Monitor

1. **Email Processing**
   - Emails received per day
   - Processing success rate
   - Average processing time

2. **Agent Performance**
   - Incidents triaged per day
   - Priority circuits identified
   - "Invested but failing" alerts

3. **System Health**
   - Graph API call success rate
   - Document Intelligence latency
   - Teams webhook delivery

### Alerting Rules

Set up Azure Monitor alerts for:
- Container restart (indicates crash)
- No emails processed in 24 hours
- High error rate in logs

---

## Security Considerations

### Authentication
- Uses Azure AD app-only authentication (client credentials)
- No user passwords stored
- Client secret should be rotated every 6-12 months

### Data Protection
- PDF content processed in memory, not stored
- Processed email IDs stored locally (not email content)
- All Azure resources in same tenant

### Network
- All communication over HTTPS
- Optional: Restrict to private endpoints
- Optional: IP allowlisting for Graph API

### Permissions (Principle of Least Privilege)
- `Mail.Read` - Read emails from specific mailbox only
- `Cognitive Services User` - Access Document Intelligence
- `Fabric Workspace Contributor` - Write to Lakehouse

---

## Scaling Considerations

### Current Design (POC)
- Single instance polling every 5 minutes
- Processes ~50 emails/day capacity
- Suitable for Acme Power's 30-50 daily incidents

### Future Scaling
1. **Multiple Mailboxes**: Modify to monitor multiple inboxes
2. **Parallel Processing**: Process multiple PDFs concurrently
3. **Event-Driven**: Switch to Graph webhooks for real-time
4. **High Availability**: Deploy to multiple regions

---

## Troubleshooting

### Common Issues

| Issue | Cause | Solution |
|-------|-------|----------|
| "Access denied" on Graph API | Token expired or wrong permissions | Check app registration, re-grant admin consent |
| PDF parsing fails | Document Intelligence quota | Upgrade to S0 tier |
| No emails found | Filter too restrictive | Check subject keywords |
| Teams notification fails | Webhook URL invalid | Regenerate webhook in Teams |

### Debug Mode

```bash
# Run with verbose logging
python monitor.py --once --lookback 48

# Test PDF parsing only
python -c "from src.pdf_parser import parse_pdf_file; print(parse_pdf_file('data/test.pdf'))"
```

---

## Cost Estimate (Monthly)

| Resource | Usage | Estimated Cost |
|----------|-------|----------------|
| Azure Container Instance | 24/7 running | ~$30 |
| Document Intelligence (F0) | 500 pages/month | Free |
| Document Intelligence (S0) | 10,000 pages | ~$50 |
| Microsoft Fabric | Existing capacity | Included |
| Microsoft 365 | Existing license | Included |
| **Total** | | **~$30-80/month** |

---

## Next Steps

1. **Set up Teams Webhook**
   - Create incoming webhook in Teams channel
   - Add URL to `TEAMS_WEBHOOK_URL` environment variable

2. **Deploy to Azure**
   - Choose deployment option (ACI, Functions, or Logic Apps)
   - Configure managed identity for secrets

3. **Create Power BI Dashboard**
   - Connect to Fabric Lakehouse
   - Build circuit history visualizations
   - Add investment effectiveness metrics

4. **Production Hardening**
   - Add structured logging (Application Insights)
   - Set up Azure Monitor alerts
   - Document runbook for operations team

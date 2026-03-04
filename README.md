# Utility Outage Agent

An intelligent **multi-agent system** powered by **GitHub Copilot SDK** that monitors Acme Power Authority's inbox for outage report emails, extracts structured data, stores it in Microsoft Fabric, and **intelligently triages 30-50 daily incidents down to 2-5 priority circuits** for engineering review.

## 🎯 Key Features

### Intelligent Triage Agent
> "Out of these 50 outages that happened yesterday, here's the **2-5 that you really need to focus on**" - Utility Operations Manager

The triage agent identifies priority circuits by analyzing:
- **Historical frequency** - Repeat offenders (3+ incidents in 6 months)
- **Performance ranking** - Top 10 worst performing circuits  
- **Trend analysis** - Is the circuit improving, stable, or degrading?
- **Customer impact** - Customer-minutes affected

### Capital Projects Agent 
> "If we did spend [money] and it's still not improving, that's also bad" - Utility Operations Manager

The capital projects agent cross-references outage data with ~$500M/year in infrastructure investments:
- **Investment tracking** - Correlates circuits with capital projects
- **Effectiveness scoring** - Measures if investments are paying off
- **"Invested but Failing"** - Flags circuits with poor ROI
- **Planned projects** - Shows upcoming investments

### Multi-Agent Coordinator
Orchestrates the workflow between agents:
1. Parse daily outage email → extract incidents
2. Triage Agent → identify priority circuits
3. Capital Projects Agent → add investment context
4. Generate executive summary with actionable recommendations

## Architecture

```
                            ┌─────────────────────────────────────┐
                            │         MULTI-AGENT SYSTEM          │
                            │         (Copilot SDK)               │
┌─────────────────┐         │  ┌─────────────┐  ┌─────────────┐  │
│  Microsoft 365  │────────▶│  │   Triage    │  │  Capital    │  │
│  Outlook Inbox  │         │  │   Agent     │  │  Projects   │  │
└─────────────────┘         │  │             │  │  Agent      │  │
                            │  └──────┬──────┘  └──────┬──────┘  │
┌─────────────────┐         │         │                │         │
│  Capital        │────────▶│         └───────┬────────┘         │
│  Projects DB    │         │                 ▼                  │
└─────────────────┘         │         ┌─────────────┐            │
                            │         │ Coordinator │            │
                            │         │    Agent    │            │
                            │         └──────┬──────┘            │
                            └────────────────┼────────────────────┘
                                             │
                ┌────────────────────────────┼────────────────────────────┐
                │                            │                            │
                ▼                            ▼                            ▼
       ┌───────────────┐           ┌───────────────┐           ┌───────────────┐
       │   Microsoft   │           │    Teams      │           │   Power BI    │
       │    Fabric     │           │   Alerts      │           │   Dashboard   │
       │   Lakehouse   │           │               │           │               │
       └───────────────┘           └───────────────┘           └───────────────┘
```

## Quick Start

### Prerequisites

- Python 3.11+
- GitHub Copilot CLI installed and authenticated
- Microsoft Fabric workspace (optional, for production)
- Azure AD app registration (optional, for live email monitoring)

### Installation

```bash
cd utility-outage-agent

# Install dependencies
pip install -r requirements.txt
```

### Run the Demo

```bash
# Run full multi-agent demo with sample data
python demo.py

# Run with Teams notification (requires webhook URL)
python demo.py --teams
```

### Sample Output

```
======================================================================
⚡ INTELLIGENT OUTAGE AGENT ⚡
======================================================================

🤖 Initializing Multi-Agent System...
   ✅ Triage Agent ready
   ✅ Capital Projects Agent ready
   ✅ Coordinator ready

📧 Processing: data/sample_outages.csv
   Parsed 14 incidents

🎯 Step 2: Triage Agent analyzing priorities...
   Identified 10 circuits needing attention
   Top priority: 5U-8K6, 7ZM-832, 4AH-344

💰 Step 3: Capital Projects Agent checking investments...
   ⚠️  5U-8K6: INVESTED BUT FAILING ($1,900,000 spent)
   ⚠️  7ZM-832: INVESTED BUT FAILING ($650,000 spent)
   ⚠️  4AH-344: INVESTED BUT FAILING ($780,000 spent)

📊 INVESTMENT CONCERNS - Action Required
   💸 Total Investment at Risk: $3,640,000
```

## Production Monitoring

For continuous inbox monitoring in production:

```bash
# Run continuous monitor (checks every 5 minutes)
python monitor.py

# Run once and exit
python monitor.py --once

# Custom interval (every 2 minutes)
python monitor.py --interval 120
```

The monitor will:
1. Poll the shared mailbox for new outage report emails
2. Extract PDF attachments using Azure Document Intelligence
3. Run multi-agent triage and capital projects analysis
4. Send Teams alerts for priority circuits
5. Track processed emails to avoid duplicates

See `docs/production_deployment.md` for full deployment guide.

## Configuration

Copy `.env.example` to `.env` and configure:

```bash
# Azure AD App (for Graph API)
AZURE_CLIENT_ID=your-client-id
AZURE_TENANT_ID=your-tenant-id
AZURE_CLIENT_SECRET=your-secret

# Mailbox to monitor
GRAPH_USER_EMAIL=outages@yourorg.onmicrosoft.com

# Microsoft Fabric
FABRIC_WORKSPACE_ID=your-workspace-guid
FABRIC_LAKEHOUSE_ID=your-lakehouse-guid

# Teams Webhook (optional)
TEAMS_WEBHOOK_URL=https://outlook.office.com/webhook/...
```

## Project Structure

```
utility-outage-agent/
├── monitor.py             # Production inbox monitor
├── demo.py                # Full multi-agent demo script
├── src/
│   ├── coordinator.py     # Multi-agent coordinator
│   ├── triage_analyzer.py # Intelligent triage logic
│   ├── capital_projects.py # Investment analysis
│   ├── pdf_parser.py      # Azure Doc Intelligence PDF parsing
│   ├── teams_notifier.py  # Teams webhook integration
│   ├── models.py          # Pydantic data models
│   ├── email_parser.py    # HTML/CSV parsing
│   ├── graph_client.py    # Microsoft Graph API client
│   └── fabric_client.py   # Fabric/OneLake integration
├── data/
│   ├── sample_outages.csv # Sample outage incidents
│   └── sample_projects.csv # Sample capital projects
├── docs/
│   ├── customer_requirements.md
│   └── production_deployment.md
└── notebooks/             # Fabric notebooks
```

## Data Model

### outage_incidents (Fact Table)

| Column | Type | Description |
|--------|------|-------------|
| incident_id | STRING | ESD-YYYYMMDD-XXXX |
| circuit | STRING | Circuit ID (e.g., 5U-8K6) |
| creation_time | TIMESTAMP | Incident creation |
| repair_category | STRING | Branchline, Transformer, etc. |
| job_priority | STRING | B, S, PI |
| customers_affected | INT | Customer count |
| customer_minutes | INT | Total impact |

## License

MIT

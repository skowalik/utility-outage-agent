# Setting Up Utility Outage Agent - Production Email

## Current Status
- ✅ Azure AD App created: `Utility-Outage-Email-Agent`
- ✅ App ID: `your-client-id-guid`
- ✅ Client secret created and stored in `.env`
- ⏳ Need: Admin consent for API permissions
- ⏳ Need: Shared mailbox (or use existing mailbox)

## Step 1: Grant Admin Consent (Required)

1. Go to: https://portal.azure.com/#view/Microsoft_AAD_IAM/StartboardApplicationsMenuBlade/~/AppAppsPreview
2. Search for "Utility-Outage-Email-Agent"
3. Click on the app
4. Go to "API permissions" in left menu
5. Click "Grant admin consent for Contoso"
6. Confirm

## Step 2: Create Shared Mailbox (Optional)

**Option A: Using Microsoft 365 Admin Center**
1. Go to: https://admin.microsoft.com
2. Sign in as admin@yourorg.onmicrosoft.com
3. Go to: Teams & groups > Shared mailboxes
4. Click "Add a shared mailbox"
5. Name: `Acme Power Outage Reports`
6. Email: `utility-outages`
7. Click "Create"

**Option B: Use Your Existing Mailbox**
Just use `admin@yourorg.onmicrosoft.com` for testing.

## Step 3: Update .env Configuration

After completing the steps above, your `.env` file should have:

```
AZURE_CLIENT_ID=your-client-id-guid
AZURE_TENANT_ID=your-tenant-id-guid
AZURE_CLIENT_SECRET=your-client-secret

# Use your mailbox or the shared mailbox
GRAPH_USER_EMAIL=admin@yourorg.onmicrosoft.com
# Or: GRAPH_USER_EMAIL=utility-outages@yourorg.onmicrosoft.com
```

## Step 4: Test the Agent

```bash
cd C:\git-local\utility-outage-agent
python -m src.agent --monitor
```

## Troubleshooting

### "AADSTS65001: User or admin has not consented"
→ Complete Step 1 (admin consent)

### "Mailbox not found"  
→ Check GRAPH_USER_EMAIL is correct

### "Invalid client secret"
→ Regenerate secret in Azure Portal

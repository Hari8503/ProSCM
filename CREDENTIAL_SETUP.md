# Credential Setup Guide

**IMPORTANT:** This repository does NOT include credentials. You must provide your own Salesforce and Enjo API credentials before running any skills.

**ALL SKILLS CHECK FOR CREDENTIALS AT STARTUP** — If credentials are missing or invalid, the skill will show a helpful error message with setup instructions.

---

## ⚡ Quick Setup (5 minutes)

### Step 1: Copy Credential Templates

```bash
cd salesforce-query-tool
cp salesforce.config.template.json salesforce.config.json
cp enjo.config.template.json enjo.config.json
```

### Step 2: Fill in Salesforce Credentials

Edit `salesforce.config.json` with your Salesforce OAuth credentials:

```bash
# macOS/Linux:
nano salesforce.config.json
# Windows:
notepad salesforce.config.json
```

Fill in these fields with your Salesforce Connected App details:
```json
{
  "prod": {
    "client_id": "YOUR_ACTUAL_CLIENT_ID",
    "client_secret": "YOUR_ACTUAL_CLIENT_SECRET",
    "token_endpoint": "https://yourorgname.my.salesforce.com/services/oauth2/token",
    "instance_url": "https://yourorgname.my.salesforce.com",
    "api_version": "v61.0"
  }
}
```

### Step 3: Fill in Enjo AI Token (Optional)

Edit `enjo.config.json` with your Enjo API token:

```bash
# macOS/Linux:
nano enjo.config.json
# Windows:
notepad enjo.config.json
```

Fill in:
```json
{
  "enjo": {
    "api_token": "YOUR_ACTUAL_ENJO_API_TOKEN",
    "api_endpoint": "https://api.enjo.ai/v1/agentassist.knowledge.query"
  }
}
```

⚠️ **Enjo AI is optional.** If you don't set it up, case-analyzer will work without knowledge base lookups.

### Step 4: Verify Credentials

Run the credential validator to check everything:

```bash
cd salesforce-query-tool/scripts
python credential_validator.py
```

Expected output:
```
✓ All credentials are valid and ready to use!
```

If credentials are missing or invalid, you'll see detailed error messages explaining what to fix.

---

## How It Works

**Automatic Credential Validation:** Every skill script checks for valid credentials when it starts. If credentials are missing or incomplete, the script will:
1. Detect the problem
2. Print a helpful error message
3. Suggest what to fix
4. Exit gracefully (without running the skill)

This means you can't accidentally run a skill with invalid credentials — you'll always know what to fix first.

Example error if credentials are missing:
```
❌ Salesforce config not found: salesforce.config.json
To set up:
  1. Copy the template: cp salesforce.config.template.json salesforce.config.json
  2. Fill in your Salesforce OAuth credentials
  3. Credentials needed:
     - client_id (your OAuth app client ID)
     - client_secret (your OAuth app client secret)
     - ...
```

Fill in your Enjo API token:
```json
{
  "enjo": {
    "api_token": "YOUR_ACTUAL_ENJO_API_TOKEN",
    "api_endpoint": "https://api.enjo.ai/v1/agentassist.knowledge.query",
    "enabled": true
  }
}
```

### Step 3: Verify Setup (Optional)

```bash
# Test Salesforce connection
cd salesforce-query-tool/scripts
python query_cases.py case_number 06022277 json

# Test Enjo connection
cd ../../case-analyzer/scripts
python analyze_with_enjo.py 500a700000lCBHZAA4
```

If both commands return data, you're ready to use the skills!

---

## How to Obtain Your Credentials

### 🔐 Salesforce OAuth Credentials

**Step 1: Create a Connected App**
1. Log in to your Salesforce organization as an **admin**
2. Go to **Setup** → **Apps** → **App Manager** (use search bar if needed)
3. Click **New Connected App**
4. Fill in the form:
   - **Connected App Name:** `Claude Skills - Query Tool`
   - **API Name:** `Claude_Skills_Query_Tool`
5. Scroll down and check **Enable OAuth Settings**
6. For **Callback URL**, enter: `http://localhost:3000/callback`
7. Under **OAuth Scopes**, select:
   - `api` — Access Salesforce REST API
   - `refresh_token` — Get long-lived tokens
8. Click **Save**

**Step 2: Get Your Credentials**
1. After saving, find your app in the App Manager list
2. Click on the app name to open details
3. Click **View** (next to "Consumer Secret")
4. Copy these values into `salesforce.config.json`:
   - **Consumer Key** → `client_id`
   - **Consumer Secret** → `client_secret` (click to reveal)
   - **Org Instance URL** (visible in browser URL bar) → `instance_url`
   - **Token Endpoint** → `https://YOUR_ORG.my.salesforce.com/services/oauth2/token`

### 🤖 Enjo AI API Token

1. Contact your Enjo AI administrator or support
2. Request an **API token** for case analysis
3. Copy the token and paste into `case-analyzer/enjo.config.json` as the `api_token` value

---

## Security Best Practices

### ✅ DO:
- ✓ Keep `*.config.json` files **local only** (never share or commit)
- ✓ Use `.gitignore` protection (already configured)
- ✓ Rotate credentials regularly
- ✓ Use read-only Salesforce app scopes (`api`, `refresh_token` only)
- ✓ Use different credentials for dev/prod environments

### ❌ DON'T:
- ✗ Commit `*.config.json` files to git (violates `.gitignore`)
- ✗ Share credential files with anyone
- ✗ Use hardcoded credentials in code
- ✗ Grant overly broad Salesforce permissions
- ✗ Reuse credentials across different systems

### 🔐 For Production Deployments
For production use, consider:
- Store tokens in environment variables (e.g., `SALESFORCE_CLIENT_ID`)
- Use AWS Secrets Manager, Azure Key Vault, or similar
- Implement credential rotation policies
- Monitor access logs for suspicious activity

---

## Troubleshooting

### ❌ "Config file not found: salesforce.config.json"
**Problem:** You didn't copy the template file  
**Solution:**
```bash
cp salesforce-query-tool/salesforce.config.template.json salesforce-query-tool/salesforce.config.json
```
Then edit the file with your credentials.

### ❌ "401 Unauthorized" or "Invalid Credentials"
**Problem:** OAuth credentials are wrong or expired  
**Solution:**
1. Verify `client_id` and `client_secret` in `salesforce.config.json` are correct
2. Check that your Salesforce **instance URL** matches your org (e.g., `https://aptean.my.salesforce.com`)
3. Verify Connected App has OAuth scopes: `api`, `refresh_token`
4. Check that your Connected App is **Active**

### ❌ "No api_token in config" (Enjo)
**Problem:** Enjo token is missing or placeholder  
**Solution:**
1. Verify `case-analyzer/enjo.config.json` exists
2. Check that `api_token` is filled in (not `YOUR_ENJO_API_TOKEN_HERE`)
3. Request a new token from your Enjo administrator if expired

### ❌ "ITAR_Restricted case" error
**Problem:** You're trying to analyze a restricted case  
**Solution:** Cases marked as ITAR-restricted cannot be analyzed. Contact your admin if you need access.

---

## Git Security Protection

The `.gitignore` file automatically **prevents credentials from being committed to git**:

### Protected Files
- `*.config.json` — Your credential files
- `.env*` — Environment variable files  
- `*.key`, `*.enc` — Encryption keys
- `*.log` — Audit logs
- `__pycache__/` — Python cache

### Verify Before Committing
Always check that credential files are NOT staged:
```bash
git status
# You should NOT see:
#   - salesforce.config.json
#   - enjo.config.json
#   - .salesforce.enc
#   - .salesforce.key
#   - Any .env files
```

If credential files appear in git status, immediately:
```bash
git reset HEAD salesforce.config.json
git reset HEAD enjo.config.json
```

These files should **never** be in version control.


# Cloud VM Setup Guide — Oracle Free Tier
**Platinum Tier: Always-On AI Employee**

## Step 1: Oracle Cloud Free VM Create Karo

1. Sign up: https://cloud.oracle.com/free
2. Login → **Compute** → **Instances** → **Create Instance**
3. Settings:
   - **Name:** ai-employee-cloud
   - **Image:** Ubuntu 22.04 LTS
   - **Shape:** VM.Standard.E2.1.Micro (Always Free)
   - **Boot Volume:** 47 GB (free tier)
   - **SSH Keys:** Apni public key add karo
4. **Create** click karo — VM ready in ~2 minutes

## Step 2: VM mein Connect Karo

```bash
ssh ubuntu@<your-vm-public-ip>
```

## Step 3: Dependencies Install Karo (VM mein)

```bash
# System update
sudo apt update && sudo apt upgrade -y

# Python 3.11+
sudo apt install python3 python3-pip python3-venv git -y

# Node.js v20 LTS (for MCP servers)
curl -fsSL https://deb.nodesource.com/setup_20.x | sudo -E bash -
sudo apt install nodejs -y

# PM2 (process manager)
sudo npm install -g pm2

# Playwright dependencies
sudo apt install libnss3 libatk1.0-0 libatk-bridge2.0-0 libcups2 \
  libdrm2 libxkbcommon0 libxcomposite1 libxdamage1 libxfixes3 \
  libxrandr2 libgbm1 libasound2 -y
```

## Step 4: Project Clone Karo (VM mein)

```bash
# GitHub se clone (private repo)
git clone https://github.com/<your-username>/AI_Employee_Vault.git
cd AI_Employee_Vault

# Python dependencies install
pip3 install -r requirements.txt

# Playwright install
pip3 install playwright
playwright install chromium
```

## Step 5: Secrets Configure Karo (VM mein)

```bash
# secrets/ folder manually create karo (NEVER sync this)
mkdir -p secrets
nano secrets/cloud.env   # credentials add karo
```

`secrets/cloud.env` content:
```
GMAIL_TOKEN_PATH=/home/ubuntu/AI_Employee_Vault/secrets/token.json
VAULT_PATH=/home/ubuntu/AI_Employee_Vault
AGENT_ROLE=cloud
AGENT_ID=cloud-01
```

## Step 6: Cloud Agent Start Karo (PM2)

```bash
cd /home/ubuntu/AI_Employee_Vault

# Gmail watcher as daemon
pm2 start cloud/cloud_agent.py --interpreter python3 --name gmail-cloud

# Save process list
pm2 save

# Auto-start on reboot
pm2 startup
# (run the command PM2 outputs)
```

## Step 7: Vault Sync Setup (Git)

See: cloud/vault_sync.md

## Firewall Rules (Oracle)

Oracle Cloud Security List mein add karo:
- Port 22 (SSH) — already open
- Port 443 (HTTPS) — agar Odoo deploy karo

---

**Security Rule (PDF)**:
Vault sync includes ONLY markdown/state files.
NEVER sync: .env, token.json, whatsapp sessions, banking creds

# Jenkins Integration — Phase 3 Setup Guide

## Prerequisites

Before starting, confirm:
- [ ] Jenkins running (http://localhost:9090 or your server)
- [ ] Python 3.9+ installed on Jenkins machine
- [ ] Git installed on Jenkins machine
- [ ] Ollama running as a service (`ollama serve`)
- [ ] llama3 and llava models pulled (`ollama pull llama3 && ollama pull llava`)
- [ ] Project in a Git repo (local or remote)

---

## Step 1 — Install Jenkins plugins

**Jenkins → Manage Jenkins → Plugins → Available plugins**

| Plugin | Why needed |
|--------|-----------|
| **Allure Jenkins Plugin** | Publishes Allure HTML report per build |
| **Pipeline** | Enables Jenkinsfile pipeline jobs |
| **Git** | Clones your repo |
| **Workspace Cleanup** | Cleans venv/pyc after builds |
| **Timestamper** | Timestamps in console output |

Restart Jenkins after installing.

---

## Step 2 — Configure Allure plugin

**Jenkins → Manage Jenkins → Tools → Allure Commandline**

1. Click **Add Allure Commandline**
2. Name: `allure`
3. Tick **Install automatically**
4. Version: latest (2.27.0+)
5. Click **Save**

---

## Step 3 — Create Pipeline job

1. Jenkins home → **New Item**
2. Name: `AI-Test-Framework`
3. Select **Pipeline** → OK
4. Configure:
   - **General**: tick `This project is parameterized`
   - **Build Triggers**: `Poll SCM` → `H 9 * * 1-5` (9am Mon–Fri)
   - **Pipeline**:
     - Definition: **Pipeline script from SCM**
     - SCM: **Git**
     - Repository URL: `file:///D:/ai_tester_project` (local) OR GitHub URL
     - Branch: `*/main`
     - Script Path: `Jenkinsfile`
     - ✅ Tick: **Allow local checkout** (for local repos)
5. Click **Save**

> **Local repo tip**: Jenkins needs this flag for local paths:
> `java "-Dhudson.plugins.git.GitSCM.ALLOW_LOCAL_CHECKOUT=true" -jar jenkins.war --httpPort=9090`

---

## Step 4 — Run Jenkins with correct flags (Windows)

```cmd
java "-Dhudson.plugins.git.GitSCM.ALLOW_LOCAL_CHECKOUT=true" -jar jenkins.war --httpPort=9090
```

---

## Step 5 — Configure Ollama as Windows Service

Jenkins runs unattended — Ollama must auto-start with Windows.

### Using NSSM (recommended)

1. Download NSSM from https://nssm.cc/download
2. Open **Command Prompt as Administrator**:
```cmd
nssm install OllamaService "C:\Users\YOUR_USER\AppData\Local\Programs\Ollama\ollama.exe"
nssm set OllamaService AppParameters "serve"
nssm set OllamaService Start SERVICE_AUTO_START
nssm start OllamaService
```
3. Verify: `curl http://localhost:11434/api/tags`

---

## Step 6 — Jenkins user account (Windows)

Jenkins runs as SYSTEM by default — it can't access your Python venv.

**Services (services.msc) → Jenkins → Properties → Log On tab**:
- Switch from "Local System" to "This account"
- Enter your Windows username + password
- Restart Jenkins service

---

## Step 7 — First build with parameters

1. Open `AI-Test-Framework` job
2. Click **Build with Parameters**
3. Set parameters:

| Parameter | Recommended first run |
|-----------|----------------------|
| TARGET_URLS | `https://www.saucedemo.com` |
| BROWSER | `chromium` |
| MAX_STEPS | `1` |
| MAX_CRAWL_PAGES | `2` |
| PARALLEL_AGENTS | `1` (sequential first) |
| OLLAMA_MODEL | `llama3` |
| STEALTH_MODE | `true` |
| LOGIN_EMAIL | `standard_user` |
| LOGIN_PASSWORD | `secret_sauce` |

4. Click **Build**
5. Click build number → **Console Output** to watch

---

## Step 8 — View Allure report

After build:
- Build page → **Allure Report** link
- URL: `http://localhost:9090/job/AI-Test-Framework/lastBuild/allure`

Report shows:
- **Overview**: pass/fail donut, environment panel, executor info
- **Agent Results**: per-agent bugs + TCs (one row per URL)
- **Bug Reports**: all bugs with screenshots + detection source
- **Test Cases**: all TCs with Excel download button
- **Categories**: Critical/High/Visual/Medium/Low bug grouping

---

## Step 9 — Parallel runs in Jenkins

Once single-agent runs are stable, switch to parallel:

```
TARGET_URLS = https://www.saucedemo.com,https://the-internet.herokuapp.com
PARALLEL_AGENTS = 2
MAX_CRAWL_PAGES = 3
```

> ⚠️ With parallel agents, Ollama is called sequentially (thread lock)
> so total time = sum of all agents, not max.
> RAM needed: ~550MB per agent (browser + Ollama overhead)

---

## Step 10 — Schedule automatic runs

| Goal | Cron |
|------|------|
| Daily 9am | `H 9 * * *` |
| Mon–Fri 9am | `H 9 * * 1-5` |
| Every 6 hours | `H */6 * * *` |
| On every git push | Enable "GitHub hook trigger" |

---

## Troubleshooting

### "venv not found" / pip errors
```cmd
# Check Python is in PATH for Jenkins user:
# System Properties → Environment Variables → PATH → add Python dir
```

### "playwright not found" / browser launch fails
```cmd
# Run in Jenkins console or build shell:
venv\Scripts\python.exe -m playwright install chromium
```

### "Ollama unavailable" in build
```cmd
sc query OllamaService          # check service status
curl http://localhost:11434/api/tags   # test connection
```

### "allure: command not found"
- Check Jenkins → Tools → Allure Commandline is configured
- Or install manually and add to PATH

### Tests fail with exit code 1 (expected!)
- `test_bugs` and `test_agent_results` intentionally FAIL when bugs are found
- This is correct behaviour — bugs = red in Allure
- Check Allure report, not Jenkins pass/fail status

### Allure report empty
- `allure-results/` must contain `.json` files
- Check `pytest_output.txt` artifact for errors
- Make sure `--alluredir=allure-results` is in pytest command

### Build timeout
- Default: 3 hours — increase in Jenkinsfile `timeout(time: 3, unit: 'HOURS')`
- With `PARALLEL_AGENTS=3` and `MAX_CRAWL_PAGES=4` expect ~45-60 mins

---

## Parameters reference

All `config.env` settings can be overridden as Jenkins parameters:

```
TARGET_URLS         → which sites to test
PARALLEL_AGENTS     → 1=sequential, 2+=parallel
MAX_CRAWL_PAGES     → pages per URL (3-5 recommended)
MAX_CRAWL_DEPTH     → link depth (2 recommended)
MAX_STEPS           → steps per page (1-2 recommended for CI)
BROWSER             → chromium / firefox / webkit
OLLAMA_MODEL        → llama3 / mistral / llama3.2
STEALTH_MODE        → true (always recommended)
LOGIN_EMAIL         → site username
LOGIN_PASSWORD      → site password
HEADLESS            → always true in CI (hardcoded in Jenkinsfile)
OLLAMA_READ_TIMEOUT → increase to 600 for slow machines
```

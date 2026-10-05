# AI Autonomous Testing Framework

> **Learning project.** A personal experiment in LLM-driven exploratory testing, not maintained. The latest version of this idea is [playwright-groq-framework](https://github.com/anant-pw/playwright-groq-framework).
### Phase 3 — Parallel Agents + Smart Crawling + Stealth Mode

---

## Quick Start

```bash
# 1. Install dependencies
pip install -r requirements.txt
python -m playwright install chromium

# 2. Make sure Ollama is running with llama3
ollama pull llama3
ollama pull llava          # for visual bug detection
ollama serve               # in a separate terminal

# 3. Configure your target
# Edit config.env — set TARGET_URLS, LOGIN_EMAIL, LOGIN_PASSWORD

# 4. Run
pytest

# 5. View report
allure serve allure-results
```

---

## Configuration (config.env)

```ini
# Target URLs — comma-separated for parallel testing
TARGET_URLS=https://www.saucedemo.com,https://the-internet.herokuapp.com

# Parallel agents (set to number of URLs for maximum speed)
PARALLEL_AGENTS=2

# Smart crawling
MAX_CRAWL_PAGES=4      # pages per URL
MAX_CRAWL_DEPTH=2      # link depth

# Browser
HEADLESS=false         # true for CI/Jenkins
BROWSER=chromium
MAX_STEPS=1            # exploration steps per page

# Stealth (bypass bot detection)
STEALTH_MODE=true

# Login (used by smart login handler)
LOGIN_EMAIL=standard_user
LOGIN_PASSWORD=secret_sauce

# AI model
OLLAMA_MODEL=llama3
OLLAMA_READ_TIMEOUT=400
```

---

## Framework Capabilities

| Feature | Description |
|---------|-------------|
| 🔐 Smart Login | Auto-detects any login form — standard, custom ID, multi-step |
| 👁️ Visual Analysis | llava vision model detects layout bugs from screenshots |
| 🔧 Self-Healing | 5-6 fallback strategies per click/fill action |
| 🕵️ Stealth Mode | 12 JS patches bypass Cloudflare/bot detection |
| 🕷️ Smart Crawling | AI-ranked multi-page crawling with login-awareness |
| ⚡ Parallel Agents | Multiple URLs tested simultaneously |
| 📊 Rich Allure | Per-agent tests, bug tables, TC download, environment panel |
| 🔁 Jenkins CI/CD | Scheduled builds with parameterized runs |

---

## Project Structure

```
ai_tester_project/
├── run_agents.py                  ← Main entry point + parallel orchestration
├── conftest.py                    ← Allure environment, categories, fixtures
├── config.py                      ← Central config loader (reads config.env)
├── config.env                     ← ⚙️ Edit this to configure runs
├── pytest.ini                     ← pytest settings
├── requirements.txt               ← Python dependencies
├── Jenkinsfile                    ← CI/CD pipeline
├── check_ollama.py                ← Ollama health check for Jenkins
│
├── agents/
│   ├── agent_controller.py        ← Parallel ThreadPoolExecutor orchestration
│   └── ai_agent_worker.py         ← Single-page exploration engine
│
├── ai/
│   ├── ai_client.py               ← Ollama text generation wrapper
│   ├── ollama_client.py           ← Thread-safe Ollama (global lock)
│   ├── bug_detector.py            ← Visual (llava) + text + signal detection
│   ├── test_generator.py          ← TC generation from page content
│   └── parser.py                  ← Parses AI action decisions
│
├── brain/
│   ├── decision_engine.py         ← AI next-action decision
│   ├── action_executor.py         ← Self-healing click/fill executor
│   ├── smart_crawler.py           ← Multi-page AI-ranked crawling
│   ├── state_memory.py            ← Per-agent action history
│   └── exploration_tracker.py    ← Allure timeline attachment
│
├── browser/
│   ├── login_handler.py           ← Smart login (any site/form type)
│   ├── stealth.py                 ← Anti-bot JS patches + human behaviour
│   ├── dom_extractor.py           ← Page content extraction
│   ├── screenshot.py              ← Timestamped screenshot capture
│   ├── element_ranker.py          ← Element priority scoring
│   └── validator.py               ← Element existence checks
│
├── reporting/
│   ├── bug_reporter.py            ← Bug JSON save + Allure attach
│   ├── test_reporter.py           ← Run-level Allure logging
│   ├── testcase_writer.py         ← TC Excel save + Allure attach
│   ├── bug_report_viewer.py       ← HTML bug report generator
│   └── tc_viewer.py               ← HTML TC viewer generator
│
└── tests/
    ├── test_agent_results.py      ← Per-agent Allure tests (bugs + TCs)
    ├── test_bugs.py               ← Overall bug report
    └── test_generated_tcs.py     ← Overall TC report
```

---

## Allure Report Structure

```
Overview
├── Environment panel    — Run ID, URLs, browser, stealth, parallel agents
├── Executors panel      — Jenkins build info
└── Categories panel     — Critical/High/Visual/Medium/Low bugs

Behaviors
├── AI Autonomous Website Testing
│   └── Full agent run   — Run summary table + execution plan
│
├── Agent Results
│   ├── Agent-1: saucedemo.com     — bugs + TCs for this URL
│   └── Agent-2: the-internet      — bugs + TCs for this URL
│
├── Bug Reports
│   └── Overall bug report         — all bugs across all agents
│
└── AI Generated Test Cases
    └── All TCs                    — all TCs with Excel download
```

---

## Jenkins Parameters

| Parameter | Default | Description |
|-----------|---------|-------------|
| TARGET_URLS | saucedemo.com | Comma-separated URLs |
| BROWSER | chromium | chromium / firefox / webkit |
| MAX_STEPS | 1 | Steps per page |
| MAX_CRAWL_PAGES | 3 | Pages per URL |
| MAX_CRAWL_DEPTH | 2 | Link depth |
| PARALLEL_AGENTS | 1 | Simultaneous agents |
| OLLAMA_MODEL | llama3 | AI model |
| STEALTH_MODE | true | Bot bypass |
| LOGIN_EMAIL | — | Site credentials |
| LOGIN_PASSWORD | — | Site credentials |

---

## Practice Sites

| Site | Login | Good for |
|------|-------|----------|
| https://www.saucedemo.com | standard_user / secret_sauce | E-commerce flow |
| https://the-internet.herokuapp.com | — | 40+ test scenarios |
| https://demoqa.com/login | username / password | Forms & widgets |
| https://practicetestautomation.com/practice-test-login/ | student / Password123 | Login testing |
| https://opensource-demo.orangehrmlive.com | Admin / admin123 | Complex HR app |

---

## Phase Roadmap

| Phase | Feature | Status |
|-------|---------|--------|
| 1 | Smart Login, Visual Analysis, Self-Healing | ✅ Complete |
| 2A | Better Allure Reports | ✅ Complete |
| 2B | Playwright Stealth | ✅ Complete |
| 2C | Smart Crawling | ✅ Complete |
| 3 | Parallel Agents + Per-Agent Reports | ✅ Complete |
| 4 | MCP Integration (Ollama) | 🔜 Planned |

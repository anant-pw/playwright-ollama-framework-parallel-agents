# run_agents.py
#
# PHASE 3C: Per-agent Allure tests
# ──────────────────────────────────
# OLD: All agents inside ONE test → hard to see per-agent results
# NEW: Each agent gets its OWN Allure test entry showing:
#      - Agent ID, URL, duration, status
#      - Bugs found (count + severity breakdown)
#      - TCs generated (count + pages covered)
#      - Individual steps per page crawled
#
# In Allure Behaviors you will now see:
#   AI Autonomous Website Testing
#     └── Agent Results
#           ├── ✅ Agent-1: saucedemo.com (28m | 2 bugs | 10 TCs)
#           └── ✅ Agent-2: the-internet.herokuapp.com (22m | 1 bug | 8 TCs)

import allure
import os
import time
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from playwright.sync_api import Playwright, sync_playwright
from reporting.test_reporter import init_report, close_report
from config import CFG


# ── Thread-safe shared results ────────────────────────────────────────────────

class _SharedResults:
    def __init__(self):
        self._lock    = threading.Lock()
        self._results = []

    def add(self, result: dict):
        with self._lock:
            self._results.append(result)

    def all(self) -> list:
        with self._lock:
            return list(self._results)


_shared = _SharedResults()


# ── Main test — orchestrates agents ──────────────────────────────────────────

@allure.feature("AI Autonomous Website Testing")
@allure.story("Full agent run")
@allure.severity(allure.severity_level.CRITICAL)
def test_run_ai_agents(playwright: Playwright):
    """Orchestrates all agents and attaches run-level summary to Allure."""
    init_report()
    try:
        urls         = CFG.target_urls
        max_parallel = int(os.environ.get("PARALLEL_AGENTS", "1"))
        max_parallel = max(1, min(max_parallel, len(urls)))

        allure.attach(
            f"URLs:          {len(urls)}\n"
            f"Mode:          {'PARALLEL' if max_parallel > 1 else 'SEQUENTIAL'}\n"
            f"Agents:        {max_parallel}\n"
            f"Max pages:     {os.environ.get('MAX_CRAWL_PAGES', '5')}\n"
            f"Max steps:     {CFG.max_steps}\n"
            f"Stealth:       {getattr(CFG, 'stealth_mode', False)}\n"
            f"URLs:\n" + "\n".join(f"  {i+1}. {u}" for i, u in enumerate(urls)),
            name="Run Configuration",
            attachment_type=allure.attachment_type.TEXT,
        )
        allure.attach(CFG.summary(), name="Active Configuration",
                      attachment_type=allure.attachment_type.TEXT)

        run_start = time.time()

        if max_parallel == 1:
            # Sequential — use pytest's playwright fixture
            for i, url in enumerate(urls):
                _run_agent_sequential(playwright, url, f"Agent-{i+1}")
        else:
            # Parallel — each agent owns its playwright instance
            _run_agents_parallel(urls, max_parallel)

        total_duration = time.time() - run_start
        results        = _shared.all()

        # Run-level summary table
        _attach_run_summary(results, total_duration)

    finally:
        close_report()


def _run_agent_sequential(playwright, url: str, agent_id: str):
    """Run one agent sequentially using pytest's playwright fixture."""
    from agents.agent_controller import run_agent_with_crawling
    start  = time.time()
    bugs   = 0
    tcs    = 0
    status = "PASS"
    error  = None
    try:
        bugs, tcs = run_agent_with_crawling(playwright, url, agent_id)
    except Exception as e:
        status = "FAIL"
        error  = str(e)
    finally:
        _shared.add({
            "agent_id": agent_id, "url": url,
            "bugs": bugs, "tcs": tcs,
            "status": status, "duration": time.time() - start,
            "error": error,
        })


def _run_agents_parallel(urls: list, max_parallel: int):
    """Run agents in parallel threads."""
    print(f"\n[PARALLEL] Starting {len(urls)} agents ({max_parallel} at a time)...")

    def _worker(url: str, agent_id: str) -> dict:
        start = time.time()
        print(f"[PARALLEL] {agent_id} started: {url}")
        bugs, tcs, status, error = 0, 0, "PASS", None
        try:
            with sync_playwright() as pw:
                from agents.agent_controller import run_agent_with_crawling
                bugs, tcs = run_agent_with_crawling(pw, url, agent_id)
        except Exception as e:
            status = "FAIL"
            error  = str(e)
            import traceback
            traceback.print_exc()
        finally:
            duration = time.time() - start
            print(f"[PARALLEL] {agent_id} done in {duration:.0f}s: "
                  f"{bugs} bugs, {tcs} TCs")
        return {"agent_id": agent_id, "url": url, "bugs": bugs,
                "tcs": tcs, "status": status,
                "duration": time.time() - start, "error": error}

    with ThreadPoolExecutor(max_workers=max_parallel) as executor:
        futures = {
            executor.submit(_worker, url, f"Agent-{i+1}"): url
            for i, url in enumerate(urls)
        }
        for future in as_completed(futures):
            _shared.add(future.result())


def _attach_run_summary(results: list, total_duration: float):
    """Attach a clean summary table to the main Allure test."""
    if not results:
        return

    total_bugs = sum(r["bugs"] for r in results)
    total_tcs  = sum(r["tcs"]  for r in results)
    passed     = sum(1 for r in results if r["status"] == "PASS")
    failed     = sum(1 for r in results if r["status"] == "FAIL")

    lines = [
        "╔══════════════════════════════════════════════════════════╗",
        "║              PARALLEL AGENT RUN SUMMARY                 ║",
        "╠══════════════════════════════════════════════════════════╣",
        f"║  Total Duration : {total_duration:.0f}s ({total_duration/60:.1f} min)".ljust(57) + "║",
        f"║  Agents Run     : {len(results)} ({passed} passed, {failed} failed)".ljust(57) + "║",
        f"║  Total Bugs     : {total_bugs}".ljust(57) + "║",
        f"║  Total TCs      : {total_tcs}".ljust(57) + "║",
        "╠══════════════════════════════════════════════════════════╣",
        "║  Agent          Duration   Bugs   TCs    Status   URL   ║",
        "╠══════════════════════════════════════════════════════════╣",
    ]

    for r in sorted(results, key=lambda x: x["agent_id"]):
        icon = "✅" if r["status"] == "PASS" else "❌"
        url_short = r["url"].replace("https://", "")[:25]
        lines.append(
            f"║  {r['agent_id']:<12} "
            f"{r['duration']:>6.0f}s   "
            f"{r['bugs']:>4}   "
            f"{r['tcs']:>4}   "
            f"{icon} {r['status']:<5}  "
            f"{url_short:<25}║"
        )

    lines += [
        "╚══════════════════════════════════════════════════════════╝",
    ]

    allure.attach(
        "\n".join(lines),
        name="Agent Run Summary Table",
        attachment_type=allure.attachment_type.TEXT,
    )

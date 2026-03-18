# agents/agent_controller.py
#
# PHASE 3: Parallel Agents
# ─────────────────────────
# Multiple URLs now tested SIMULTANEOUSLY using ThreadPoolExecutor.
# Each agent runs in its own thread with its own browser instance.
#
# Key design decisions:
# 1. Each agent gets its OWN browser (not shared) — thread-safe
# 2. Ollama calls are sequential per-agent (Ollama is single-threaded)
#    but agents run in parallel — so total time ≈ slowest single agent
# 3. Results merged into one Allure report at the end
# 4. Thread-safe result collection using threading.Lock
# 5. PARALLEL_AGENTS=1 = old sequential behaviour (safe default)
#
# Time comparison:
#   Sequential: URL1(20min) + URL2(20min) + URL3(20min) = 60 min
#   Parallel:   URL1(20min) ║ URL2(20min) ║ URL3(20min) = 20 min ← 3x faster

import allure
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from playwright.sync_api import sync_playwright
from config import CFG
from reporting.test_reporter import log_test


# ── Thread-safe results collector ────────────────────────────────────────────

class AgentResults:
    """Thread-safe collector for parallel agent results."""
    def __init__(self):
        self._lock   = threading.Lock()
        self._results = []

    def add(self, agent_id: str, url: str, bugs: int, tcs: int,
            status: str, duration: float, error: str = None):
        with self._lock:
            self._results.append({
                "agent_id": agent_id,
                "url":      url,
                "bugs":     bugs,
                "tcs":      tcs,
                "status":   status,
                "duration": duration,
                "error":    error,
            })

    def all(self) -> list:
        with self._lock:
            return list(self._results)

    def summary(self) -> str:
        results = self.all()
        total_bugs = sum(r["bugs"] for r in results)
        total_tcs  = sum(r["tcs"]  for r in results)
        lines = [
            "Parallel Agent Results",
            "=" * 55,
            f"Agents run:      {len(results)}",
            f"Total bugs:      {total_bugs}",
            f"Total TCs:       {total_tcs}",
            f"Fastest agent:   {min(r['duration'] for r in results):.0f}s"
            if results else "",
            f"Slowest agent:   {max(r['duration'] for r in results):.0f}s"
            if results else "",
            "",
            "Per-Agent Results:",
            "-" * 55,
        ]
        for r in sorted(results, key=lambda x: x["agent_id"]):
            icon = "✅" if r["status"] == "PASS" else "❌"
            err  = f" ERROR: {r['error'][:50]}" if r["error"] else ""
            lines.append(
                f"  {icon} {r['agent_id']:10} | "
                f"{r['duration']:5.0f}s | "
                f"{r['bugs']} bugs | "
                f"{r['tcs']} TCs | "
                f"{r['url'][:40]}"
                f"{err}"
            )
        return "\n".join(lines)


# ── Main entry point ──────────────────────────────────────────────────────────

@allure.feature("AI Autonomous Website Testing")
@allure.story("Multi-agent execution controller")
def start_agents(playwright):
    """
    Start all agents — parallel if PARALLEL_AGENTS > 1, sequential otherwise.
    playwright fixture is passed but each parallel agent creates its own browser.
    """
    urls         = CFG.target_urls
    max_parallel = int(os.environ.get("PARALLEL_AGENTS", "1"))
    max_parallel = max(1, min(max_parallel, len(urls)))  # clamp to valid range

    allure.attach("\n".join(urls), name="Target URLs",
                  attachment_type=allure.attachment_type.TEXT)
    allure.attach(CFG.summary(), name="Active Configuration",
                  attachment_type=allure.attachment_type.TEXT)
    allure.attach(
        f"Mode:          {'PARALLEL' if max_parallel > 1 else 'SEQUENTIAL'}\n"
        f"Agents:        {max_parallel}\n"
        f"URLs to test:  {len(urls)}\n"
        f"Expected time: ~{_estimate_time(urls, max_parallel)} min",
        name="Execution Plan",
        attachment_type=allure.attachment_type.TEXT,
    )

    results   = AgentResults()
    run_start = time.time()

    if max_parallel == 1:
        # Sequential mode — use existing playwright fixture
        _run_sequential(playwright, urls, results)
    else:
        # Parallel mode — each agent creates its own playwright instance
        _run_parallel(urls, max_parallel, results)

    total_duration = time.time() - run_start

    # Attach final summary
    summary = results.summary()
    allure.attach(summary, name="Parallel Agent Summary",
                  attachment_type=allure.attachment_type.TEXT)

    print(f"\n[PARALLEL] All agents done in {total_duration:.0f}s")
    print(summary)


def _run_sequential(playwright, urls: list, results: AgentResults):
    """Run agents one after another (original behaviour)."""
    for i, url in enumerate(urls):
        agent_id = f"Agent-{i+1}"
        with allure.step(f"Agent {i+1} of {len(urls)}: {url}"):
            start = time.time()
            try:
                from agents.agent_controller import run_agent_with_crawling
                bugs, tcs = run_agent_with_crawling(playwright, url, agent_id)
                results.add(agent_id, url, bugs, tcs, "PASS",
                            time.time() - start)
            except Exception as e:
                print(f"[PARALLEL] {agent_id} failed: {e}")
                results.add(agent_id, url, 0, 0, "FAIL",
                            time.time() - start, str(e))


def _run_parallel(urls: list, max_parallel: int, results: AgentResults):
    """
    Run agents in parallel threads.
    Each agent creates its OWN sync_playwright instance — thread-safe.
    """
    print(f"\n[PARALLEL] Starting {len(urls)} agents "
          f"({max_parallel} at a time)...")

    def run_one_agent(url: str, agent_id: str) -> dict:
        """Runs in a thread — creates its own browser."""
        start = time.time()
        print(f"[PARALLEL] {agent_id} started: {url}")
        try:
            # Each thread needs its OWN sync_playwright context
            with sync_playwright() as pw:
                from agents.agent_controller import run_agent_with_crawling
                bugs, tcs = run_agent_with_crawling(pw, url, agent_id)

            duration = time.time() - start
            print(f"[PARALLEL] {agent_id} finished in {duration:.0f}s: "
                  f"{bugs} bugs, {tcs} TCs")
            return {"agent_id": agent_id, "url": url, "bugs": bugs,
                    "tcs": tcs, "status": "PASS", "duration": duration}

        except Exception as e:
            duration = time.time() - start
            print(f"[PARALLEL] {agent_id} FAILED in {duration:.0f}s: {e}")
            import traceback
            traceback.print_exc()
            return {"agent_id": agent_id, "url": url, "bugs": 0,
                    "tcs": 0, "status": "FAIL", "duration": duration,
                    "error": str(e)}

    # Submit all agents to thread pool
    with ThreadPoolExecutor(max_workers=max_parallel) as executor:
        futures = {
            executor.submit(run_one_agent, url, f"Agent-{i+1}"): url
            for i, url in enumerate(urls)
        }

        # Collect results as they complete
        for future in as_completed(futures):
            result = future.result()
            results.add(
                result["agent_id"], result["url"],
                result["bugs"], result["tcs"],
                result["status"], result["duration"],
                result.get("error"),
            )
            # Allure step per completed agent
            status_icon = "✅" if result["status"] == "PASS" else "❌"
            with allure.step(
                f"{status_icon} {result['agent_id']}: "
                f"{result['url'][:40]} "
                f"({result['duration']:.0f}s)"
            ):
                allure.attach(
                    f"Agent:    {result['agent_id']}\n"
                    f"URL:      {result['url']}\n"
                    f"Status:   {result['status']}\n"
                    f"Duration: {result['duration']:.0f}s\n"
                    f"Bugs:     {result['bugs']}\n"
                    f"TCs:      {result['tcs']}\n"
                    + (f"Error:    {result.get('error', '')}" if result.get('error') else ""),
                    name=f"{result['agent_id']} Result",
                    attachment_type=allure.attachment_type.TEXT,
                )


def run_agent_with_crawling(playwright_or_pw, entry_url: str,
                             agent_id: str) -> tuple:
    """
    Runs a single agent with smart multi-page crawling.
    Works both with pytest's playwright fixture AND with sync_playwright().
    Returns (total_bugs, total_tcs).
    """
    from browser.stealth import apply_stealth, post_navigation_pause, \
        pre_interaction_pause
    from browser.login_handler import login_if_needed
    from browser.screenshot import capture_step_screenshot
    from brain.smart_crawler import SmartCrawler
    from agents.ai_agent_worker import run_agent_on_page

    max_pages = int(os.environ.get("MAX_CRAWL_PAGES", "5"))
    max_depth = int(os.environ.get("MAX_CRAWL_DEPTH", "3"))

    total_bugs = 0
    total_tcs  = 0
    page_num   = 0

    launcher = getattr(playwright_or_pw, CFG.browser)
    browser  = launcher.launch(**CFG.browser_launch_kwargs())
    context  = browser.new_context(**CFG.browser_context_kwargs())

    if CFG.stealth_mode:
        apply_stealth(context)
        print(f"[STEALTH] {agent_id}: patches injected")

    console_errors  = []
    failed_requests = []
    context.on("console",  lambda msg: console_errors.append(msg.text)
               if msg.type == "error" else None)
    context.on("requestfailed", lambda req: failed_requests.append(
               f"{req.method} {req.url} - {req.failure}"))

    page = context.new_page()

    try:
        # Navigate to entry URL
        print(f"\n[{agent_id}] Starting: {entry_url}")
        loaded = _safe_goto(page, entry_url, CFG.page_timeout)
        if not loaded:
            return 0, 0

        if CFG.stealth_mode:
            post_navigation_pause()

        # Login if needed
        actual_entry = entry_url
        if CFG.stealth_mode:
            pre_interaction_pause()
        login_result = login_if_needed(page)
        if login_result.get("success"):
            actual_entry = page.url
            print(f"[{agent_id}] Logged in → {actual_entry}")
            console_errors.clear()
            failed_requests.clear()
            ss = capture_step_screenshot(page, f"{agent_id}_after_login")
            if ss and os.path.exists(ss):
                with open(ss, "rb") as f:
                    allure.attach(f.read(), name=f"{agent_id}: After Login",
                                  attachment_type=allure.attachment_type.PNG)
        elif login_result.get("skipped"):
            actual_entry = page.url
            print(f"[{agent_id}] Login skipped: {login_result.get('skip_reason')}")

        # Init crawler
        crawler        = SmartCrawler(
            entry_url      = actual_entry,
            original_entry = entry_url,
            max_pages      = max_pages,
            max_depth      = max_depth,
        )
        pages_to_process = [(actual_entry, 0, True)]

        while pages_to_process or not crawler.is_complete():
            if pages_to_process:
                next_url, depth, already_loaded = pages_to_process.pop(0)
            else:
                result = crawler.next_url()
                if result[0] is None:
                    break
                next_url, depth = result
                already_loaded  = False

            page_num += 1
            print(f"[{agent_id}] Page {page_num}/{max_pages}: {next_url[:50]}")

            with allure.step(
                f"[{agent_id}] Page {page_num}/{max_pages}: {next_url[:50]}"
            ):
                if not already_loaded:
                    loaded = _safe_goto(page, next_url, CFG.page_timeout)
                    if not loaded:
                        crawler.visited.add(next_url)
                        continue
                    if CFG.stealth_mode:
                        post_navigation_pause()

                page_title = ""
                try:
                    page_title = page.title()
                except Exception:
                    pass
                actual_url = page.url

                allure.attach(
                    f"Agent:  {agent_id}\n"
                    f"URL:    {actual_url}\n"
                    f"Title:  {page_title}\n"
                    f"Depth:  {depth}/{crawler.max_depth}\n"
                    f"Page:   {page_num}/{max_pages}",
                    name=f"{agent_id}: Page {page_num} Info",
                    attachment_type=allure.attachment_type.TEXT,
                )

                page_bugs, page_tcs = run_agent_on_page(
                    page=page, url=actual_url,
                    agent_id=f"{agent_id}-p{page_num}",
                    console_errors=console_errors,
                    failed_requests=failed_requests,
                    max_steps=CFG.max_steps,
                )

                total_bugs += page_bugs
                total_tcs  += page_tcs
                print(f"[{agent_id}] Page {page_num}: "
                      f"{page_bugs} bugs, {page_tcs} TCs")

                with allure.step("Discover links"):
                    added = crawler.add_links(page, actual_url, depth)
                    allure.attach(
                        f"New pages queued: {added}\n"
                        f"Queue remaining:  {len(crawler.queue)}",
                        name="Crawl Progress",
                        attachment_type=allure.attachment_type.TEXT,
                    )

                crawler.mark_visited(next_url, depth,
                                     title=page_title,
                                     bugs_found=page_bugs,
                                     tcs_generated=page_tcs)
                console_errors.clear()
                failed_requests.clear()

                if page_num >= max_pages:
                    break

                while not crawler.is_complete():
                    result = crawler.next_url()
                    if result[0] is None:
                        break
                    pages_to_process.append((result[0], result[1], False))
                    break

        crawler.attach_crawl_map()
        log_test(agent_id, entry_url, "Exploratory Testing", "PASS")

    except Exception as e:
        print(f"[{agent_id}] Error: {e}")
        import traceback
        traceback.print_exc()
        log_test(agent_id, entry_url, "Exploratory Testing", "FAIL")
        raise
    finally:
        try:
            page.close()
            context.close()
            browser.close()
        except Exception:
            pass

    print(f"[{agent_id}] Complete: {page_num} pages, "
          f"{total_bugs} bugs, {total_tcs} TCs")
    return total_bugs, total_tcs


def _safe_goto(page, url: str, timeout: int) -> bool:
    from playwright.sync_api import TimeoutError as PWTimeout
    for wait_until, t in [
        ("domcontentloaded", timeout),
        ("commit",           timeout),
        ("domcontentloaded", timeout * 2),
    ]:
        try:
            page.goto(url, wait_until=wait_until, timeout=t)
            print(f"[NAV] Loaded {url} (wait={wait_until})")
            return True
        except PWTimeout:
            print(f"[WARN] Timeout with wait={wait_until}, trying next...")
        except Exception as e:
            print(f"[WARN] Navigation error: {e}")
            break
    return False


def _estimate_time(urls: list, max_parallel: int) -> int:
    """Rough estimate of total run time in minutes."""
    mins_per_url = 20  # avg based on our runs
    batches      = (len(urls) + max_parallel - 1) // max_parallel
    return batches * mins_per_url

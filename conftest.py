# conftest.py
#
# FIX: browser_context_args no longer triggers stealth JS patches
# Stealth JS is applied ONCE by agent_controller via apply_stealth(context)
# conftest only sets HTTP headers/viewport — not JS patches
# This eliminates the duplicate "[STEALTH] JS patches injected" print

import pytest
import allure
import subprocess
import os
import platform
import json
from config import CFG


# ── Browser fixtures ──────────────────────────────────────────────────────────

@pytest.fixture(scope="session")
def browser_type_launch_args():
    return CFG.browser_launch_kwargs()


@pytest.fixture(scope="session")
def browser_context_args():
    # Return context kwargs WITHOUT triggering apply_stealth()
    # Stealth JS is applied by agent_controller after context creation
    return CFG.browser_context_kwargs()


@pytest.fixture
def page(browser):
    context = browser.new_context(**CFG.browser_context_kwargs())
    pg = context.new_page()
    yield pg
    try:
        allure.attach(pg.url, name="Final URL",
                      attachment_type=allure.attachment_type.TEXT)
    except Exception:
        pass
    context.close()


# ── Session start: write allure metadata AFTER clean-alluredir ───────────────

def pytest_sessionstart(session):
    from run_context import RUN_ID, BUG_RUN_DIR, TC_RUN_FILE, SCREENSHOT_RUN_DIR
    results_dir = _ensure_results_dir()
    _write_environment(results_dir, RUN_ID, BUG_RUN_DIR,
                       TC_RUN_FILE, SCREENSHOT_RUN_DIR)
    _write_executor(results_dir)
    _write_categories(results_dir)


def _ensure_results_dir() -> str:
    results_dir = CFG.allure_results_dir
    if not os.path.isabs(results_dir):
        results_dir = os.path.join(os.getcwd(), results_dir)
    os.makedirs(results_dir, exist_ok=True)
    return results_dir


def _write_environment(results_dir, RUN_ID, BUG_RUN_DIR,
                        TC_RUN_FILE, SCREENSHOT_RUN_DIR):
    try:
        import platform as _p
        parallel = os.environ.get("PARALLEL_AGENTS", "1")
        lines = [
            f"Run.ID={RUN_ID}",
            f"Target.URLs={', '.join(CFG.target_urls)}",
            f"Browser={CFG.browser}",
            f"Headless={CFG.headless}",
            f"Stealth.Mode={getattr(CFG, 'stealth_mode', False)}",
            f"Parallel.Agents={parallel}",
            f"Max.Steps={CFG.max_steps}",
            f"Max.Crawl.Pages={os.environ.get('MAX_CRAWL_PAGES', '5')}",
            f"Ollama.Host={CFG.ollama_host}",
            f"Ollama.Model={CFG.ollama_model}",
            f"Login.Email={CFG.login_email or 'not configured'}",
            f"Page.Timeout={CFG.page_timeout}ms",
            f"Viewport={CFG.viewport_width}x{CFG.viewport_height}",
            f"Python={_p.python_version()}",
            f"OS={_p.system()} {_p.release()}",
        ]
        env_file = os.path.join(results_dir, "environment.properties")
        with open(env_file, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))
        print(f"[ALLURE] environment.properties written ({len(lines)} properties)")
    except Exception as e:
        print(f"[ALLURE] environment.properties error: {e}")


def _write_executor(results_dir):
    try:
        build_url    = os.environ.get("BUILD_URL", "")
        build_number = os.environ.get("BUILD_NUMBER", "local")
        job_name     = os.environ.get("JOB_NAME", "AI-Test-Framework")
        jenkins_url  = os.environ.get("JENKINS_URL", "")
        executor = {
            "name":       job_name or "AI Test Framework",
            "type":       "jenkins" if jenkins_url else "local",
            "url":        jenkins_url or "http://localhost:9090",
            "buildOrder": int(build_number) if build_number.isdigit() else 1,
            "buildName":  f"#{build_number}",
            "buildUrl":   build_url or "",
            "reportUrl":  f"{build_url}allure" if build_url else "",
            "reportName": "Allure Report",
        }
        with open(os.path.join(results_dir, "executor.json"), "w") as f:
            json.dump(executor, f, indent=2)
        print(f"[ALLURE] executor.json written")
    except Exception as e:
        print(f"[ALLURE] executor.json error: {e}")


def _write_categories(results_dir):
    categories = [
        {"name": "Critical Bugs",
         "messageRegex": ".*\\[CRITICAL\\].*",
         "matchedStatuses": ["failed"]},
        {"name": "High Severity Bugs",
         "messageRegex": ".*\\[HIGH\\].*",
         "matchedStatuses": ["failed"]},
        {"name": "Visual Bugs (llava detected)",
         "messageRegex": ".*visual.*|.*layout.*|.*broken.*image.*",
         "matchedStatuses": ["failed"]},
        {"name": "Medium Severity Bugs",
         "messageRegex": ".*\\[MEDIUM\\].*",
         "matchedStatuses": ["failed"]},
        {"name": "Low Severity Bugs",
         "messageRegex": ".*\\[LOW\\].*",
         "matchedStatuses": ["failed"]},
        {"name": "Test Infrastructure Issues",
         "matchedStatuses": ["broken"]},
        {"name": "Skipped Tests",
         "matchedStatuses": ["skipped"]},
    ]
    try:
        with open(os.path.join(results_dir, "categories.json"), "w") as f:
            json.dump(categories, f, indent=2)
        print(f"[ALLURE] categories.json written ({len(categories)} categories)")
    except Exception as e:
        print(f"[ALLURE] categories.json error: {e}")


# ── Session finish ────────────────────────────────────────────────────────────

def pytest_sessionfinish(session, exitstatus):
    from run_context import RUN_ID
    print(f"\n{'─'*60}")
    print(f"[RUN] Completed: {RUN_ID}")
    _generate_allure_report()
    _generate_bug_report(RUN_ID)
    _generate_tc_viewer(RUN_ID)
    print("─" * 60)


def _generate_allure_report():
    results_dir = os.path.abspath(CFG.allure_results_dir)
    report_dir  = os.path.abspath(CFG.allure_report_dir)
    if not os.path.exists(results_dir):
        return
    result_files = [f for f in os.listdir(results_dir) if f.endswith(".json")]
    if not result_files:
        print("[ALLURE] No results — skipping.")
        return
    print(f"[ALLURE] {len(result_files)} result(s). Generating report...")
    try:
        gen = subprocess.run(
            ["allure", "generate", results_dir, "--clean", "-o", report_dir],
            capture_output=True, text=True, timeout=60,
        )
        if gen.returncode == 0:
            index = os.path.join(report_dir, "index.html")
            print(f"[ALLURE] -> {index}")
            _open(index)
            return
        print(f"[ALLURE] generate failed: {gen.stderr.strip()}")
    except FileNotFoundError:
        pass
    except subprocess.TimeoutExpired:
        print("[ALLURE] generate timed out.")
    try:
        subprocess.Popen(["allure", "serve", results_dir])
    except FileNotFoundError:
        print(f"[ALLURE] Run manually: allure serve {results_dir}")


def _generate_bug_report(run_id):
    try:
        import glob
        bug_dir = os.path.join(CFG.bug_reports_dir, run_id)
        if not os.path.isdir(bug_dir) or \
           not glob.glob(os.path.join(bug_dir, "bug_*.json")):
            print(f"[BUG REPORT] No bugs in run {run_id}.")
            return
        from reporting.bug_report_viewer import generate_html_report, open_report
        path = generate_html_report(run_id)
        if path:
            open_report(path)
    except Exception as e:
        print(f"[BUG REPORT] Error: {e}")


def _generate_tc_viewer(run_id):
    try:
        from reporting.tc_viewer import generate_html_viewer, open_viewer
        path = generate_html_viewer(run_id)
        if path:
            open_viewer(path)
    except Exception as e:
        print(f"[TC VIEWER] Error: {e}")


def _open(path):
    try:
        s = platform.system()
        if s == "Windows":  os.startfile(path)
        elif s == "Darwin": subprocess.Popen(["open", path])
        else:               subprocess.Popen(["xdg-open", path])
    except Exception as e:
        print(f"Could not open {path}: {e}")

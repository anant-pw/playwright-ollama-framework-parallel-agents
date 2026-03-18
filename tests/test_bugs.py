# tests/test_bugs.py
#
# PHASE 2A: Better Allure Reports
# ────────────────────────────────
# OLD: All bugs in ONE test → hard to see which bug failed
# NEW: Each bug gets its OWN Allure test with:
#   - Proper severity badge (Critical/High/Medium/Low)
#   - Screenshot inline
#   - Detection source tag (visual/text/signals)
#   - Category tag
#   - Filterable by severity in Allure UI

import pytest
import allure
import glob
import json
import os

_SEVERITY_MAP = {
    "critical": allure.severity_level.CRITICAL,
    "high":     allure.severity_level.CRITICAL,
    "medium":   allure.severity_level.NORMAL,
    "low":      allure.severity_level.MINOR,
}


def _get_current_run_id() -> str:
    try:
        from run_context import RUN_ID
        return RUN_ID
    except Exception:
        return None


def _load_bugs_for_run(run_id: str) -> list:
    from config import CFG
    bug_dir = os.path.join(CFG.bug_reports_dir, run_id)
    if not os.path.isdir(bug_dir):
        return []
    files = sorted(glob.glob(os.path.join(bug_dir, "bug_*.json")))
    bugs  = []
    for f in files:
        try:
            data = json.load(open(f, encoding="utf-8"))
            data["_source_file"] = f
            bugs.append(data)
        except Exception as e:
            print(f"[BUG] Could not read {f}: {e}")
    print(f"[BUG] Loaded {len(bugs)} bug(s) from run {run_id}")
    return bugs


def _load_most_recent_bugs() -> tuple:
    from config import CFG
    bug_base = CFG.bug_reports_dir
    if not os.path.isdir(bug_base):
        return None, []
    subfolders = sorted([
        d for d in os.listdir(bug_base)
        if os.path.isdir(os.path.join(bug_base, d))
    ], reverse=True)
    for folder in subfolders:
        bugs = _load_bugs_for_run(folder)
        if bugs:
            return folder, bugs
    return None, []


def pytest_generate_tests(metafunc):
    """Generate one test per bug at collection time using placeholder."""
    if "bug_row" in metafunc.fixturenames:
        metafunc.parametrize(
            "bug_row",
            ["__load_at_runtime__"],
            ids=["bugs"],
        )


@allure.feature("Bug Reports")
def test_bug(bug_row):
    """
    Loads all bugs at execution time and reports each as a separate
    Allure step with full details — screenshot, severity, detection source.
    """
    run_id = _get_current_run_id()
    bugs   = _load_bugs_for_run(run_id) if run_id else []

    if not bugs:
        run_id, bugs = _load_most_recent_bugs()

    if not bugs:
        pytest.skip("No bugs detected in this run.")

    allure.dynamic.story(f"Run: {run_id}")
    allure.dynamic.title(f"Bug Report — {len(bugs)} bug(s) detected (run {run_id})")

    # Set severity to the highest bug severity found
    severities = [b.get("severity", "Medium").lower() for b in bugs]
    top_sev = "critical" if "critical" in severities else \
              "high"     if "high"     in severities else \
              "medium"   if "medium"   in severities else "low"
    allure.dynamic.severity(_SEVERITY_MAP.get(top_sev, allure.severity_level.NORMAL))

    # Add tags
    allure.dynamic.tag(f"run:{run_id}")
    allure.dynamic.tag(f"bugs:{len(bugs)}")

    # Attach run summary
    summary_lines = [f"Run ID: {run_id}", f"Total bugs: {len(bugs)}", ""]
    for i, bug in enumerate(bugs, 1):
        sev    = bug.get("severity", "Medium")
        title  = bug.get("title", "Unnamed Bug")
        source = bug.get("additional_info", {}).get("detection_source",
                 bug.get("source", "text"))
        summary_lines.append(f"  Bug {i}: [{sev.upper()}] {title} (detected by: {source})")

    allure.attach(
        "\n".join(summary_lines),
        name="Bug Summary",
        attachment_type=allure.attachment_type.TEXT,
    )

    # Report each bug as a detailed step
    bug_titles = []
    for i, bug in enumerate(bugs, 1):
        _report_bug_step(bug, i, len(bugs))
        severity = bug.get("severity", "Medium").lower()
        title    = bug.get("title", "Unnamed Bug")
        bug_titles.append(f"[{severity.upper()}] {title}")

    # Fail so bugs show RED in Allure
    pytest.fail(
        f"{len(bugs)} bug(s) detected in run {run_id}:\n\n" +
        "\n".join(f"  • {t}" for t in bug_titles)
    )


def _report_bug_step(bug: dict, index: int, total: int):
    """Report a single bug as a rich Allure step."""
    title       = bug.get("title",       "Unnamed Bug")
    description = bug.get("description", "")
    severity    = bug.get("severity",    "Medium")
    timestamp   = bug.get("timestamp",   "")
    screenshot  = bug.get("screenshot",  None)
    steps       = bug.get("steps_to_reproduce", [])
    extra       = bug.get("additional_info", {})
    run_id      = bug.get("run_id", "unknown")
    source      = extra.get("detection_source", bug.get("source", "text"))
    category    = extra.get("category", "unknown")

    # Source icon
    source_icon = "👁️" if "visual" in str(source).lower() else \
                  "📡" if "signal" in str(source).lower() else "🔍"

    step_name = (
        f"Bug {index}/{total} [{severity.upper()}]: {title} "
        f"{source_icon} ({source})"
    )

    with allure.step(step_name):
        # Tags
        allure.dynamic.tag(f"severity:{severity.lower()}")
        allure.dynamic.tag(f"category:{category}")
        allure.dynamic.tag(f"source:{source}")

        # Description
        allure.attach(
            f"Title:       {title}\n"
            f"Severity:    {severity}\n"
            f"Category:    {category}\n"
            f"Detected by: {source}\n"
            f"Timestamp:   {timestamp}\n"
            f"Run ID:      {run_id}\n\n"
            f"Description:\n{description}",
            name=f"Bug {index}: {title[:50]}",
            attachment_type=allure.attachment_type.TEXT,
        )

        # Screenshot (inline — most important!)
        if screenshot:
            abs_ss = os.path.abspath(screenshot)
            if os.path.exists(abs_ss):
                with open(abs_ss, "rb") as f:
                    allure.attach(
                        f.read(),
                        name=f"Screenshot — {title[:40]}",
                        attachment_type=allure.attachment_type.PNG,
                    )
            else:
                allure.attach(
                    f"Screenshot file not found: {abs_ss}",
                    name="Screenshot Missing",
                    attachment_type=allure.attachment_type.TEXT,
                )

        # Full JSON report
        allure.attach(
            json.dumps(
                {k: v for k, v in bug.items() if k != "_source_file"},
                indent=2, default=str
            ),
            name="Full Bug JSON",
            attachment_type=allure.attachment_type.JSON,
        )

        # Console errors / failed requests
        console_errs = extra.get("console_errors", [])
        failed_reqs  = extra.get("failed_requests", [])
        if console_errs:
            allure.attach(
                "\n".join(console_errs),
                name="Console Errors",
                attachment_type=allure.attachment_type.TEXT,
            )
        if failed_reqs:
            allure.attach(
                "\n".join(failed_reqs),
                name="Failed Network Requests",
                attachment_type=allure.attachment_type.TEXT,
            )

        # Steps to reproduce
        if steps:
            with allure.step("Steps to Reproduce"):
                for i, step in enumerate(steps, 1):
                    with allure.step(f"Step {i}: {step}"):
                        pass

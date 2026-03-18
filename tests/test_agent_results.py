# tests/test_agent_results.py
#
# PHASE 3D: Per-agent Allure tests with correct bug/TC filtering
# FIX: Filters bugs by agent_id field saved in bug JSON (not URL matching)

import pytest
import allure
import glob
import json
import os
from run_agents import _shared


def _get_run_id():
    try:
        from run_context import RUN_ID
        return RUN_ID
    except Exception:
        return None


def _load_bugs_for_agent(run_id: str, agent_id: str) -> list:
    """Load bugs tagged with this specific agent_id."""
    from config import CFG
    bug_dir = os.path.join(CFG.bug_reports_dir, run_id)
    if not os.path.isdir(bug_dir):
        return []

    all_bugs  = []
    my_bugs   = []
    untagged  = []

    for f in sorted(glob.glob(os.path.join(bug_dir, "bug_*.json"))):
        try:
            data = json.load(open(f, encoding="utf-8"))
            data["_file"] = f
            all_bugs.append(data)
            # Check top-level agent_id field (new format)
            bug_agent = data.get("agent_id", "")
            # Also check additional_info (fallback)
            if not bug_agent:
                bug_agent = data.get("additional_info", {}).get("agent_id", "")

            if bug_agent == agent_id:
                my_bugs.append(data)
            elif not bug_agent:
                untagged.append(data)
        except Exception:
            pass

    # If no bugs have agent_id (old runs), distribute all evenly
    if not any(b.get("agent_id") for b in all_bugs) and all_bugs:
        urls   = [r["url"] for r in _shared.all()]
        idx    = next((i for i, r in enumerate(_shared.all())
                       if r["agent_id"] == agent_id), 0)
        n      = len(urls) if urls else 1
        chunk  = len(all_bugs) // n
        start  = idx * chunk
        return all_bugs[start:start + chunk] if chunk else []

    return my_bugs


def _load_tcs_for_agent(run_id: str, url: str) -> list:
    """Load TCs for this agent's URL."""
    tc_file = os.path.join("generated_test_cases", run_id, "test_cases.xlsx")
    if not os.path.exists(tc_file):
        return []
    try:
        import pandas as pd
        df         = pd.read_excel(tc_file)
        url_domain = url.replace("https://","").replace("http://","").split("/")[0]
        mask       = df["URL"].astype(str).str.contains(url_domain, na=False)
        return df[mask].to_dict("records")
    except Exception:
        return []


def pytest_generate_tests(metafunc):
    if "agent_result" in metafunc.fixturenames:
        from config import CFG
        urls   = CFG.target_urls
        params = []
        ids    = []
        for i, url in enumerate(urls):
            agent_id = f"Agent-{i+1}"
            params.append({"agent_id": agent_id, "url": url, "index": i+1})
            domain = url.replace("https://","").replace("http://","").split("/")[0]
            ids.append(f"{agent_id}:{domain}")
        metafunc.parametrize("agent_result", params, ids=ids)


@allure.feature("Agent Results")
def test_agent_result(agent_result):
    agent_id = agent_result["agent_id"]
    url      = agent_result["url"]
    run_id   = _get_run_id()

    results    = _shared.all()
    agent_data = next((r for r in results if r["agent_id"] == agent_id), None)

    allure.dynamic.story(f"Run: {run_id}")
    allure.dynamic.title(f"{agent_id}: {url}")

    # ── Agent Summary ─────────────────────────────────────────────────────────
    if agent_data:
        duration = agent_data.get("duration", 0)
        status   = agent_data.get("status", "UNKNOWN")
        bugs     = agent_data.get("bugs", 0)
        tcs      = agent_data.get("tcs", 0)

        allure.dynamic.severity(
            allure.severity_level.CRITICAL if bugs > 0
            else allure.severity_level.NORMAL
        )
        allure.attach(
            f"┌─────────────────────────────────┐\n"
            f"│  {agent_id} Summary              \n"
            f"├─────────────────────────────────┤\n"
            f"│  URL      : {url[:45]}\n"
            f"│  Status   : {'✅ PASS' if status=='PASS' else '❌ FAIL'}\n"
            f"│  Duration : {duration:.0f}s ({duration/60:.1f} min)\n"
            f"│  Bugs     : {bugs}\n"
            f"│  TCs      : {tcs}\n"
            f"│  Run ID   : {run_id}\n"
            f"└─────────────────────────────────┘",
            name=f"{agent_id} Summary",
            attachment_type=allure.attachment_type.TEXT,
        )

    # ── Bugs ──────────────────────────────────────────────────────────────────
    bugs_list = _load_bugs_for_agent(run_id, agent_id) if run_id else []

    with allure.step(f"🐛 Bugs Found: {len(bugs_list)}"):
        if not bugs_list:
            allure.attach("No bugs detected on this URL.",
                          name="Bug Status",
                          attachment_type=allure.attachment_type.TEXT)
        else:
            # Summary table
            rows = [f"{'#':<4} {'Severity':<10} {'Source':<14} {'Title'}",
                    "─" * 65]
            for i, bug in enumerate(bugs_list, 1):
                sev    = bug.get("severity", "Medium")
                title  = bug.get("title", "?")[:40]
                info   = bug.get("additional_info", {})
                source = info.get("detection_source", "text")
                icon   = "👁️" if "visual" in source.lower() else \
                         "📡" if "signal" in source.lower() else "🔍"
                rows.append(f"{i:<4} {sev:<10} {icon} {source:<12} {title}")
            allure.attach("\n".join(rows), name="Bug Table",
                          attachment_type=allure.attachment_type.TEXT)

            # Per-bug step with screenshot
            for i, bug in enumerate(bugs_list, 1):
                sev    = bug.get("severity", "Medium")
                title  = bug.get("title", "?")
                info   = bug.get("additional_info", {})
                source = info.get("detection_source", "text")
                icon   = "👁️" if "visual" in source.lower() else \
                         "📡" if "signal" in source.lower() else "🔍"

                with allure.step(f"{icon} Bug {i} [{sev}]: {title}"):
                    allure.attach(
                        f"Title:       {title}\n"
                        f"Severity:    {sev}\n"
                        f"Detected by: {source}\n"
                        f"URL:         {info.get('url', url)}\n"
                        f"Description: {bug.get('description', '')}",
                        name=f"Bug {i} Details",
                        attachment_type=allure.attachment_type.TEXT,
                    )
                    ss = bug.get("screenshot")
                    if ss and os.path.exists(os.path.abspath(ss)):
                        with open(os.path.abspath(ss), "rb") as f:
                            allure.attach(f.read(), name=f"Bug {i} Screenshot",
                                          attachment_type=allure.attachment_type.PNG)

    # ── TCs ───────────────────────────────────────────────────────────────────
    tcs_list = _load_tcs_for_agent(run_id, url) if run_id else []

    with allure.step(f"🧪 Test Cases Generated: {len(tcs_list)}"):
        if not tcs_list:
            allure.attach(
                "No TCs for this URL — Ollama may have timed out.",
                name="TC Status",
                attachment_type=allure.attachment_type.TEXT,
            )
        else:
            # Summary table
            rows = [f"{'#':<4} {'TestID':<20} {'Title'}", "─" * 65]
            for i, tc in enumerate(tcs_list, 1):
                tc_id = str(tc.get("TestID", ""))[:18]
                title = str(tc.get("Title", ""))[:42]
                rows.append(f"{i:<4} {tc_id:<20} {title}")
            allure.attach("\n".join(rows), name="TC Table",
                          attachment_type=allure.attachment_type.TEXT)

            # Group by page
            from collections import defaultdict
            by_page = defaultdict(list)
            for tc in tcs_list:
                by_page[str(tc.get("URL", url))].append(tc)

            for page_url, page_tcs in by_page.items():
                pg = page_url.replace("https://","").replace("http://","")
                with allure.step(f"📄 {pg[:50]} — {len(page_tcs)} TCs"):
                    for tc in page_tcs:
                        tc_id = str(tc.get("TestID", ""))
                        title = str(tc.get("Title", "Untitled"))
                        with allure.step(f"🧪 {tc_id}: {title[:55]}"):
                            allure.attach(
                                f"ID:       {tc_id}\n"
                                f"Title:    {title}\n"
                                f"Steps:    {tc.get('Steps','')}\n"
                                f"Expected: {tc.get('ExpectedResult','')}",
                                name=f"{tc_id} Details",
                                attachment_type=allure.attachment_type.TEXT,
                            )

            # Excel download
            try:
                import base64
                tc_file = os.path.join("generated_test_cases", run_id,
                                        "test_cases.xlsx")
                if os.path.exists(tc_file):
                    with open(tc_file, "rb") as f:
                        b64 = base64.b64encode(f.read()).decode()
                    allure.attach(
                        f'<!DOCTYPE html><html><body style="font-family:sans-serif;padding:20px">'
                        f'<h3>{agent_id} — {len(tcs_list)} TCs for {url}</h3>'
                        f'<a href="data:application/vnd.openxmlformats-officedocument'
                        f'.spreadsheetml.sheet;base64,{b64}" '
                        f'download="test_cases_{run_id}.xlsx" '
                        f'style="padding:10px 20px;background:#0052cc;color:white;'
                        f'border-radius:6px;text-decoration:none;font-weight:600">'
                        f'⬇ Download TCs (Excel)</a></body></html>',
                        name="Download TCs",
                        attachment_type=allure.attachment_type.HTML,
                    )
            except Exception:
                pass

    # ── Fail if bugs found (intentional — shows RED in Allure) ───────────────
    if agent_data and agent_data.get("status") == "FAIL":
        pytest.fail(f"{agent_id} failed: {agent_data.get('error','unknown')}")

    if bugs_list:
        severities = [b.get("severity","Medium").lower() for b in bugs_list]
        top = ("critical" if "critical" in severities else
               "high"     if "high"     in severities else
               "medium"   if "medium"   in severities else "low")
        allure.dynamic.severity({
            "critical": allure.severity_level.CRITICAL,
            "high":     allure.severity_level.CRITICAL,
            "medium":   allure.severity_level.NORMAL,
            "low":      allure.severity_level.MINOR,
        }.get(top, allure.severity_level.NORMAL))
        pytest.fail(
            f"{agent_id} found {len(bugs_list)} bug(s) on {url}:\n" +
            "\n".join(f"  • [{b.get('severity','?')}] {b.get('title','?')}"
                      for b in bugs_list)
        )

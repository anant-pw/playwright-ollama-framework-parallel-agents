# agents/ai_agent_worker.py
# FIX: Passes agent_id to generate_bug_report so bugs are tagged per-agent

import allure
import os
from playwright.sync_api import Page, Playwright
from config import CFG

from ai.bug_detector import detect_bug, collect_page_signals
from ai.test_generator import generate_test_cases
from browser.dom_extractor import extract_page_info
from browser.screenshot import capture_bug_screenshot, capture_step_screenshot
from reporting.bug_reporter import save_bug_report, generate_bug_report
from reporting.test_reporter import log_test
from brain.decision_engine import decide_next_action
from brain.action_executor import execute_action
from brain.state_memory import StateMemory
from brain.exploration_tracker import ExplorationTracker


def _safe_attach_screenshot(ss_path, name):
    if ss_path and isinstance(ss_path, str) and os.path.exists(ss_path):
        try:
            with open(ss_path, "rb") as f:
                allure.attach(f.read(), name=name,
                              attachment_type=allure.attachment_type.PNG)
        except Exception:
            pass


def run_agent_on_page(page: Page, url: str, agent_id: str,
                      console_errors=None, failed_requests=None,
                      max_steps=None) -> tuple:
    console_errors  = console_errors  or []
    failed_requests = failed_requests or []
    max_steps       = max_steps       or CFG.max_steps

    # Strip page suffix: "Agent-1-p2" → "Agent-1"
    base_agent_id = agent_id.split("-p")[0] if "-p" in agent_id else agent_id

    memory        = StateMemory()
    tracker       = ExplorationTracker()
    bugs_found    = 0
    tcs_generated = 0

    for step_num in range(1, max_steps + 1):
        with allure.step(f"Step {step_num} of {max_steps}"):
            current_url = page.url
            page_title  = ""
            try:
                page_title = page.title()
            except Exception:
                pass

            with allure.step("Extract DOM"):
                try:
                    page_text, buttons, links, inputs = extract_page_info(page)
                except Exception as e:
                    print(f"[WARN] DOM extraction failed: {e}")
                    page_text, buttons, links, inputs = "", [], [], []
                allure.attach(page_text[:3000], name="Page Text",
                              attachment_type=allure.attachment_type.TEXT)

            with allure.step("Capture screenshot"):
                ss_path = capture_step_screenshot(page, f"step_{step_num}")
                _safe_attach_screenshot(ss_path, f"Screenshot - Step {step_num}")

            with allure.step("Generate test cases"):
                try:
                    saved_rows = generate_test_cases(
                        page_text, current_url,
                        buttons=buttons, inputs=inputs,
                        links=links, page_title=page_title,
                    )
                    if isinstance(saved_rows, list):
                        tcs_generated += len(saved_rows)
                except Exception as e:
                    print(f"[WARN] TC generation failed: {e}")

            with allure.step("Bug detection"):
                try:
                    page_signals = collect_page_signals(page)
                    page_signals["console_errors"]  = list(console_errors)
                    page_signals["failed_requests"] = list(failed_requests)
                    bug = detect_bug(page_text, page_signals=page_signals,
                                     screenshot_path=ss_path)
                except Exception as e:
                    print(f"[WARN] Bug detection failed: {e}")
                    bug = {"found": False}

                if bug.get("found"):
                    bugs_found += 1
                    source = bug.get("source", "text")
                    with allure.step(
                        f"Bug [{bug['severity']}] ({source}): {bug['title']}"
                    ):
                        bug_ss  = capture_bug_screenshot(
                            page, label=f"bug_step{step_num}")
                        bug_data = {
                            "title":       bug["title"],
                            "description": bug["description"],
                            "severity":    bug["severity"],
                            "steps":       [],
                            "screenshot":  bug_ss,
                            "source":      source,
                            "additional_info": {
                                "category":         bug.get("category"),
                                "detection_source": source,
                                "url":              current_url,
                                "page_title":       page_title,
                                "console_errors":   console_errors[:5],
                                "failed_requests":  failed_requests[:5],
                                "agent_id":         base_agent_id,
                            }
                        }
                        bug_report = generate_bug_report(
                            bug_data, page_text,
                            allure_attach=True,
                            agent_id=base_agent_id,
                        )
                        save_bug_report(bug_report)
                        _safe_attach_screenshot(
                            bug_ss, f"Bug Screenshot - Step {step_num}")

            with allure.step("AI decision"):
                try:
                    decision = decide_next_action(
                        page_text, buttons, links, inputs,
                        memory.history(),
                        page_title=page_title,
                        current_url=current_url,
                    )
                except Exception as e:
                    print(f"[WARN] AI decision failed: {e}")
                    decision = "stop"
                allure.attach(decision, name="AI Decision",
                              attachment_type=allure.attachment_type.TEXT)

            with allure.step(f"Execute: {decision}"):
                if CFG.stealth_mode:
                    from browser.stealth import pre_interaction_pause
                    pre_interaction_pause()
                try:
                    action_result = execute_action(page, decision)
                except Exception as e:
                    print(f"[WARN] Action execution failed: {e}")
                    action_result = f"error: {e}"
                memory.add_action(f"Step {step_num}: {action_result}")
                tracker.add(action_result, page.url)
                allure.attach(action_result, name="Action Result",
                              attachment_type=allure.attachment_type.TEXT)

            console_errors.clear()
            failed_requests.clear()

            if "stop" in action_result.lower() or decision == "stop":
                with allure.step("Agent chose to stop"):
                    pass
                break

    tracker.attach_report()
    return bugs_found, tcs_generated


def run_agent(playwright: Playwright, start_url: str, agent_id: str):
    from agents.agent_controller import run_agent_with_crawling
    try:
        allure.dynamic.title(f"Agent: {agent_id} -> {start_url}")
    except Exception:
        pass
    run_agent_with_crawling(playwright, start_url, agent_id)
    log_test(agent_id, start_url, "Exploratory Testing", "PASS")

---
name: qa-agent
description: Runs the QA agent for a bug or feature ticket. Explores the app, reproduces bugs or validates features with temporary Playwright (Python) tests, promotes eligible tests into a regression suite, and writes a detailed report. Use when the user asks to test a ticket, reproduce a bug, verify a fix on staging, or validate a new feature.
---

# QA agent

The agent code lives in the folder named by the environment variable QA_AGENT_HOME (it contains main.py).
If QA_AGENT_HOME is not set, tell the user and stop.

## Inputs
Take them from the user's message after the skill name: ticket id, type (bug or feature), and server name(s) from
servers.yaml (for a bug: a reproduce server and a verify server; for a feature: one server). If something is missing,
ask ONE short question.

## Rules
- Never ask for or print passwords. Credentials come only from environment variables QA_USER1_NAME and
  QA_USER1_PASSWORD (and QA_USER2_* and so on). If they are missing, say which ones to set and stop.
- Browser is headless by default. Use headed only if the user asks (headed: true in qa.yaml).
- Live servers are read-only unless the user explicitly allows writes.

## Steps
1. Write qa.yaml in QA_AGENT_HOME from the inputs (no passwords inside, only *_env names).
2. In QA_AGENT_HOME run: python main.py --config qa.yaml --plan-only
3. Show the user a short summary of qa_runs/<run_id>/PLAN.md and the test case table (ID, title, category, priority).
   Ask for approval. The user may edit testcases.json first.
4. After approval run: python main.py --config qa.yaml --continue <run_id>
   This is long-running: run it in the background and check qa_runs/<run_id>/logs for progress.
5. When finished, read REPORT.md and tell the user: the verdict, bugs by severity, which tests were added to the
   regression suite, and what needs human design review.

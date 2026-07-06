# PawPal+ (Module 2 Project)

You are building **PawPal+**, a Streamlit app that helps a pet owner plan care tasks for their pet.

## Scenario

A busy pet owner needs help staying consistent with pet care. They want an assistant that can:

- Track pet care tasks (walks, feeding, meds, enrichment, grooming, etc.)
- Consider constraints (time available, priority, owner preferences)
- Produce a daily plan and explain why it chose that plan

Your job is to design the system first (UML), then implement the logic in Python, then connect it to the Streamlit UI.

## What you will build

Your final app should:

- Let a user enter basic owner + pet info
- Let a user add/edit tasks (duration + priority at minimum)
- Generate a daily schedule/plan based on constraints and priorities
- Display the plan clearly (and ideally explain the reasoning)
- Include tests for the most important scheduling behaviors

## Getting started

### Setup

```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```



### Suggested workflow

1. Read the scenario carefully and identify requirements and edge cases.
2. Draft a UML diagram (classes, attributes, methods, relationships).
3. Convert UML into Python class stubs (no logic yet).
4. Implement scheduling logic in small increments.
5. Add tests to verify key behaviors.
6. Connect your logic to the Streamlit UI in `app.py`.
7. Refine UML so it matches what you actually built.

## 🖥️ Sample Output

Paste a sample of your app's CLI or Streamlit output here so a reader can see what a generated plan looks like:

```
       PAWPAL+ — TODAY'S SCHEDULE
========================================
[○] 08:00  |  Biscuit     |  Morning walk around the block
[○] 12:00  |  Luna        |  Lunch feeding — no chicken
[○] 15:30  |  Luna        |  Afternoon walk at the park
[○] 17:00  |  Biscuit     |  Evening pickup from daycare
========================================
Total tasks: 4  |  Incomplete: 4
```

## 🧪 Testing PawPal+

```bash
# Run the full test suite:
py -m pytest .\tests_pawpal.py  
py -m pytest .\tests\test_pawpal.py
# Run with coverage:
pytest --cov
```

Sample test output:
plugins: anyio-4.13.0
collected 19 items                                                                                                                                                     

tests\test_pawpal.py ...................                                                                                                                         [100%]

========================================================================= 19 passed in 0.16s ==================
# Paste your pytest output here
```========================================================================= test session starts =========================================================================
platform win32 -- Python 3.12.6, pytest-9.1.0, pluggy-1.6.0
rootdir: C:\Users\Josh\Downloads\Codepath_Paw_Project\ai110-module2show-pawpal-starter
plugins: anyio-4.13.0
collected 28 items                                                                                                                                                     

tests_pawpal.py .........................gi

## 📐 Smarter Scheduling

> Fill in once you've implemented scheduling logic.

| Feature | Method(s) | Notes |
|---------|-----------|-------|
| Task sorting | | e.g., by priority, duration |
| Filtering | | e.g., skip tasks if time runs out |
| Conflict handling | | e.g., overlapping time slots |
| Recurring tasks | | e.g., daily vs. weekly |

## 📸 Demo Walkthrough

Describe your app in numbered steps so a reader can follow along without watching a video:

1. <!-- Describe this step -->
2. <!-- Describe this step -->
3. <!-- Describe this step -->
4. <!-- Describe this step -->
5. <!-- Add more steps as needed -->

**Screenshot or video** *(optional)*: <!-- Insert a screenshot or link to a demo video here -->

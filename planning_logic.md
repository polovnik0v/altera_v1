# Planning Logic

This document describes how the bot should create plans for day, week, month, and year. The main principle: a plan is not just a generated text. It is a hierarchy of goals, tasks, time windows, commitments, and execution feedback.

## Planning Levels

### Year

Purpose: define direction.

The year plan answers:
- what areas of life/work matter this year;
- which long-term goals are active;
- what success looks like;
- what should not be planned because it conflicts with capacity.

Inputs:
- `user_profiles`;
- active `goals` with `horizon in ('year', 'long_term')`;
- previous `goal_progress`;
- repeated failure patterns from `patterns`;
- major known constraints from `availability_windows`.

Output:
- 3-7 annual outcomes;
- rough quarters/months for each outcome;
- risk notes;
- focus rules, for example "no more than two major work goals per quarter".

Storage:
- annual goals live in `goals`;
- reasoning and generated yearly structure can be stored in `plans.plan_json` with `type='year'` later, or in a future `planning_cycles` table.

### Month

Purpose: turn direction into focus themes.

The month plan answers:
- which goals are active this month;
- which milestones should be reached;
- what must be deliberately postponed;
- what weekly cadence is realistic.

Inputs:
- annual/long-term `goals`;
- current active tasks;
- completion history from `events`;
- `goal_progress`;
- known availability and focus capacity.

Output:
- 1-3 main monthly focuses;
- milestones;
- task candidates;
- capacity budget, for example "40 focus hours/month";
- review checkpoints.

Storage:
- monthly goals use `goals.horizon='month'`;
- milestones can be represented as tasks linked to goals through `task_goals`;
- progress snapshots go to `goal_progress`.

### Week

Purpose: select a realistic commitment set.

The week plan answers:
- what is the minimum useful result for this week;
- which tasks are planned for which days;
- what should be done first if the week goes badly;
- what is explicitly not planned.

Inputs:
- active month/current goals;
- backlog tasks;
- scheduled tasks not completed;
- events from the last 7-21 days;
- patterns: skipped tasks, bad time estimates, energy issues;
- recurring windows from `availability_windows`.

Output:
- weekly objective;
- 3-10 selected tasks;
- day-level distribution;
- buffer blocks;
- adaptation rules.

Storage:
- selected tasks remain in `tasks`;
- links to goals in `task_goals`;
- generated weekly plan can be stored as `plans.plan_json` with a date equal to week start and `type='week'` once plan typing is added.

### Day

Purpose: produce executable time blocks.

The day plan answers:
- what exactly to do today;
- when to do it;
- what is optional;
- what to do if the day breaks.

Inputs:
- today's available/focus windows;
- week plan;
- backlog and scheduled tasks;
- deadlines;
- yesterday's events;
- recent patterns;
- user's focus capacity.

Output:
- time blocks;
- task ids inside blocks;
- rationale;
- assumptions;
- questions if data is missing;
- fallback/minimum plan.

Storage:
- day plan is saved to `plans`;
- task status moves from `backlog` to `scheduled`;
- actual execution is saved to `events`.

## Data Flow

1. Onboarding creates profile, goals, availability windows, and initial tasks.
2. User adds or updates tasks in natural language.
3. A task parser should classify each task and optionally link it to a goal.
4. Planner builds plans top-down:
   - year gives direction;
   - month gives focus;
   - week gives commitments;
   - day gives executable time blocks.
5. During execution, `/done`, `/skip`, notes, and postpones write `events`.
6. Retro reads `events` and updates:
   - task statuses;
   - goal progress;
   - patterns.
7. Next planning cycle uses the updated patterns and progress.

## Planning Algorithm

### 1. Load Context

For a given `tg_id`, backend loads:
- user;
- profile;
- availability windows;
- active goals;
- tasks;
- recent plans;
- recent events;
- patterns;
- goal progress.

### 2. Calculate Capacity

Capacity should be computed before calling LLM.

Examples:
- daily focus capacity = `user_profiles.focus_capacity_min` or derived from windows;
- weekly capacity = sum of focus/free windows minus safety buffer;
- monthly capacity = weekly capacity times available weeks;
- year capacity = not precise, only used for limiting number of goals.

Rules:
- reserve 20-30% buffer for day/week plans;
- do not schedule more estimated minutes than capacity;
- if estimates are missing, use defaults by category;
- downgrade plan confidence when too much data is missing.

### 3. Select Candidates

Candidate priority:
1. overdue or hard-deadline tasks;
2. tasks linked to active goals;
3. high-priority user tasks;
4. small unblockers;
5. health/recovery tasks if patterns show overload.

The planner should also keep a "not selected" list for transparency.

### 4. Ask LLM for Structured Plan

LLM should not decide from an unlimited context. Backend gives it a compact planning packet:

```json
{
  "period": "day|week|month|year",
  "date_range": {"start": "YYYY-MM-DD", "end": "YYYY-MM-DD"},
  "profile": {},
  "capacity": {},
  "availability": [],
  "goals": [],
  "candidate_tasks": [],
  "recent_events": [],
  "patterns": []
}
```

LLM returns strict JSON:

```json
{
  "period": "day",
  "blocks": [],
  "selected_task_ids": [],
  "not_selected_task_ids": [],
  "rationale": [],
  "risks": [],
  "fallback_plan": [],
  "questions": [],
  "confidence": 0.7
}
```

### 5. Validate Plan in Code

Backend must validate:
- selected task ids belong to user;
- total estimate does not exceed capacity;
- time blocks do not overlap;
- blocks fit availability windows where possible;
- required fields exist.

If validation fails:
- repair deterministically when simple;
- otherwise fallback to code-generated conservative plan.

### 6. Save Plan

For day:
- save full plan to `plans`;
- mark selected backlog tasks as `scheduled`.

For week/month/year:
- save plan snapshot;
- create or update goal/task records only after user confirmation.

### 7. Adapt During Execution

Events drive adaptation:
- `done` increases confidence in similar future blocks;
- `cancelled`/`skipped` creates failure evidence;
- repeated skip reason updates `patterns`;
- overrun or underrun adjusts future estimates;
- repeated "no energy" reduces capacity or moves hard tasks to better windows.

## Bot UX

### Commands

Recommended commands:
- `/plan_day` or `/plan` - plan tomorrow/today.
- `/plan_week` - weekly plan.
- `/plan_month` - monthly focus.
- `/plan_year` - annual direction.
- `/goals` - show active goals.
- `/progress` - show goal progress.
- `/done ID` - mark task done.
- `/skip ID reason` - mark task skipped/cancelled.
- `/retro` - analyze execution.

### Conversation Pattern

Day planning:
1. Bot shows selected tasks and time blocks.
2. Bot explains why these tasks were selected.
3. Bot asks only blocking questions.
4. User can accept, edit, or ask for a lighter plan.

Week/month/year planning:
1. Bot proposes a plan.
2. User confirms.
3. Backend creates/updates goals/tasks only after confirmation.

## MVP Scope

Implement first:
1. Day planning from current DB state.
2. Week planning as selected tasks grouped by day.
3. Retro updating `events` and `patterns`.
4. Goal list and task-goal linking.

Postpone:
- full calendar sync;
- complex recurring tasks;
- automatic yearly replanning;
- multi-user teams;
- health integrations.

## Required Schema Improvement

Current `plans` table has only `date`, `plan_json`, and `rationale`. For multi-period planning it should later get:

- `period`: `day|week|month|year`;
- `start_date`;
- `end_date`;
- `status`: `draft|active|completed|archived`;
- `created_by`: `agent|user`;
- `version`.

Until then, MVP can store period metadata inside `plan_json`.

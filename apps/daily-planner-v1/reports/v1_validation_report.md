# Daily Planner V1 Validation Report

## Command Results

### `npm test`

- Status: passed
- Summary: `5 test files, 14 tests passed`
- Note: Vitest prints a Vite CJS deprecation warning, but the run exits `0` and all tests pass.

### `npm run lint`

- Status: passed
- Summary: `eslint .` exited `0`

### `npm run typecheck`

- Status: passed
- Summary: `tsc --noEmit` exited `0`

## Manual Checklist

- [x] Natural language input works
  Evidence: `POST /api/day/create` with multiline input returned structured tasks and wrote `data/current_day.json`.
- [x] Next task mode works
  Evidence: app home loads current task card; covered by `tests/planner-shell.test.tsx`.
- [x] Global day mode works
  Evidence: mode toggle rendered full schedule; covered by `tests/planner-shell.test.tsx`.
- [x] Task detail opens
  Evidence: global day task click shows detail panel; covered by `tests/planner-shell.test.tsx`.
- [x] Feedback updates JSON
  Evidence: `POST /api/event` wrote feedback history and updated `data/current_day.json`.
- [x] Current task changes after feedback
  Evidence: after marking the first task `done`, `current_task_id` changed to `task_002_debug_event_route_90m`.
- [x] No invalid JSON written
  Evidence: storage layer validates before rename and `data/current_day.json` remained parseable after API writes.
- [x] No overlapping schedule blocks after feedback
  Evidence: `tests/scheduler.test.ts` plus live `current_day.json` shows completed task `09:00-10:00` and next pending task `15:00-16:30`.

## Live Validation Notes

- Dev server URL: `http://localhost:3000`
- Screenshot artifact: `reports/daily-planner-home.png`
- Sample state after live API validation: `data/current_day.json`
- Planner contract samples:
  - `reports/planner_input_sample.json`
  - `reports/planner_output_sample.json`

## Mock vs Real Runtime

- Real OpenAI-compatible call path exists in `src/lib/planner/openai.ts`.
- Default local validation used the mock fallback planner because no `OPENAI_API_KEY` was configured.
- When `OPENAI_API_KEY` is set, the app calls `${OPENAI_BASE_URL:-https://api.openai.com/v1}/chat/completions` with `OPENAI_MODEL` defaulting to `gpt-4.1-mini`.

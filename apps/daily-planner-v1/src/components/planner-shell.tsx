"use client";

import { startTransition, useEffect, useState } from "react";

import type { DayState, PlannerContractOutput, PlannerTask, TaskStatus } from "@/lib/schema";
import { sortByTime } from "@/lib/utils";

type Mode = "next" | "global";

async function parseJson(response: Response): Promise<DayState | PlannerContractOutput> {
  const payload = (await response.json()) as DayState | PlannerContractOutput;
  return payload;
}

async function requestDay(): Promise<DayState> {
  const response = await fetch("/api/day", { cache: "no-store" });
  if (!response.ok) {
    throw new Error("Failed to load planner day.");
  }
  return (await parseJson(response)) as DayState;
}

function normalizeResult(payload: DayState | PlannerContractOutput): DayState {
  return "updated_state" in payload ? payload.updated_state : payload;
}

function actionClasses(tone: "primary" | "muted" | "warning" | "danger"): string {
  const tones = {
    primary: "bg-ink text-white hover:bg-slate-800",
    muted: "bg-white text-ink hover:bg-slate-100",
    warning: "bg-amber-600 text-white hover:bg-amber-700",
    danger: "bg-rose-600 text-white hover:bg-rose-700",
  };
  return `rounded-full px-4 py-2 text-sm font-semibold transition ${tones[tone]}`;
}

function pillClasses(active: boolean): string {
  return active
    ? "rounded-full bg-ink px-4 py-2 text-sm font-semibold text-white"
    : "rounded-full bg-white/80 px-4 py-2 text-sm font-semibold text-ink";
}

export function PlannerShell(): React.ReactElement {
  const [day, setDay] = useState<DayState | null>(null);
  const [mode, setMode] = useState<Mode>("next");
  const [selectedTaskId, setSelectedTaskId] = useState<string | null>(null);
  const [rawInput, setRawInput] = useState("");
  const [actualMinutes, setActualMinutes] = useState("");
  const [energy, setEnergy] = useState("3");
  const [anxiety, setAnxiety] = useState("2");
  const [note, setNote] = useState("");
  const [statusMessage, setStatusMessage] = useState("Loading local planner state...");
  const [busyKey, setBusyKey] = useState<string | null>(null);

  useEffect(() => {
    void loadDay();
  }, []);

  async function loadDay(): Promise<void> {
    setBusyKey("load");
    try {
      const nextDay = await requestDay();
      setDay(nextDay);
      setSelectedTaskId((current) => current ?? nextDay.current_task_id ?? nextDay.tasks[0]?.id ?? null);
      setStatusMessage("Planner state loaded from local JSON.");
    } catch (error) {
      setStatusMessage(error instanceof Error ? error.message : "Failed to load local planner state.");
    } finally {
      setBusyKey(null);
    }
  }

  async function refreshFromResponse(response: Response, successMessage: string): Promise<void> {
    const payload = normalizeResult((await parseJson(response)) as DayState | PlannerContractOutput);
    startTransition(() => {
      setDay(payload);
      setSelectedTaskId(payload.current_task_id ?? payload.tasks[0]?.id ?? null);
      setStatusMessage(successMessage);
    });
  }

  async function createDay(): Promise<void> {
    if (!rawInput.trim()) {
      setStatusMessage("Add at least one task before creating the day.");
      return;
    }

    setBusyKey("create");
    try {
      const response = await fetch("/api/day/create", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({ raw_input: rawInput }),
      });
      if (!response.ok) {
        throw new Error("Failed to create planner day.");
      }
      await refreshFromResponse(response, "Created a fresh day from natural language input.");
      setMode("next");
      setRawInput("");
    } catch (error) {
      setStatusMessage(error instanceof Error ? error.message : "Failed to create planner day.");
    } finally {
      setBusyKey(null);
    }
  }

  async function regenerate(): Promise<void> {
    setBusyKey("regenerate");
    try {
      const response = await fetch("/api/regenerate", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({}),
      });
      if (!response.ok) {
        throw new Error("Failed to regenerate schedule.");
      }
      await refreshFromResponse(response, "Remaining tasks were rescheduled.");
    } catch (error) {
      setStatusMessage(error instanceof Error ? error.message : "Failed to regenerate schedule.");
    } finally {
      setBusyKey(null);
    }
  }

  async function startTask(taskId: string): Promise<void> {
    setBusyKey(`start:${taskId}`);
    try {
      const response = await fetch("/api/event", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          type: "start_task",
          task_id: taskId,
        }),
      });
      if (!response.ok) {
        throw new Error("Failed to start task.");
      }
      await refreshFromResponse(response, "Current task started.");
    } catch (error) {
      setStatusMessage(error instanceof Error ? error.message : "Failed to start task.");
    } finally {
      setBusyKey(null);
    }
  }

  async function submitFeedback(newStatus: TaskStatus): Promise<void> {
    if (!day?.current_task_id) {
      setStatusMessage("There is no current task to update.");
      return;
    }

    setBusyKey(`feedback:${newStatus}`);
    try {
      const response = await fetch("/api/event", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          type: "task_feedback",
          task_id: day.current_task_id,
          payload: {
            new_status: newStatus,
            actual_minutes: actualMinutes ? Number(actualMinutes) : null,
            energy: Number(energy),
            anxiety: Number(anxiety),
            note,
          },
        }),
      });
      if (!response.ok) {
        throw new Error("Failed to submit feedback.");
      }
      await refreshFromResponse(response, `Task marked as ${newStatus}.`);
      setActualMinutes("");
      setNote("");
    } catch (error) {
      setStatusMessage(error instanceof Error ? error.message : "Failed to submit feedback.");
    } finally {
      setBusyKey(null);
    }
  }

  const tasks = sortByTime(day?.tasks ?? []);
  const currentTask = tasks.find((task) => task.id === day?.current_task_id) ?? tasks[0] ?? null;
  const selectedTask = tasks.find((task) => task.id === selectedTaskId) ?? currentTask ?? null;

  return (
    <main className="mx-auto flex min-h-screen max-w-7xl flex-col gap-6 px-4 py-6 md:px-6 lg:px-8">
      <section className="rounded-[32px] border border-white/70 bg-white/80 p-6 shadow-card backdrop-blur">
        <div className="flex flex-col gap-6 lg:flex-row lg:items-start lg:justify-between">
          <div className="space-y-3">
            <p className="text-sm font-semibold uppercase tracking-[0.24em] text-teal-700">Local-First Daily Planner</p>
            <div className="space-y-2">
              <h1 className="font-display text-4xl text-ink md:text-5xl">What should I do next?</h1>
              <p className="max-w-2xl text-sm leading-6 text-slate-600">
                One loop only: natural language tasks in, structured day plan out, feedback back into local JSON.
                The planner uses a real OpenAI-compatible call only when <code>OPENAI_API_KEY</code> is present.
              </p>
            </div>
          </div>

          <div className="grid gap-3 rounded-[28px] bg-slate-950 px-5 py-4 text-white sm:grid-cols-3">
            <Metric label="Date" value={day?.date ?? "No day yet"} />
            <Metric label="Current Energy" value={String(day?.current_user_state.energy ?? 3)} />
            <Metric label="Open Tasks" value={String(tasks.filter((task) => task.status !== "done").length)} />
          </div>
        </div>
      </section>

      <section className="grid gap-6 lg:grid-cols-[1.3fr_0.9fr]">
        <div className="space-y-6">
          <div className="rounded-[28px] border border-slate-200 bg-white/90 p-5 shadow-card">
            <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
              <div className="flex flex-wrap gap-3">
                <button className={pillClasses(mode === "next")} onClick={() => setMode("next")} type="button">
                  Next Task Mode
                </button>
                <button className={pillClasses(mode === "global")} onClick={() => setMode("global")} type="button">
                  Global Day Mode
                </button>
              </div>

              <div className="flex flex-wrap gap-3">
                <button className={actionClasses("muted")} onClick={() => void loadDay()} type="button">
                  Reload JSON
                </button>
                <button className={actionClasses("primary")} onClick={() => void regenerate()} type="button">
                  Regenerate
                </button>
              </div>
            </div>

            <p className="mt-4 text-sm text-slate-600">{statusMessage}</p>
          </div>

          {mode === "next" ? (
            <NextTaskPanel
              busyKey={busyKey}
              currentTask={currentTask}
              actualMinutes={actualMinutes}
              anxiety={anxiety}
              energy={energy}
              note={note}
              onActualMinutesChange={setActualMinutes}
              onAnxietyChange={setAnxiety}
              onEnergyChange={setEnergy}
              onNoteChange={setNote}
              onSelectTask={setSelectedTaskId}
              onStartTask={startTask}
              onSubmitFeedback={submitFeedback}
            />
          ) : (
            <GlobalDayPanel
              tasks={tasks}
              selectedTaskId={selectedTaskId}
              onSelectTask={setSelectedTaskId}
            />
          )}
        </div>

        <div className="space-y-6">
          <CreateDayPanel
            busy={busyKey === "create"}
            rawInput={rawInput}
            onCreateDay={createDay}
            onRawInputChange={setRawInput}
          />
          <TaskDetailPanel task={selectedTask} />
        </div>
      </section>
    </main>
  );
}

function Metric({ label, value }: { label: string; value: string }): React.ReactElement {
  return (
    <div>
      <p className="text-xs uppercase tracking-[0.2em] text-slate-300">{label}</p>
      <p className="mt-2 text-lg font-semibold">{value}</p>
    </div>
  );
}

function CreateDayPanel({
  busy,
  rawInput,
  onCreateDay,
  onRawInputChange,
}: {
  busy: boolean;
  rawInput: string;
  onCreateDay: () => Promise<void>;
  onRawInputChange: (value: string) => void;
}): React.ReactElement {
  return (
    <section className="rounded-[28px] border border-slate-200 bg-white/90 p-5 shadow-card">
      <div className="space-y-2">
        <p className="text-xs font-semibold uppercase tracking-[0.2em] text-teal-700">Add Tasks</p>
        <h2 className="font-display text-3xl text-ink">Plan the day from natural language</h2>
        <p className="text-sm leading-6 text-slate-600">
          One task per line works best. Durations like <code>45m</code> or <code>2h</code> are parsed into estimates.
        </p>
      </div>

      <label className="mt-4 block text-sm font-medium text-slate-700" htmlFor="raw-input">
        Today&apos;s tasks
      </label>
      <textarea
        className="mt-2 min-h-52 w-full rounded-[24px] border border-slate-200 bg-slate-50 px-4 py-4 text-sm leading-6 outline-none transition focus:border-teal-500 focus:bg-white"
        id="raw-input"
        onChange={(event) => onRawInputChange(event.target.value)}
        placeholder={"Write planner schema 60m\nReply to investor emails 30m\nDebug event route 90m"}
        value={rawInput}
      />

      <button
        className={`${actionClasses("primary")} mt-4 w-full justify-center`}
        disabled={busy}
        onClick={() => void onCreateDay()}
        type="button"
      >
        {busy ? "Creating day..." : "Create Day"}
      </button>
    </section>
  );
}

function NextTaskPanel({
  busyKey,
  currentTask,
  actualMinutes,
  anxiety,
  energy,
  note,
  onActualMinutesChange,
  onAnxietyChange,
  onEnergyChange,
  onNoteChange,
  onSelectTask,
  onStartTask,
  onSubmitFeedback,
}: {
  busyKey: string | null;
  currentTask: PlannerTask | null;
  actualMinutes: string;
  anxiety: string;
  energy: string;
  note: string;
  onActualMinutesChange: (value: string) => void;
  onAnxietyChange: (value: string) => void;
  onEnergyChange: (value: string) => void;
  onNoteChange: (value: string) => void;
  onSelectTask: (taskId: string) => void;
  onStartTask: (taskId: string) => Promise<void>;
  onSubmitFeedback: (status: TaskStatus) => Promise<void>;
}): React.ReactElement {
  if (!currentTask) {
    return (
      <section className="rounded-[28px] border border-dashed border-slate-300 bg-white/80 p-6 text-slate-600 shadow-card">
        No scheduled task yet. Create a day from the panel on the right.
      </section>
    );
  }

  return (
    <section className="rounded-[28px] border border-slate-200 bg-white/90 p-6 shadow-card">
      <div className="flex flex-col gap-6 lg:flex-row lg:items-start lg:justify-between">
        <div className="space-y-4">
          <div className="space-y-2">
            <p className="text-xs font-semibold uppercase tracking-[0.2em] text-teal-700">Current Focus</p>
            <button className="text-left" onClick={() => onSelectTask(currentTask.id)} type="button">
              <h2 className="font-display text-3xl text-ink">{currentTask.title}</h2>
            </button>
            <p className="max-w-2xl text-sm leading-6 text-slate-600">{currentTask.description}</p>
          </div>

          <div className="flex flex-wrap gap-3 text-sm text-slate-600">
            <MetaChip label={`${currentTask.planned_start ?? "--:--"} - ${currentTask.planned_end ?? "--:--"}`} />
            <MetaChip label={`${currentTask.estimated_minutes} min estimate`} />
            <MetaChip label={`Energy: ${currentTask.energy_required}`} />
            <MetaChip label={`Status: ${currentTask.status}`} />
          </div>

          <div className="flex flex-wrap gap-2">
            {currentTask.tags.map((tag) => (
              <button
                className="rounded-full bg-mist px-3 py-1 text-xs font-semibold text-sky-900"
                key={tag}
                onClick={() => onSelectTask(currentTask.id)}
                type="button"
              >
                #{tag}
              </button>
            ))}
          </div>

          <details className="max-w-2xl rounded-[20px] bg-slate-50 px-4 py-3 text-sm text-slate-600">
            <summary className="cursor-pointer font-semibold text-slate-800">Why the planner chose this</summary>
            <p className="mt-3 leading-6">{currentTask.ai_reason_hidden}</p>
          </details>
        </div>

        <div className="rounded-[24px] bg-slate-950 p-5 text-white">
          <p className="text-sm text-slate-300">If you are starting fresh, switch the task into an active state first.</p>
          <button
            className="mt-4 w-full rounded-full bg-white px-4 py-2 text-sm font-semibold text-slate-950"
            disabled={busyKey === `start:${currentTask.id}`}
            onClick={() => void onStartTask(currentTask.id)}
            type="button"
          >
            {busyKey === `start:${currentTask.id}` ? "Starting..." : "Start Focus"}
          </button>
        </div>
      </div>

      <div className="mt-8 grid gap-4 md:grid-cols-3">
        <label className="text-sm font-medium text-slate-700">
          Actual minutes
          <input
            className="mt-2 w-full rounded-2xl border border-slate-200 bg-slate-50 px-3 py-2"
            onChange={(event) => onActualMinutesChange(event.target.value)}
            placeholder="45"
            type="number"
            value={actualMinutes}
          />
        </label>
        <label className="text-sm font-medium text-slate-700">
          Energy (1-5)
          <select
            className="mt-2 w-full rounded-2xl border border-slate-200 bg-slate-50 px-3 py-2"
            onChange={(event) => onEnergyChange(event.target.value)}
            value={energy}
          >
            {[1, 2, 3, 4, 5].map((value) => (
              <option key={value} value={value}>
                {value}
              </option>
            ))}
          </select>
        </label>
        <label className="text-sm font-medium text-slate-700">
          Anxiety (1-5)
          <select
            className="mt-2 w-full rounded-2xl border border-slate-200 bg-slate-50 px-3 py-2"
            onChange={(event) => onAnxietyChange(event.target.value)}
            value={anxiety}
          >
            {[1, 2, 3, 4, 5].map((value) => (
              <option key={value} value={value}>
                {value}
              </option>
            ))}
          </select>
        </label>
      </div>

      <label className="mt-4 block text-sm font-medium text-slate-700">
        Feedback note
        <textarea
          className="mt-2 min-h-28 w-full rounded-[20px] border border-slate-200 bg-slate-50 px-3 py-3"
          onChange={(event) => onNoteChange(event.target.value)}
          placeholder="What happened?"
          value={note}
        />
      </label>

      <div className="mt-5 flex flex-wrap gap-3">
        <button className={actionClasses("primary")} onClick={() => void onSubmitFeedback("done")} type="button">
          {busyKey === "feedback:done" ? "Saving..." : "Done"}
        </button>
        <button className={actionClasses("warning")} onClick={() => void onSubmitFeedback("blocked")} type="button">
          {busyKey === "feedback:blocked" ? "Saving..." : "Blocked"}
        </button>
        <button className={actionClasses("danger")} onClick={() => void onSubmitFeedback("not_done")} type="button">
          {busyKey === "feedback:not_done" ? "Saving..." : "Not Done"}
        </button>
        <button className={actionClasses("muted")} onClick={() => void onSubmitFeedback("skipped")} type="button">
          {busyKey === "feedback:skipped" ? "Saving..." : "Skipped"}
        </button>
      </div>
    </section>
  );
}

function MetaChip({ label }: { label: string }): React.ReactElement {
  return <span className="rounded-full bg-slate-100 px-3 py-1">{label}</span>;
}

function GlobalDayPanel({
  tasks,
  selectedTaskId,
  onSelectTask,
}: {
  tasks: PlannerTask[];
  selectedTaskId: string | null;
  onSelectTask: (taskId: string) => void;
}): React.ReactElement {
  return (
    <section className="rounded-[28px] border border-slate-200 bg-white/90 p-6 shadow-card">
      <div className="space-y-2">
        <p className="text-xs font-semibold uppercase tracking-[0.2em] text-teal-700">Global Day</p>
        <h2 className="font-display text-3xl text-ink">Full planned schedule</h2>
      </div>

      <div className="mt-5 space-y-4">
        {tasks.map((task) => (
          <button
            className={`w-full rounded-[24px] border p-4 text-left transition ${
              selectedTaskId === task.id
                ? "border-teal-500 bg-teal-50"
                : "border-slate-200 bg-slate-50 hover:border-slate-300 hover:bg-white"
            }`}
            key={task.id}
            onClick={() => onSelectTask(task.id)}
            type="button"
          >
            <div className="flex flex-col gap-3 md:flex-row md:items-start md:justify-between">
              <div className="space-y-2">
                <p className="text-xs uppercase tracking-[0.16em] text-slate-500">
                  {task.planned_start ?? "--:--"} - {task.planned_end ?? "--:--"}
                </p>
                <h3 className="text-lg font-semibold text-ink">{task.title}</h3>
                <div className="flex flex-wrap gap-2">
                  {task.tags.map((tag) => (
                    <span className="rounded-full bg-white px-3 py-1 text-xs font-semibold text-slate-700" key={tag}>
                      #{tag}
                    </span>
                  ))}
                </div>
              </div>

              <div className="flex flex-wrap gap-2 text-sm text-slate-600">
                <MetaChip label={task.status} />
                <MetaChip label={task.energy_required} />
              </div>
            </div>
          </button>
        ))}
      </div>
    </section>
  );
}

function TaskDetailPanel({ task }: { task: PlannerTask | null }): React.ReactElement {
  if (!task) {
    return (
      <section className="rounded-[28px] border border-dashed border-slate-300 bg-white/80 p-5 text-slate-600 shadow-card">
        Select a task to inspect its detail view.
      </section>
    );
  }

  return (
    <section className="rounded-[28px] border border-slate-200 bg-white/90 p-5 shadow-card">
      <div className="space-y-2">
        <p className="text-xs font-semibold uppercase tracking-[0.2em] text-teal-700">Task Detail</p>
        <h2 className="font-display text-3xl text-ink">{task.title}</h2>
        <p className="text-sm leading-6 text-slate-600">{task.description}</p>
      </div>

      <dl className="mt-5 grid gap-4 sm:grid-cols-2">
        <DetailRow label="Status" value={task.status} />
        <DetailRow label="Energy Required" value={task.energy_required} />
        <DetailRow label="Planned Start" value={task.planned_start ?? "--:--"} />
        <DetailRow label="Planned End" value={task.planned_end ?? "--:--"} />
        <DetailRow label="Estimated Minutes" value={String(task.estimated_minutes)} />
        <DetailRow label="Actual Minutes" value={task.actual_minutes ? String(task.actual_minutes) : "None yet"} />
      </dl>

      <div className="mt-5 flex flex-wrap gap-2">
        {task.tags.map((tag) => (
          <span className="rounded-full bg-mist px-3 py-1 text-xs font-semibold text-sky-900" key={tag}>
            #{tag}
          </span>
        ))}
      </div>

      <details className="mt-5 rounded-[20px] bg-slate-50 px-4 py-3 text-sm text-slate-600">
        <summary className="cursor-pointer font-semibold text-slate-800">Hidden AI reason</summary>
        <p className="mt-3 leading-6">{task.ai_reason_hidden}</p>
      </details>

      <div className="mt-5">
        <p className="text-sm font-semibold text-slate-800">Feedback history</p>
        {task.feedback_history.length === 0 ? (
          <p className="mt-2 text-sm text-slate-600">No feedback submitted yet.</p>
        ) : (
          <div className="mt-3 space-y-3">
            {task.feedback_history.map((entry) => (
              <div className="rounded-[20px] bg-slate-50 px-4 py-3" key={`${entry.created_at}-${entry.new_status}`}>
                <p className="text-sm font-semibold text-slate-800">
                  {entry.new_status} at {entry.created_at}
                </p>
                <p className="mt-1 text-sm text-slate-600">
                  actual={entry.actual_minutes ?? "-"}m, energy={entry.energy ?? "-"}, anxiety={entry.anxiety ?? "-"}
                </p>
                {entry.note ? <p className="mt-2 text-sm text-slate-600">{entry.note}</p> : null}
              </div>
            ))}
          </div>
        )}
      </div>
    </section>
  );
}

function DetailRow({ label, value }: { label: string; value: string }): React.ReactElement {
  return (
    <div className="rounded-[20px] bg-slate-50 px-4 py-3">
      <dt className="text-xs uppercase tracking-[0.16em] text-slate-500">{label}</dt>
      <dd className="mt-2 text-sm font-semibold text-slate-900">{value}</dd>
    </div>
  );
}

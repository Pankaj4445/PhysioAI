import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api, json, queries } from "../api/client";
import {
  Card,
  Feedback,
  Field,
  form,
  PageTitle,
  State,
  text,
  today,
  useAction,
} from "../components/ui";
import type { Plan, Progress, ProgressEntry } from "../types";

export function useProgress(id: string) {
  return useQuery({
    queryKey: ["progress", id],
    queryFn: () => api<Progress>(`/patients/${id}/progress`),
  });
}

export function ProgressView({
  patientId,
  canLog = false,
}: {
  patientId: string;
  canLog?: boolean;
}) {
  const progress = useProgress(patientId);
  const plans = useQuery({
    queryKey: ["plans", patientId],
    queryFn: () => api<Plan[]>(`/patients/${patientId}/treatments`),
    enabled: canLog,
  });
  const [day, setDay] = useState(today);
  const entry = progress.data?.entries.find((item) => item.day === day);
  return (
    <>
      {canLog && (
        <PageTitle
          title="Progress tracker"
          detail="Keep a record of how you feel and what you complete."
        />
      )}
      <State loading={progress.isPending} error={progress.error} />
      {canLog && (
        <Card title="Log a session">
          <Field label="Session date (UTC)">
            <input
              type="date"
              value={day}
              max={today()}
              onChange={(event) => setDay(event.target.value)}
            />
          </Field>
          {progress.data && day && (
            <Log
              key={day}
              day={day}
              patientId={patientId}
              plans={plans.data ?? []}
              latest={entry}
              scheduled={
                day === today() ? progress.data.scheduled_exercises : []
              }
              savingBlocked={plans.isPending || plans.isError}
            />
          )}
          <State error={plans.error} />
        </Card>
      )}
      {progress.data && <Charts data={progress.data} />}
    </>
  );
}

function Log({
  patientId,
  plans,
  latest,
  day,
  scheduled,
  savingBlocked,
}: {
  patientId: string;
  plans: Plan[];
  latest?: ProgressEntry;
  day: string;
  scheduled: string[];
  savingBlocked: boolean;
}) {
  const action = useAction<ProgressEntry>();
  const exercises = [
    ...new Map(
      plans
        .flatMap((plan) =>
          plan.exercises.filter(
            (exercise) =>
              plan.active ||
              latest?.completed_exercises.includes(exercise.exercise_id),
          ),
        )
        .map((item) => [item.exercise_id, item]),
    ).values(),
  ];
  return (
    <>
      <form
        className="stack spaced"
        onSubmit={(event) => {
          const data = form(event);
          void action.run(async () => {
            const entry = await api<ProgressEntry>(
              "/progress",
              json("PUT", {
                day,
                pain: Number(text(data, "pain")),
                rom: latest?.rom ?? null,
                mobility: text(data, "mobility")
                  ? Number(text(data, "mobility"))
                  : null,
                fatigue: Number(text(data, "fatigue")),
                stiffness: Number(text(data, "stiffness")),
                notes: text(data, "notes"),
                completed_exercises: data.getAll("exercises"),
              }),
            );
            await queries.invalidateQueries({
              queryKey: ["progress", patientId],
            });
            return entry;
          }, "Progress logged.");
        }}
      >
        <div className="form-grid">
          <Feeling
            name="pain"
            label="How much pain do you feel?"
            prior={latest?.pain}
          />
          <Feeling
            name="mobility"
            label="How easily can you move?"
            prior={latest?.mobility}
            mobility
          />
          <Feeling
            name="fatigue"
            label="How tired do you feel?"
            prior={latest?.fatigue}
          />
          <Feeling
            name="stiffness"
            label="How stiff do you feel?"
            prior={latest?.stiffness}
          />
        </div>
        {exercises.length > 0 && (
          <fieldset>
            <legend>Completed exercises</legend>
            {exercises.map((item) => (
              <label className="check" key={item.exercise_id}>
                <input
                  type="checkbox"
                  name="exercises"
                  value={item.exercise_id}
                  defaultChecked={latest?.completed_exercises.includes(
                    item.exercise_id,
                  )}
                />
                <span>
                  {item.name}
                  {scheduled.includes(item.exercise_id) && (
                    <small className="scheduled-label">Scheduled today</small>
                  )}
                </span>
              </label>
            ))}
          </fieldset>
        )}
        <Field label="Notes">
          <textarea
            name="notes"
            maxLength={4000}
            defaultValue={latest?.notes}
          />
        </Field>
        <Feedback error={action.error} success={action.success} />
        <button
          className="button primary fit"
          disabled={action.busy || savingBlocked}
        >
          Save session
        </button>
      </form>
    </>
  );
}

const symptomLevels = [
  [0, "None"],
  [2, "Very low"],
  [4, "Low"],
  [6, "Moderate"],
  [8, "High"],
  [10, "Very high"],
] as const;
const mobilityLevels = [
  [0, "Very limited"],
  [2, "Limited"],
  [5, "Somewhat limited"],
  [8, "Mostly easy"],
  [10, "Easy"],
] as const;

function Feeling({
  name,
  label,
  prior,
  mobility = false,
}: {
  name: string;
  label: string;
  prior?: number | null;
  mobility?: boolean;
}) {
  const levels = mobility ? mobilityLevels : symptomLevels;
  return (
    <Field label={label}>
      <select
        name={name}
        defaultValue={prior ?? ""}
        required={!mobility}
        className="feeling-select"
      >
        <option value="" disabled={!mobility}>
          {mobility ? "Skip this question" : "Choose an answer"}
        </option>
        {prior != null && !levels.some(([value]) => value === prior) && (
          <option value={prior}>Keep previous rating</option>
        )}
        {levels.map(([value, description]) => (
          <option key={value} value={value}>
            {description}
          </option>
        ))}
      </select>
    </Field>
  );
}

export function Charts({ data }: { data: Progress }) {
  const axes = { stroke: "#536862", fontSize: 12 };
  const date = (value: string) => value.slice(5);
  if (!data.entries.length)
    return (
      <Card title="Recovery trends">
        <State empty="Log a session to see progress charts." />
      </Card>
    );
  return (
    <div className="chart-grid">
      <Card title="Pain trend">
        <div className="chart" aria-label="Pain scores over time">
          <ResponsiveContainer>
            <LineChart data={data.entries}>
              <CartesianGrid strokeDasharray="3 3" vertical={false} />
              <XAxis dataKey="day" tickFormatter={date} tick={axes} />
              <YAxis domain={[0, 10]} tick={axes} width={34} />
              <Tooltip />
              <Line
                name="Pain score"
                type="monotone"
                dataKey="pain"
                stroke="#127360"
                strokeWidth={2}
              />
            </LineChart>
          </ResponsiveContainer>
        </div>
        <p>
          {data.pain_delta === null
            ? "Log more sessions to see change."
            : `Change across recorded sessions: ${data.pain_delta > 0 ? "+" : ""}${data.pain_delta} points`}
        </p>
      </Card>
      <Card title="Exercise adherence">
        <div className="chart" aria-label="Weekly completed exercise sessions">
          <ResponsiveContainer>
            <BarChart data={data.weekly}>
              <CartesianGrid strokeDasharray="3 3" vertical={false} />
              <XAxis dataKey="week" tickFormatter={date} tick={axes} />
              <YAxis allowDecimals={false} tick={axes} width={34} />
              <Tooltip />
              <Bar
                name="Sessions completed"
                dataKey="sessions"
                fill="#258775"
                radius={[5, 5, 0, 0]}
              />
            </BarChart>
          </ResponsiveContainer>
        </div>
        <p>
          {data.streak} day exercise streak
          {data.weekly.at(-1)?.completion_rate != null
            ? ` · ${data.weekly.at(-1)?.completion_rate}% of this week’s target`
            : ""}
        </p>
      </Card>
      {data.entries.some((entry) => entry.mobility != null) && (
        <Card title="Ease of movement">
          <div
            className="chart"
            aria-label="Self-reported ease of movement over time"
          >
            <ResponsiveContainer>
              <LineChart data={data.entries}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} />
                <XAxis dataKey="day" tickFormatter={date} tick={axes} />
                <YAxis hide domain={[0, 10]} />
                <Tooltip
                  formatter={(value) =>
                    mobilityLevels.find(
                      ([level]) => level === Number(value),
                    )?.[1] ?? String(value)
                  }
                />
                <Line
                  name="Ease of movement"
                  dataKey="mobility"
                  stroke="#276598"
                  strokeWidth={2}
                  connectNulls
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </Card>
      )}
      {data.entries.some((entry) => entry.rom != null) && (
        <Card title="Range of motion">
          <div
            className="chart"
            aria-label="Measured range of motion over time"
          >
            <ResponsiveContainer>
              <LineChart data={data.entries}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} />
                <XAxis dataKey="day" tickFormatter={date} tick={axes} />
                <YAxis tick={axes} width={34} />
                <Tooltip />
                <Line
                  name="ROM (degrees)"
                  type="monotone"
                  dataKey="rom"
                  stroke="#276598"
                  strokeWidth={2}
                  connectNulls
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </Card>
      )}
      <Card title="Recent sessions">
        <ul className="rows">
          {[...data.entries]
            .reverse()
            .slice(0, 10)
            .map((entry) => (
              <li key={entry.day}>
                <strong>{entry.day}</strong>
                <p>
                  Pain:{" "}
                  {symptomLevels.find(([level]) => level === entry.pain)?.[1] ??
                    `${entry.pain}/10`}{" "}
                  · {entry.completed_exercises.length} completed
                  {entry.rom !== null ? ` · ROM ${entry.rom}°` : ""}
                </p>
                {entry.notes && <p>{entry.notes}</p>}
              </li>
            ))}
        </ul>
      </Card>
    </div>
  );
}

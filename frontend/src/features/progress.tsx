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
  const latest = progress.data?.entries.find((item) => item.day === today());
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
        <Log
          key={latest ? JSON.stringify(latest) : "new"}
          patientId={patientId}
          plans={plans.data ?? []}
          latest={latest}
        />
      )}
      {progress.data && <Charts data={progress.data} />}
    </>
  );
}

function Log({
  patientId,
  plans,
  latest,
}: {
  patientId: string;
  plans: Plan[];
  latest?: ProgressEntry;
}) {
  const action = useAction<ProgressEntry>();
  const exercises = [
    ...new Map(
      plans
        .filter((plan) => plan.active)
        .flatMap((plan) => plan.exercises)
        .map((item) => [item.exercise_id, item]),
    ).values(),
  ];
  return (
    <Card title="Log a session">
      <form
        className="stack"
        onSubmit={(event) => {
          const data = form(event);
          void action.run(async () => {
            const entry = await api<ProgressEntry>(
              "/progress",
              json("PUT", {
                day: text(data, "day"),
                pain: Number(text(data, "pain")),
                rom: text(data, "rom") ? Number(text(data, "rom")) : null,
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
          <Field label="Session date">
            <input
              type="date"
              name="day"
              defaultValue={today()}
              max={today()}
              required
            />
          </Field>
          <Field label="Pain score (0–10)">
            <input
              type="number"
              min={0}
              max={10}
              name="pain"
              defaultValue={latest?.pain ?? 0}
              required
            />
          </Field>
          <Field label="Range of motion (degrees)">
            <input
              type="number"
              min={0}
              max={360}
              step="0.1"
              name="rom"
              defaultValue={latest?.rom ?? ""}
            />
          </Field>
          <Field label="Fatigue (0–10)">
            <input
              type="number"
              min={0}
              max={10}
              name="fatigue"
              defaultValue={latest?.fatigue ?? 0}
              required
            />
          </Field>
          <Field label="Stiffness (0–10)">
            <input
              type="number"
              min={0}
              max={10}
              name="stiffness"
              defaultValue={latest?.stiffness ?? 0}
              required
            />
          </Field>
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
                {item.name}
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
        <button className="button primary fit" disabled={action.busy}>
          Save session
        </button>
      </form>
    </Card>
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
      <Card title="Range of motion">
        <div className="chart" aria-label="Measured range of motion over time">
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
      <Card title="Recent sessions">
        <ul className="rows">
          {[...data.entries]
            .reverse()
            .slice(0, 10)
            .map((entry) => (
              <li key={entry.day}>
                <strong>{entry.day}</strong>
                <p>
                  Pain {entry.pain}/10 · {entry.completed_exercises.length}{" "}
                  completed{entry.rom !== null ? ` · ROM ${entry.rom}°` : ""}
                </p>
                {entry.notes && <p>{entry.notes}</p>}
              </li>
            ))}
        </ul>
      </Card>
    </div>
  );
}

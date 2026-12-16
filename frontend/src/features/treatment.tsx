import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { PlayCircle, Plus, Sparkles, X } from "lucide-react";
import * as Dialog from "@radix-ui/react-dialog";
import { api, apiResponse, json, queries } from "../api/client";
import {
  Card,
  Feedback,
  Field,
  form,
  PageTitle,
  Sources,
  State,
  Status,
  text,
  useAction,
} from "../components/ui";
import type { Citation, Exercise, Plan, Prescription, Video } from "../types";

export function usePlans(patientId: string) {
  return useQuery({
    queryKey: ["plans", patientId],
    queryFn: () => api<Plan[]>(`/patients/${patientId}/treatments`),
    refetchInterval: (query) =>
      query.state.data?.some((plan) =>
        plan.exercises.some(
          (item) =>
            item.video?.status === "QUEUED" ||
            item.video?.status === "PROCESSING",
        ),
      )
        ? 2500
        : false,
  });
}

export function Treatment({
  patientId,
  doctor = false,
}: {
  patientId: string;
  doctor?: boolean;
}) {
  const plans = usePlans(patientId);
  const [revision, setRevision] = useState<Plan>();
  return (
    <>
      {!doctor && (
        <PageTitle
          title="My treatment plan"
          detail="Exercises and guidance prescribed by your physiotherapist."
        />
      )}
      {doctor && (
        <div id="plan-builder" className="stack">
          <PlanBuilder
            key={revision?.id ?? "new"}
            patientId={patientId}
            revision={revision}
          />
          {revision && (
            <button
              className="button outline fit"
              onClick={() => setRevision(undefined)}
            >
              Start a new plan
            </button>
          )}
        </div>
      )}
      <State
        loading={plans.isPending}
        error={plans.error}
        empty={
          plans.data?.length === 0
            ? "No treatment plans have been assigned."
            : undefined
        }
      />
      {plans.data?.map((plan) => (
        <Card
          key={plan.id}
          className={plan.active ? "treatment-active" : "treatment-completed"}
          title={plan.diagnosis || "Treatment plan"}
        >
          <div className="stack">
            <div className="actions">
              <Status value={plan.active ? "ACTIVE" : "COMPLETED"} />
              <span>{plan.weeks} weeks</span>
              {doctor && plan.active && (
                <button
                  className="button outline"
                  onClick={() => {
                    setRevision(plan);
                    document.getElementById("plan-builder")?.scrollIntoView();
                  }}
                >
                  Revise plan
                </button>
              )}
            </div>
            <div>
              <h3>Clinical goals</h3>
              <p className="preserve">{plan.goals}</p>
            </div>
            {plan.precautions && (
              <div className="notice">
                <strong>Precautions</strong>
                <p className="preserve">{plan.precautions}</p>
              </div>
            )}
            <ul className="rows">
              {plan.exercises.map((item) => (
                <li key={item.exercise_id}>
                  <strong>{item.name}</strong>
                  <p>
                    {item.sets} sets × {item.reps} reps
                    {item.hold_seconds > 0 &&
                      ` · Hold ${item.hold_seconds}s`} · {item.frequency} ·{" "}
                    {item.difficulty.toLowerCase()}
                  </p>
                  <p className="preserve">{item.instructions}</p>
                  {item.video?.status === "COMPLETED" && (
                    <VideoPlayer video={item.video} />
                  )}
                  {doctor && (
                    <ExerciseUpload
                      exercise={{
                        id: item.exercise_id,
                        name: item.name,
                        instructions: item.instructions,
                        has_video: Boolean(item.video?.media_path),
                      }}
                    />
                  )}
                </li>
              ))}
            </ul>
          </div>
        </Card>
      ))}
    </>
  );
}

function VideoPlayer({ video }: { video: Video }) {
  const [open, setOpen] = useState(false);
  return (
    <Dialog.Root open={open} onOpenChange={setOpen}>
      <Dialog.Trigger asChild>
        <button type="button" className="button outline">
          <PlayCircle size={17} /> Play exercise video
        </button>
      </Dialog.Trigger>
      <Dialog.Portal>
        <Dialog.Overlay className="dialog-overlay" />
        <Dialog.Content className="dialog">
          <Dialog.Title>Exercise video</Dialog.Title>
          <Dialog.Description>
            {video.metadata?.description ??
              "Follow your physiotherapist’s written instructions."}
          </Dialog.Description>
          {open && (
            <Media path={video.media_path ?? `/videos/${video.id}/media`} />
          )}
          <Dialog.Close asChild>
            <button className="button outline">Close</button>
          </Dialog.Close>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

function Media({ path }: { path: string }) {
  const [url, setUrl] = useState("");
  const [error, setError] = useState<unknown>();
  useEffect(() => {
    const controller = new AbortController();
    let objectUrl = "";
    void apiResponse(path, { signal: controller.signal })
      .then((response) => response.blob())
      .then((blob) => {
        if (!controller.signal.aborted) {
          objectUrl = URL.createObjectURL(blob);
          setUrl(objectUrl);
        }
      })
      .catch((problem: unknown) => {
        if (!controller.signal.aborted) setError(problem);
      });
    return () => {
      controller.abort();
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [path]);
  return url ? (
    <video controls playsInline src={url} aria-label="Exercise video" />
  ) : (
    <State loading={!error} error={error} />
  );
}

function ExerciseUpload({
  exercise,
  preview = false,
}: {
  exercise: Exercise;
  preview?: boolean;
}) {
  const action = useAction<Exercise>();
  const [file, setFile] = useState<File>();
  return (
    <div className="stack">
      <Field
        label={
          exercise.has_video
            ? `Replace video for ${exercise.name}`
            : `MP4 video for ${exercise.name}`
        }
      >
        <input
          name="video"
          type="file"
          accept="video/mp4,.mp4"
          onChange={(event) => setFile(event.target.files?.[0])}
        />
      </Field>
      <Feedback error={action.error} success={action.success} />
      {preview && exercise.has_video && (
        <VideoPlayer
          video={{
            id: exercise.id,
            status: "COMPLETED",
            metadata: null,
            media_path: `/exercises/${exercise.id}/video`,
          }}
        />
      )}
      <button
        type="button"
        className="button outline fit"
        disabled={action.busy || !file}
        onClick={() => {
          if (!file) return;
          void action.run(async () => {
            if (file.size > 80 * 1024 * 1024)
              throw new Error("Video exceeds 80 MB");
            const saved = await api<Exercise>(
              `/exercises/${exercise.id}/video`,
              {
                method: "PUT",
                body: file,
                headers: { "Content-Type": "video/mp4" },
              },
            );
            setFile(undefined);
            await Promise.all([
              queries.invalidateQueries({ queryKey: ["exercises"] }),
              queries.invalidateQueries({ queryKey: ["plans"] }),
            ]);
            return saved;
          }, "Exercise video saved.");
        }}
      >
        {action.busy
          ? "Uploading…"
          : exercise.has_video
            ? "Replace video"
            : "Upload video"}
      </button>
    </div>
  );
}

const newPrescription = (): Prescription => ({
  exercise_id: "",
  sets: 2,
  reps: 10,
  hold_seconds: 0,
  frequency: "Three times per week",
  sessions_per_week: 3,
  difficulty: "GENTLE",
});
type Suggestion = {
  draft: string;
  citations: Citation[];
  disclaimer: string;
  urgent: boolean;
};

function PlanBuilder({
  patientId,
  revision,
}: {
  patientId: string;
  revision?: Plan;
}) {
  const library = useQuery({
    queryKey: ["exercises"],
    queryFn: () => api<Exercise[]>("/exercises"),
  });
  const [exercises, setExercises] = useState<Prescription[]>(
    revision?.exercises.map(
      ({
        exercise_id,
        sets,
        reps,
        hold_seconds,
        frequency,
        difficulty,
        sessions_per_week,
      }) => ({
        exercise_id,
        sets,
        reps,
        hold_seconds,
        frequency,
        difficulty,
        sessions_per_week,
      }),
    ) ?? [newPrescription()],
  );
  const [suggestion, setSuggestion] = useState<Suggestion>();
  const [goals, setGoals] = useState(revision?.goals ?? "");
  const save = useAction<Plan>();
  const createExercise = useAction<Exercise>();
  const suggest = useAction<Suggestion>();
  const patch = (index: number, value: Partial<Prescription>) =>
    setExercises((previous) =>
      previous.map((row, i) => (i === index ? { ...row, ...value } : row)),
    );
  return (
    <>
      <Card title="AI Suggest Plan">
        <form
          className="stack"
          onSubmit={(event) => {
            const data = form(event);
            void suggest.run(async () => {
              const result = await api<Suggestion>(
                `/patients/${patientId}/suggest-plan`,
                json("POST", {
                  symptoms: text(data, "symptoms"),
                  region: text(data, "region") || null,
                  severity: text(data, "severity") || null,
                }),
              );
              setSuggestion(result);
              return result;
            });
          }}
        >
          <Field label="Symptoms and clinical question">
            <textarea name="symptoms" required maxLength={3000} />
          </Field>
          <div className="form-grid">
            <Field label="Body region">
              <input name="region" maxLength={120} />
            </Field>
            <Field label="Severity">
              <select name="severity">
                <option value="">Any</option>
                <option value="LOW">Low</option>
                <option value="MODERATE">Moderate</option>
                <option value="HIGH">High</option>
              </select>
            </Field>
          </div>
          <Feedback error={suggest.error} />
          <button className="button outline fit" disabled={suggest.busy}>
            <Sparkles size={16} />{" "}
            {suggest.busy ? "Drafting…" : "AI Suggest Plan"}
          </button>
        </form>
        {suggestion && (
          <div className={`notice spaced ${suggestion.urgent ? "error" : ""}`}>
            <strong>
              {suggestion.urgent
                ? "Urgent symptom warning"
                : "Draft for clinician review"}
            </strong>
            <p className="preserve">{suggestion.draft}</p>
            <Sources citations={suggestion.citations} />
            <p>{suggestion.disclaimer}</p>
            {!suggestion.urgent && (
              <button
                className="button outline"
                onClick={() => setGoals(suggestion.draft.slice(0, 4000))}
              >
                Copy draft into goals
              </button>
            )}
          </div>
        )}
      </Card>
      <Card
        title={revision ? "Revise treatment plan" : "Assign a treatment plan"}
      >
        <details>
          <summary>Add an exercise to your library</summary>
          <form
            className="stack spaced"
            onSubmit={(event) => {
              const target = event.currentTarget;
              const data = form(event);
              void createExercise.run(async () => {
                const item = await api<Exercise>(
                  "/exercises",
                  json("POST", {
                    name: text(data, "name"),
                    instructions: text(data, "instructions"),
                  }),
                );
                target.reset();
                await queries.invalidateQueries({ queryKey: ["exercises"] });
                return item;
              }, "Exercise added to the library.");
            }}
          >
            <Field label="Exercise name">
              <input name="name" maxLength={120} required />
            </Field>
            <Field label="Instructions">
              <textarea name="instructions" required maxLength={4000} />
            </Field>
            <Feedback
              error={createExercise.error}
              success={createExercise.success}
            />
            <button
              className="button outline fit"
              disabled={createExercise.busy}
            >
              Add exercise
            </button>
          </form>
        </details>
        <form
          className="stack spaced"
          onSubmit={(event) => {
            const target = event.currentTarget;
            const data = form(event);
            void save.run(async () => {
              const plan = await api<Plan>(
                `/patients/${patientId}/treatments`,
                json("POST", {
                  diagnosis: text(data, "diagnosis"),
                  goals,
                  weeks: Number(text(data, "weeks")),
                  precautions: text(data, "precautions"),
                  exercises,
                }),
              );
              target.reset();
              setGoals("");
              setExercises([newPrescription()]);
              await queries.invalidateQueries({
                queryKey: ["plans", patientId],
              });
              return plan;
            }, "Treatment plan assigned.");
          }}
        >
          <div className="form-grid">
            <Field label="Diagnosis summary">
              <input
                name="diagnosis"
                required
                maxLength={4000}
                defaultValue={revision?.diagnosis}
              />
            </Field>
            <Field label="Duration (weeks)">
              <input
                name="weeks"
                type="number"
                min={1}
                max={104}
                defaultValue={revision?.weeks ?? 4}
                required
              />
            </Field>
          </div>
          <Field label="Clinical goals">
            <textarea
              value={goals}
              onChange={(event) => setGoals(event.target.value)}
              required
              maxLength={4000}
            />
          </Field>
          <Field label="Precautions / contraindications">
            <textarea
              name="precautions"
              maxLength={4000}
              defaultValue={revision?.precautions}
            />
          </Field>
          <State
            loading={library.isPending}
            error={library.error}
            empty={
              library.data?.length === 0
                ? "Add an exercise to start a prescription."
                : undefined
            }
          />
          {exercises.map((item, index) => (
            <fieldset className="form-grid" key={index}>
              <legend>Exercise {index + 1}</legend>
              <Field label="Exercise">
                <select
                  required
                  value={item.exercise_id}
                  onChange={(event) =>
                    patch(index, { exercise_id: event.target.value })
                  }
                >
                  <option value="">Choose an exercise</option>
                  {library.data?.map((row) => (
                    <option key={row.id} value={row.id}>
                      {row.name}
                      {!row.has_video && " · video required"}
                    </option>
                  ))}
                </select>
              </Field>
              {library.data?.find((row) => row.id === item.exercise_id) && (
                <div className="exercise-video-field">
                  <ExerciseUpload
                    key={item.exercise_id}
                    preview
                    exercise={library.data.find(
                      (row) => row.id === item.exercise_id,
                    )!}
                  />
                </div>
              )}
              {(
                [
                  ["sets", "Sets", 1, 20],
                  ["reps", "Repetitions", 1, 100],
                  ["hold_seconds", "Hold (seconds)", 0, 600],
                  ["sessions_per_week", "Sessions per week", 1, 7],
                ] as const
              ).map(([key, label, min, max]) => (
                <Field key={key} label={label}>
                  <input
                    type="number"
                    min={min}
                    max={max}
                    value={item[key]}
                    required
                    onChange={(event) =>
                      patch(index, { [key]: Number(event.target.value) })
                    }
                  />
                </Field>
              ))}
              <Field label="Frequency instructions">
                <input
                  required
                  value={item.frequency}
                  maxLength={120}
                  onChange={(event) =>
                    patch(index, { frequency: event.target.value })
                  }
                />
              </Field>
              <Field label="Difficulty">
                <select
                  value={item.difficulty}
                  onChange={(event) =>
                    patch(index, {
                      difficulty: event.target
                        .value as Prescription["difficulty"],
                    })
                  }
                >
                  <option value="GENTLE">Gentle</option>
                  <option value="MODERATE">Moderate</option>
                  <option value="CHALLENGING">Challenging</option>
                </select>
              </Field>
              {exercises.length > 1 && (
                <button
                  type="button"
                  className="button outline fit"
                  onClick={() =>
                    setExercises(exercises.filter((_, i) => i !== index))
                  }
                >
                  <X size={16} /> Remove exercise
                </button>
              )}
            </fieldset>
          ))}
          <Feedback error={save.error} success={save.success} />
          <div className="actions">
            <button
              className="button outline"
              type="button"
              disabled={exercises.length >= 40}
              onClick={() => setExercises([...exercises, newPrescription()])}
            >
              <Plus size={16} /> Add prescription
            </button>
            <button
              className="button primary"
              disabled={
                save.busy ||
                exercises.some(
                  (item) =>
                    !library.data?.find((row) => row.id === item.exercise_id)
                      ?.has_video,
                )
              }
            >
              Approve & assign plan
            </button>
          </div>
        </form>
      </Card>
    </>
  );
}

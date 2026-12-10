import { Photo } from "./contacts";
import { useQuery } from "@tanstack/react-query";
import {
  Activity,
  ArrowRight,
  CalendarDays,
  ClipboardList,
  UsersRound,
} from "lucide-react";
import { Link, useParams } from "react-router-dom";
import { api } from "../api/client";
import {
  Card,
  dateLabel,
  PageTitle,
  State,
  Status,
  today,
} from "../components/ui";
import type { User } from "../types";
import { useAppointments } from "./appointments";
import { Charts, ProgressView, useProgress } from "./progress";
import { Treatment, usePlans } from "./treatment";

export function PatientDashboard({ user }: { user: User }) {
  const appointments = useAppointments();
  const plans = usePlans(user.id);
  const progress = useProgress(user.id);
  const next = appointments.data
    ?.filter(
      (item) =>
        ["PENDING", "CONFIRMED"].includes(item.status) &&
        Date.parse(item.starts_at) > Date.now(),
    )
    .at(-1);
  const exercises =
    plans.data
      ?.filter((item) => item.active)
      .flatMap((item) => item.exercises) ?? [];
  const completed =
    progress.data?.entries.find((entry) => entry.day === today())
      ?.completed_exercises ?? [];
  return (
    <>
      <PageTitle
        title={`Welcome, ${user.name.split(" ")[0]}`}
        detail="Your recovery at a glance."
      />
      <div className="three-grid metrics">
        <Card>
          <span className="feature-icon">
            <ClipboardList />
          </span>
          <h2>Exercises logged today</h2>
          <strong>{progress.isPending ? "…" : completed.length}</strong>
          <Link to="/patient/progress">
            Log a session <ArrowRight size={15} />
          </Link>
        </Card>
        <Card>
          <span className="feature-icon">
            <CalendarDays />
          </span>
          <h2>Next appointment</h2>
          <strong className="metric-text">
            {next ? `${dateLabel(next.starts_at)} UTC` : "No upcoming visit"}
          </strong>
          <Link to="/patient/appointments">
            Appointments <ArrowRight size={15} />
          </Link>
        </Card>
        <Card>
          <span className="feature-icon">
            <Activity />
          </span>
          <h2>Exercise streak</h2>
          <strong>
            {progress.isPending ? "…" : `${progress.data?.streak ?? 0} days`}
          </strong>
          <Link to="/patient/progress">
            View progress <ArrowRight size={15} />
          </Link>
        </Card>
      </div>
      <Card title="Assigned exercises">
        <State
          loading={plans.isPending}
          error={plans.error}
          empty={
            plans.data && !exercises.length
              ? "Your prescribed exercises will appear here."
              : undefined
          }
        />
        <ul className="rows">
          {exercises.map((item, index) => (
            <li className="row-main" key={`${item.exercise_id}-${index}`}>
              <div>
                <strong>{item.name}</strong>
                <p>
                  {item.sets} sets × {item.reps} reps · {item.frequency}
                </p>
              </div>
              {completed.includes(item.exercise_id) && (
                <Status value="COMPLETED" />
              )}
            </li>
          ))}
        </ul>
        {!!exercises.length && (
          <Link className="button outline fit" to="/patient/treatment">
            View treatment plan
          </Link>
        )}
      </Card>
      <State error={appointments.error || progress.error} />
      {progress.data && <Charts data={progress.data} />}
    </>
  );
}

export function DoctorDashboard({ user }: { user: User }) {
  const appointments = useAppointments();
  const patients = useQuery({
    queryKey: ["patients"],
    queryFn: () => api<User[]>("/patients"),
  });
  const alerts = useQuery({
    queryKey: ["patient-alerts"],
    queryFn: () =>
      api<{ patient_id: string; name: string; day: string; pain: number }[]>(
        "/patients/alerts",
      ),
  });
  const schedule =
    appointments.data?.filter(
      (item) =>
        item.starts_at.startsWith(today()) &&
        ["PENDING", "CONFIRMED"].includes(item.status),
    ) ?? [];
  return (
    <>
      <PageTitle
        title={`Welcome, ${user.name.split(" ")[0]}`}
        detail="Your clinical workspace at a glance."
      />
      <div className="three-grid metrics">
        <Card>
          <span className="feature-icon">
            <CalendarDays />
          </span>
          <h2>Today’s appointments (UTC)</h2>
          <strong>{appointments.isPending ? "…" : schedule.length}</strong>
          <Link to="/doctor/appointments">
            View schedule <ArrowRight size={15} />
          </Link>
        </Card>
        <Card>
          <span className="feature-icon">
            <UsersRound />
          </span>
          <h2>Patients in your directory</h2>
          <strong>
            {patients.isPending ? "…" : (patients.data?.length ?? 0)}
            {patients.data?.length === 50 && "+"}
          </strong>
          <Link to="/doctor/patients">
            View patients <ArrowRight size={15} />
          </Link>
        </Card>
        <Card>
          <span className="feature-icon">
            <Activity />
          </span>
          <h2>Recent high pain reports</h2>
          <strong>{alerts.isPending ? "…" : (alerts.data?.length ?? 0)}</strong>
          <a href="#pain-alerts">
            Review reports <ArrowRight size={15} />
          </a>
        </Card>
      </div>
      <Card title="Today’s schedule">
        <State
          loading={appointments.isPending}
          error={appointments.error}
          empty={
            appointments.data && !schedule.length
              ? "No appointments today."
              : undefined
          }
        />
        <ul className="rows">
          {[...schedule].reverse().map((item) => (
            <li className="row-main" key={item.id}>
              <div>
                <strong>{item.participant}</strong>
                <p>{dateLabel(item.starts_at)} UTC</p>
              </div>
              <Status value={item.status} />
            </li>
          ))}
        </ul>
      </Card>
      <div id="pain-alerts">
        <Card title="Pain reports of 8/10 or higher">
          <State
            loading={alerts.isPending}
            error={alerts.error}
            empty={
              alerts.data?.length === 0
                ? "No high pain reports in the last seven days."
                : undefined
            }
          />
          <ul className="rows">
            {alerts.data?.map((item) => (
              <li className="row-main" key={item.patient_id}>
                <div>
                  <Link to={`/doctor/patients/${item.patient_id}`}>
                    <strong>{item.name}</strong>
                  </Link>
                  <p>{item.day}</p>
                </div>
                <Status value={`PAIN ${item.pain}/10`} />
              </li>
            ))}
          </ul>
        </Card>
      </div>
    </>
  );
}

export function PatientDirectory() {
  const patients = useQuery({
    queryKey: ["patients"],
    queryFn: () => api<User[]>("/patients"),
  });
  return (
    <>
      <PageTitle
        title="Patient directory"
        detail="Patients appear here after you confirm their first appointment."
      />
      <Card>
        <State
          loading={patients.isPending}
          error={patients.error}
          empty={
            patients.data?.length === 0 ? "No assigned patients." : undefined
          }
        />
        <ul className="rows">
          {patients.data?.map((item) => (
            <li key={item.id} className="row-main">
              <span className="feature-icon">
                <UsersRound size={20} />
              </span>
              <div>
                <strong>{item.name}</strong>
                <p>{String(item.profile.primary_complaint || item.email)}</p>
              </div>
              <Link
                className="button outline"
                to={`/doctor/patients/${item.id}`}
              >
                View patient <ArrowRight size={15} />
              </Link>
            </li>
          ))}
        </ul>
      </Card>
    </>
  );
}

export function PatientDetail() {
  const { id = "" } = useParams();
  const patient = useQuery({
    queryKey: ["patient", id],
    queryFn: () => api<User>(`/patients/${id}`),
  });
  if (!patient.data)
    return <State loading={patient.isPending} error={patient.error} />;
  const profile = patient.data.profile;
  return (
    <>
      <PageTitle
        title={patient.data.name}
        detail={patient.data.email}
        action={
          <Link className="button outline" to="/doctor/patients">
            All patients
          </Link>
        }
      />
      <Card title="Health profile">
        <Photo id={patient.data.id} name={patient.data.name} />
        <dl className="form-grid">
          {(
            [
              ["Primary complaint", "primary_complaint"],
              ["Medical history", "medical_history"],
              ["Contact number", "phone"],
              ["Demographics", "demographics"],
              ["Mobility baseline", "mobility_baseline"],
              ["Date of birth", "date_of_birth"],
            ] as const
          ).map(([label, key]) => (
            <div key={key}>
              <dt>{label}</dt>
              <dd className="preserve">{String(profile[key] || "—")}</dd>
            </div>
          ))}
        </dl>
      </Card>
      <ProgressView patientId={id} />
      <Treatment key={id} patientId={id} doctor />
    </>
  );
}

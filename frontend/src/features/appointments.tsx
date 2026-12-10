import { useAuth } from "../store/auth";
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { CalendarDays } from "lucide-react";
import { api, json, queries } from "../api/client";
import {
  Card,
  dateLabel,
  Feedback,
  Field,
  form,
  PageTitle,
  State,
  Status,
  text,
  today,
  useAction,
} from "../components/ui";
import type { Appointment, Doctor, User } from "../types";

export function useAppointments() {
  return useQuery({
    queryKey: ["appointments"],
    queryFn: () => api<Appointment[]>("/appointments"),
  });
}

export function Appointments({ doctor }: { doctor: boolean }) {
  const list = useAppointments();
  return (
    <>
      <PageTitle
        title={doctor ? "Appointments" : "Book an appointment"}
        detail="All appointment times are shown in UTC."
      />
      {!doctor && <Booking />}
      {doctor && <Booking asDoctor />}
      <Card title={doctor ? "Appointment schedule" : "Your appointments"}>
        <State
          loading={list.isPending}
          error={list.error}
          empty={list.data?.length === 0 ? "No appointments yet." : undefined}
        />
        <ul className="rows">
          {list.data?.map((item) => (
            <AppointmentRow key={item.id} item={item} doctor={doctor} />
          ))}
        </ul>
      </Card>
    </>
  );
}

function Booking({ asDoctor = false }: { asDoctor?: boolean }) {
  const [filter, setFilter] = useState("");
  const [doctor, setDoctor] = useState("");
  const [day, setDay] = useState(today);
  const actor = useQuery({
    queryKey: ["booking-profile"],
    queryFn: () => api<User>("/auth/me"),
    enabled: asDoctor,
  });
  const patients = useQuery({
    queryKey: ["patients"],
    queryFn: () => api<User[]>("/patients"),
    enabled: asDoctor,
  });
  const doctors = useQuery({
    queryKey: ["doctors", filter],
    queryFn: () =>
      api<Doctor[]>(`/doctors?specialization=${encodeURIComponent(filter)}`),
    enabled: !asDoctor,
  });
  const doctorId = asDoctor ? actor.data?.id : doctor;
  const slots = useQuery({
    queryKey: ["slots", doctorId, day],
    queryFn: () => api<string[]>(`/doctors/${doctorId}/slots?day=${day}`),
    enabled: Boolean(doctorId && day),
  });
  const action = useAction<Appointment>();
  return (
    <Card
      title={
        asDoctor ? "Book for an assigned patient" : "Find an available time"
      }
    >
      <form
        className="stack"
        onSubmit={(event) => {
          const data = form(event);
          if (!doctorId) return;
          void action.run(async () => {
            const result = await api<Appointment>(
              "/appointments",
              json("POST", {
                doctor_id: doctorId,
                patient_id: text(data, "patient") || null,
                starts_at: text(data, "slot"),
                mode: text(data, "mode"),
              }),
            );
            await Promise.all([
              queries.invalidateQueries({ queryKey: ["appointments"] }),
              queries.invalidateQueries({ queryKey: ["slots"] }),
            ]);
            return result;
          }, "Appointment requested.");
        }}
      >
        <div className="form-grid">
          {!asDoctor ? (
            <>
              <Field label="Specialization">
                <input
                  value={filter}
                  onChange={(event) => setFilter(event.target.value)}
                  placeholder="Search by specialization"
                />
              </Field>
              <Field label="Physiotherapist">
                <select
                  required
                  value={doctor}
                  onChange={(event) => setDoctor(event.target.value)}
                >
                  <option value="">Choose a physiotherapist</option>
                  {doctors.data?.map((item) => (
                    <option key={item.id} value={item.id}>
                      {item.name} · {item.profile.specialization} ·{" "}
                      {item.profile.clinic}
                    </option>
                  ))}
                </select>
              </Field>
            </>
          ) : (
            <Field label="Patient">
              <select name="patient" required>
                <option value="">Choose a patient</option>
                {patients.data?.map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.name}
                  </option>
                ))}
              </select>
            </Field>
          )}
          <Field label="Date (UTC)">
            <input
              type="date"
              required
              min={today()}
              value={day}
              onChange={(event) => setDay(event.target.value)}
            />
          </Field>
          <Field label="Available time">
            <select
              name="slot"
              key={`${doctorId}-${day}`}
              required
              disabled={!slots.data?.length}
            >
              <option value="">
                {slots.isFetching
                  ? "Finding available times…"
                  : "Choose a time"}
              </option>
              {slots.data?.map((slot) => (
                <option value={slot} key={slot}>
                  {dateLabel(slot)}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Visit type">
            <select name="mode">
              <option value="IN_PERSON">In person</option>
              <option value="TELE_REHAB">Tele-rehab</option>
            </select>
          </Field>
        </div>
        <State
          error={slots.error || doctors.error || patients.error}
          empty={
            slots.data?.length === 0
              ? "No slots on this date. Choose another day."
              : undefined
          }
        />
        <Feedback error={action.error} success={action.success} />
        <button
          className="button primary fit"
          disabled={action.busy || !slots.data?.length}
        >
          Request appointment
        </button>
      </form>
    </Card>
  );
}

function AppointmentRow({
  item,
  doctor,
}: {
  item: Appointment;
  doctor: boolean;
}) {
  const action = useAction<Appointment>();
  const [reschedule, setReschedule] = useState(false);
  const [day, setDay] = useState(today);
  const slots = useQuery({
    queryKey: ["slots", item.doctor_id, day],
    queryFn: () => api<string[]>(`/doctors/${item.doctor_id}/slots?day=${day}`),
    enabled: reschedule && Boolean(day),
  });
  const userId = useAuth((state) => state.user?.id);
  const active = item.status === "PENDING" || item.status === "CONFIRMED";
  const update = (status: Appointment["status"], starts_at?: string) =>
    action.run(async () => {
      const result = await api<Appointment>(
        `/appointments/${item.id}`,
        json("PATCH", { status, starts_at }),
      );
      setReschedule(false);
      await Promise.all([
        queries.invalidateQueries({ queryKey: ["appointments"] }),
        queries.invalidateQueries({ queryKey: ["slots"] }),
        queries.invalidateQueries({ queryKey: ["patients"] }),
      ]);
      return result;
    });
  const decide = (accept: boolean) =>
    action.run(async () => {
      const result = await api<Appointment>(
        `/appointments/${item.id}/reschedule-decision`,
        json("POST", { accept }),
      );
      await Promise.all(
        [
          ["appointments"],
          ["slots"],
          ["patients"],
          ["notifications"],
          ["care-team"],
        ].map((queryKey) => queries.invalidateQueries({ queryKey })),
      );
      return result;
    });
  return (
    <li>
      <div className="row-main">
        <span className="feature-icon">
          <CalendarDays size={19} />
        </span>
        <div>
          <strong>{item.participant ?? "Appointment"}</strong>
          <p>
            {dateLabel(item.starts_at)} UTC ·{" "}
            {item.mode === "IN_PERSON" ? "In person" : "Tele-rehab"}
          </p>
          <p>Applied {dateLabel(item.created_at)} UTC</p>
        </div>
        <Status value={item.status} />
      </div>
      {item.proposed_start && (
        <div className="notice">
          <p>Proposed time: {dateLabel(item.proposed_start)} UTC</p>
          {item.proposal_by === userId ? (
            <p>Waiting for the other participant to respond.</p>
          ) : (
            <div className="actions">
              <button
                className="button primary"
                disabled={action.busy}
                onClick={() => void decide(true)}
              >
                Accept new time
              </button>
              <button
                className="button outline"
                disabled={action.busy}
                onClick={() => void decide(false)}
              >
                Decline
              </button>
            </div>
          )}
        </div>
      )}
      {active && (
        <div className="actions">
          {doctor && item.status === "PENDING" && !item.proposed_start && (
            <button
              className="button primary"
              disabled={action.busy}
              onClick={() => void update("CONFIRMED")}
            >
              Confirm
            </button>
          )}
          {doctor && item.status === "CONFIRMED" && (
            <button
              className="button outline"
              disabled={action.busy}
              onClick={() => void update("COMPLETED")}
            >
              Complete
            </button>
          )}
          <button
            className="button outline"
            disabled={action.busy || Boolean(item.proposed_start)}
            onClick={() => setReschedule(!reschedule)}
          >
            {reschedule ? "Close" : "Reschedule"}
          </button>
          <button
            className="button subtle"
            disabled={action.busy}
            onClick={() => void update("CANCELLED")}
          >
            Cancel
          </button>
        </div>
      )}
      {reschedule && (
        <form
          className="form-grid"
          onSubmit={(event) =>
            void update("RESCHEDULED", text(form(event), "replacement"))
          }
        >
          <Field label="New date">
            <input
              type="date"
              value={day}
              min={today()}
              onChange={(event) => setDay(event.target.value)}
              required
            />
          </Field>
          <Field label="New time (UTC)">
            <select name="replacement" required key={day}>
              <option value="">Select a time</option>
              {slots.data?.map((slot) => (
                <option value={slot} key={slot}>
                  {dateLabel(slot)}
                </option>
              ))}
            </select>
          </Field>
          <State
            loading={slots.isFetching}
            error={slots.error}
            empty={slots.data?.length === 0 ? "No slots available." : undefined}
          />
          <button
            className="button primary fit"
            disabled={action.busy || !slots.data?.length}
          >
            Request new time
          </button>
        </form>
      )}
      <Feedback error={action.error} />
    </li>
  );
}

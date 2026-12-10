import { PhotoUpload } from "./contacts";
import { useState } from "react";
import { Plus, X } from "lucide-react";
import { api, json, queries } from "../api/client";
import {
  Card,
  Feedback,
  Field,
  form,
  PageTitle,
  text,
  useAction,
} from "../components/ui";
import { useAuth } from "../store/auth";
import type { User } from "../types";

type Window = { weekday: number; start_minute: number; end_minute: number };
const days = [
  "Monday",
  "Tuesday",
  "Wednesday",
  "Thursday",
  "Friday",
  "Saturday",
  "Sunday",
];
function clock(minutes: number) {
  return `${String(Math.floor(minutes / 60)).padStart(2, "0")}:${String(minutes % 60).padStart(2, "0")}`;
}
function minutes(value: string) {
  const [hour, minute] = value.split(":").map(Number);
  return hour * 60 + minute;
}

export function Profile({ user }: { user: User }) {
  const doctor = user.role === "DOCTOR";
  const value = (key: string) => String(user.profile[key] ?? "");
  const [windows, setWindows] = useState<Window[]>(
    (user.profile.availability as Window[] | undefined) ?? [],
  );
  const action = useAction<User>();
  const password = useAction<{ access_token: string }>();
  function updateWindow(index: number, patch: Partial<Window>) {
    setWindows((previous) =>
      previous.map((window, row) =>
        row === index ? { ...window, ...patch } : window,
      ),
    );
  }
  return (
    <>
      <PageTitle title="Profile" detail={user.email} />
      <PhotoUpload user={user} />
      <Card
        title={doctor ? "Practice profile & availability" : "Health profile"}
      >
        <form
          className="stack"
          onSubmit={(event) => {
            const data = form(event);
            const body = doctor
              ? {
                  specialization: text(data, "specialization"),
                  license_number: text(data, "license_number"),
                  clinic: text(data, "clinic"),
                  phone: text(data, "phone"),
                  address: text(data, "address"),
                  bio: text(data, "bio"),
                  duration: Number(text(data, "duration")),
                  availability: windows,
                  blocked_dates: text(data, "blocked_dates")
                    .split(/[\s,]+/)
                    .filter(Boolean),
                }
              : {
                  phone: text(data, "phone"),
                  date_of_birth: text(data, "date_of_birth") || null,
                  demographics: text(data, "demographics"),
                  primary_complaint: text(data, "primary_complaint"),
                  medical_history: text(data, "medical_history"),
                  mobility_baseline: text(data, "mobility_baseline"),
                };
            void action.run(async () => {
              const result = await api<User>(
                doctor ? "/doctors/profile" : "/patients/profile",
                json("PUT", body),
              );
              useAuth.getState().setUser(result);
              await queries.invalidateQueries({ queryKey: ["slots"] });
              return result;
            }, "Profile saved.");
          }}
        >
          <div className="form-grid">
            <Field label="Contact number">
              <input
                name="phone"
                type="tel"
                autoComplete="tel"
                defaultValue={value("phone")}
                maxLength={40}
              />
            </Field>
            {doctor && (
              <Field label="Clinic address">
                <textarea
                  name="address"
                  autoComplete="street-address"
                  defaultValue={value("address")}
                  maxLength={500}
                />
              </Field>
            )}
            {doctor ? (
              <>
                <Field label="Specialization">
                  <input
                    name="specialization"
                    defaultValue={value("specialization")}
                    required
                  />
                </Field>
                <Field label="License or registration number">
                  <input
                    name="license_number"
                    defaultValue={value("license_number")}
                    required
                  />
                </Field>
                <Field label="Clinic name">
                  <input
                    name="clinic"
                    defaultValue={value("clinic")}
                    required
                  />
                </Field>
                <Field label="Consultation duration (minutes)">
                  <input
                    name="duration"
                    type="number"
                    min={10}
                    max={180}
                    defaultValue={value("duration") || 30}
                    required
                  />
                </Field>
              </>
            ) : (
              <>
                <Field label="Date of birth">
                  <input
                    name="date_of_birth"
                    type="date"
                    defaultValue={value("date_of_birth")}
                  />
                </Field>
                <Field label="Demographics">
                  <input
                    name="demographics"
                    defaultValue={value("demographics")}
                  />
                </Field>
                <Field label="Primary complaint">
                  <textarea
                    name="primary_complaint"
                    defaultValue={value("primary_complaint")}
                  />
                </Field>
                <Field label="Mobility baseline">
                  <textarea
                    name="mobility_baseline"
                    defaultValue={value("mobility_baseline")}
                  />
                </Field>
              </>
            )}
          </div>
          {doctor ? (
            <>
              <Field label="Bio">
                <textarea name="bio" defaultValue={value("bio")} />
              </Field>
              <h3>Weekly availability (UTC)</h3>
              {windows.map((window, index) => (
                <div className="form-grid window" key={index}>
                  <Field label="Day">
                    <select
                      value={window.weekday}
                      onChange={(event) =>
                        updateWindow(index, {
                          weekday: Number(event.target.value),
                        })
                      }
                    >
                      {days.map((day, i) => (
                        <option key={day} value={i}>
                          {day}
                        </option>
                      ))}
                    </select>
                  </Field>
                  <Field label="From">
                    <input
                      type="time"
                      required
                      value={clock(window.start_minute)}
                      onChange={(event) =>
                        updateWindow(index, {
                          start_minute: minutes(event.target.value),
                        })
                      }
                    />
                  </Field>
                  <Field label="To">
                    <input
                      type="time"
                      required
                      value={clock(window.end_minute)}
                      onChange={(event) =>
                        updateWindow(index, {
                          end_minute: minutes(event.target.value),
                        })
                      }
                    />
                  </Field>
                  <button
                    type="button"
                    className="button outline"
                    aria-label="Remove window"
                    onClick={() =>
                      setWindows((previous) =>
                        previous.filter((_, row) => row !== index),
                      )
                    }
                  >
                    <X size={16} />
                  </button>
                </div>
              ))}
              <button
                type="button"
                className="button outline fit"
                onClick={() =>
                  setWindows([
                    ...windows,
                    { weekday: 0, start_minute: 540, end_minute: 1020 },
                  ])
                }
              >
                <Plus size={16} /> Add availability
              </button>
              <Field label="Blocked dates (YYYY-MM-DD, separated by commas)">
                <input
                  name="blocked_dates"
                  defaultValue={value("blocked_dates")}
                />
              </Field>
            </>
          ) : (
            <Field label="Medical history">
              <textarea
                name="medical_history"
                defaultValue={value("medical_history")}
              />
            </Field>
          )}
          <Feedback error={action.error} success={action.success} />
          <button className="button primary fit" disabled={action.busy}>
            Save profile
          </button>
        </form>
      </Card>
      <Card title="Change password">
        <form
          className="stack"
          onSubmit={(event) => {
            const target = event.currentTarget;
            const data = form(event);
            void password.run(async () => {
              const response = await api<{ access_token: string }>(
                "/auth/password",
                json("POST", {
                  current_password: text(data, "current"),
                  new_password: text(data, "replacement"),
                }),
              );
              useAuth.getState().setToken(response.access_token);
              target.reset();
              return response;
            }, "Password updated.");
          }}
        >
          <div className="form-grid">
            <Field label="Current password">
              <input
                name="current"
                type="password"
                autoComplete="current-password"
                required
                minLength={12}
              />
            </Field>
            <Field label="New password">
              <input
                name="replacement"
                type="password"
                autoComplete="new-password"
                required
                minLength={12}
                maxLength={128}
              />
            </Field>
          </div>
          <Feedback error={password.error} success={password.success} />
          <button className="button outline fit" disabled={password.busy}>
            Change password
          </button>
        </form>
      </Card>
    </>
  );
}

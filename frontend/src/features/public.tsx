import { useState } from "react";
import {
  ArrowRight,
  CalendarDays,
  ChartNoAxesCombined,
  ClipboardList,
  HeartPulse,
  ShieldCheck,
} from "lucide-react";
import { Link, Navigate } from "react-router-dom";
import { signIn } from "../api/client";
import {
  Brand,
  Feedback,
  Field,
  form,
  text,
  useAction,
} from "../components/ui";
import { useAuth } from "../store/auth";

export function Landing() {
  const user = useAuth((state) => state.user);
  return (
    <div className="public">
      <header className="public-nav wrap">
        <Brand />
        <nav aria-label="Main navigation">
          <a className="nav-text" href="#how-it-works">
            How it works
          </a>
          <Link className="button subtle" to={user ? "/portal" : "/login"}>
            {user ? "My workspace" : "Sign in"}
          </Link>
          <Link className="button primary" to={user ? "/portal" : "/register"}>
            Get started <ArrowRight size={16} />
          </Link>
        </nav>
      </header>
      <main>
        <section className="hero wrap">
          <div className="hero-copy">
            <p className="hero-label">
              <HeartPulse size={16} /> Physiotherapy & rehabilitation
            </p>
            <h1>
              Better care.
              <br />
              <em>Better movement.</em>
            </h1>
            <p>
              Book time with a physiotherapist, follow your personal exercise
              plan, and track your recovery between appointments.
            </p>
            <div className="hero-actions">
              <Link className="button primary" to="/register">
                Get started <ArrowRight size={18} />
              </Link>
              <a className="button outline" href="#how-it-works">
                How it works
              </a>
            </div>
          </div>
          <div className="hero-visual">
            <img
              src="/rehab.webp"
              alt="A physiotherapist guiding a patient through a mobility exercise"
              width="1100"
              height="733"
            />
            <div className="hero-caption">
              <ShieldCheck size={22} />
              <span>
                <strong>Clinician-led care</strong>
                <small>Your physiotherapist guides your plan</small>
              </span>
            </div>
          </div>
        </section>
        <section id="how-it-works" className="workflow">
          <div className="wrap">
            <h2>Care that continues between visits</h2>
            <div className="three-grid">
              <article>
                <span className="feature-icon">
                  <CalendarDays />
                </span>
                <h3>Book an appointment</h3>
                <p>
                  Find a physiotherapist and choose an available time for clinic
                  or remote care.
                </p>
              </article>
              <article>
                <span className="feature-icon">
                  <ClipboardList />
                </span>
                <h3>Follow your treatment plan</h3>
                <p>
                  See your prescribed exercises, weekly targets, and advice from
                  your physiotherapist.
                </p>
              </article>
              <article>
                <span className="feature-icon">
                  <ChartNoAxesCombined />
                </span>
                <h3>Track your recovery</h3>
                <p>
                  Record exercise sessions, pain, and mobility so you can review
                  your progress together.
                </p>
              </article>
            </div>
          </div>
        </section>
      </main>
      <footer className="wrap footer">
        <Brand />
        <span>Physiotherapy & recovery</span>
      </footer>
    </div>
  );
}

export function AuthPage({ register = false }: { register?: boolean }) {
  const [role, setRole] = useState("PATIENT");
  const user = useAuth((state) => state.user);
  const action = useAction<void>();
  if (user) return <Navigate replace to="/portal" />;
  return (
    <div className="auth-page">
      <div className="wrap auth-nav">
        <Brand />
        <Link to={register ? "/login" : "/register"} className="button outline">
          {register ? "Sign in" : "Create account"}
        </Link>
      </div>
      <main className="auth-card">
        <h1>{register ? "Create your account" : "Welcome back"}</h1>
        <p>
          {register
            ? "Choose how you’ll use PhysioAI."
            : "Sign in to your PhysioAI workspace."}
        </p>
        <form
          className="stack"
          onSubmit={(event) => {
            const data = form(event);
            const credentials = {
              email: text(data, "email"),
              password: text(data, "password"),
            };
            void action.run(() =>
              signIn(
                register ? "/auth/register" : "/auth/login",
                register
                  ? {
                      ...credentials,
                      name: text(data, "name"),
                      role,
                      registration_code: text(data, "code"),
                    }
                  : credentials,
              ),
            );
          }}
        >
          {register && (
            <>
              <Field label="Account type">
                <select
                  value={role}
                  onChange={(event) => setRole(event.target.value)}
                >
                  <option value="PATIENT">Patient</option>
                  <option value="DOCTOR">Physiotherapist</option>
                </select>
              </Field>
              <Field label="Full name">
                <input
                  name="name"
                  autoComplete="name"
                  maxLength={120}
                  required
                />
              </Field>
              {role === "DOCTOR" && (
                <Field label="Invitation code">
                  <input name="code" autoComplete="off" />
                </Field>
              )}
            </>
          )}
          <Field label="Email address">
            <input name="email" type="email" autoComplete="email" required />
          </Field>
          <Field label="Password">
            <input
              name="password"
              type="password"
              autoComplete={register ? "new-password" : "current-password"}
              minLength={12}
              maxLength={128}
              required
            />
          </Field>
          <Feedback error={action.error} />
          <button className="button primary" disabled={action.busy}>
            {action.busy
              ? "Please wait…"
              : register
                ? "Create account"
                : "Sign in"}{" "}
            <ArrowRight size={17} />
          </button>
        </form>
      </main>
    </div>
  );
}

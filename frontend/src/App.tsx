import { useEffect, useState } from "react";
import {
  Activity,
  CalendarDays,
  ClipboardList,
  Database,
  LayoutDashboard,
  LogOut,
  Menu,
  ReceiptText,
  UserRound,
  UsersRound,
  X,
} from "lucide-react";
import {
  Link,
  Navigate,
  NavLink,
  Outlet,
  Route,
  Routes,
  useLocation,
} from "react-router-dom";
import { api, refresh, signOut } from "./api/client";
import { Brand, Feedback, State, useAction } from "./components/ui";
import { Appointments } from "./features/appointments";
import { Chat, ChatPopup } from "./features/chat";
import { CareTeam } from "./features/contacts";
import { Invoices, NotificationBell } from "./features/inbox";
import {
  DoctorDashboard,
  PatientDashboard,
  PatientDetail,
  PatientDirectory,
} from "./features/dashboard";
import { Knowledge } from "./features/knowledge";
import { Profile } from "./features/profile";
import { ProgressView } from "./features/progress";
import { AuthPage, Landing } from "./features/public";
import { Treatment } from "./features/treatment";
import { useAuth } from "./store/auth";
import type { User } from "./types";

function Portal({ role }: { role: "DOCTOR" | "PATIENT" }) {
  const user = useAuth((state) => state.user);
  const initialized = useAuth((state) => state.initialized);
  const [menu, setMenu] = useState(false);
  const location = useLocation();
  const action = useAction<void>();
  useEffect(() => {
    setMenu(false);
    window.scrollTo(0, 0);
  }, [location.pathname]);
  if (!initialized)
    return (
      <main className="wrap">
        <State loading />
      </main>
    );
  if (!user) return <Navigate replace to="/login" />;
  if (user.role !== role) return <Navigate replace to="/portal" />;
  const doctor = role === "DOCTOR";
  const root = doctor ? "/doctor" : "/patient";
  const links = [
    ["", "Dashboard", LayoutDashboard],
    ["appointments", "Appointments", CalendarDays],
    ...(doctor
      ? ([
          ["patients", "Patients", UsersRound],
          ["knowledge-entry", "Clinical knowledge", Database],
        ] as const)
      : ([
          ["treatment", "Treatment plan", ClipboardList],
          ["progress", "Progress", Activity],
          ["care-team", "Care team", UsersRound],
        ] as const)),
    ["invoices", "Invoices", ReceiptText],
    ["profile", "Profile", UserRound],
  ] as const;
  return (
    <div className="portal">
      <header className="mobile-bar">
        <Brand to={root} />
        <button
          type="button"
          className="button outline"
          aria-label={menu ? "Close menu" : "Open menu"}
          aria-expanded={menu}
          onClick={() => setMenu(!menu)}
        >
          {menu ? <X size={20} /> : <Menu size={20} />}
        </button>
      </header>
      <aside className={`sidebar ${menu ? "open" : ""}`}>
        <div className="desktop-brand">
          <Brand to={root} />
        </div>
        <nav aria-label="Workspace navigation">
          {links.map(([slug, label, Icon]) => (
            <NavLink
              key={slug}
              to={slug ? `${root}/${slug}` : root}
              end={!slug}
            >
              <Icon size={19} />
              {label}
            </NavLink>
          ))}
        </nav>
        <div className="sidebar-user">
          <div className="avatar">{user.name.slice(0, 2).toUpperCase()}</div>
          <div>
            <strong>{user.name}</strong>
            <small>{doctor ? "Physiotherapist" : "Patient"}</small>
          </div>
        </div>
        <button
          className="button subtle"
          disabled={action.busy}
          onClick={() => void action.run(signOut)}
        >
          <LogOut size={17} /> Sign out
        </button>
        <Feedback error={action.error} />
      </aside>
      <main className="workspace" id="workspace">
        <div className="workspace-tools">
          <NotificationBell />
        </div>
        <Outlet />
      </main>
      <ChatPopup user={user} />
    </div>
  );
}

function GoToPortal() {
  const { initialized, user } = useAuth();
  if (!initialized)
    return (
      <main className="wrap">
        <State loading />
      </main>
    );
  if (user?.role === "ADMIN")
    return (
      <main className="wrap">
        <h1>PhysioAI administrator</h1>
        <p>Use a doctor or patient account for the clinical workspace.</p>
        <Link to="/">Home</Link>
      </main>
    );
  return (
    <Navigate
      to={user ? (user.role === "DOCTOR" ? "/doctor" : "/patient") : "/login"}
      replace
    />
  );
}

export default function App() {
  const user = useAuth((store) => store.user);
  useEffect(() => {
    const store = useAuth.getState();
    if (!store.initialized)
      void refresh()
        .then(async (token) => {
          if (token) store.setUser(await api<User>("/auth/me"));
        })
        .catch(() => store.setToken(null))
        .finally(store.finish);
  }, []);
  return (
    <Routes>
      <Route path="/" element={<Landing />} />
      <Route path="/login" element={<AuthPage key="login" />} />
      <Route path="/register" element={<AuthPage key="register" register />} />
      <Route path="/portal" element={<GoToPortal />} />
      <Route path="/patient" element={<Portal role="PATIENT" />}>
        <Route path="care-team" element={<CareTeam />} />
        <Route path="invoices" element={<Invoices doctor={false} />} />
        <Route index element={user && <PatientDashboard user={user} />} />
        <Route path="appointments" element={<Appointments doctor={false} />} />
        <Route
          path="treatment"
          element={user && <Treatment patientId={user.id} />}
        />
        <Route
          path="progress"
          element={user && <ProgressView patientId={user.id} canLog />}
        />
        <Route
          path="chat"
          element={user && <Chat key={user.id} user={user} />}
        />
        <Route
          path="profile"
          element={user && <Profile key={user.id} user={user} />}
        />
      </Route>
      <Route path="/doctor" element={<Portal role="DOCTOR" />}>
        <Route path="invoices" element={<Invoices doctor />} />
        <Route index element={user && <DoctorDashboard user={user} />} />
        <Route path="appointments" element={<Appointments doctor />} />
        <Route path="patients" element={<PatientDirectory />} />
        <Route path="patients/:id" element={<PatientDetail />} />
        <Route path="knowledge-entry" element={<Knowledge />} />
        <Route
          path="chat"
          element={user && <Chat key={user.id} user={user} />}
        />
        <Route
          path="profile"
          element={user && <Profile key={user.id} user={user} />}
        />
      </Route>
      <Route
        path="*"
        element={
          <main className="wrap">
            <h1>Page not found</h1>
            <Link to="/">Return home</Link>
          </main>
        }
      />
    </Routes>
  );
}

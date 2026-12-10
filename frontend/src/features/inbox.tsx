import { useQuery } from "@tanstack/react-query";
import * as Dialog from "@radix-ui/react-dialog";
import { Bell } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { api, json, queries } from "../api/client";
import {
  Card,
  dateLabel,
  Feedback,
  Field,
  form,
  PageTitle,
  State,
  text,
  useAction,
} from "../components/ui";
import type { User } from "../types";

type Notice = {
  id: string;
  title: string;
  destination: string;
  read: boolean;
  created_at: string;
};
type Inbox = { unread: number; items: Notice[] };

export function NotificationBell() {
  const [open, setOpen] = useState(false);
  const list = useQuery({
    queryKey: ["notifications"],
    queryFn: () => api<Inbox>("/notifications"),
    refetchInterval: 15_000,
  });
  const action = useAction<void>();
  const mark = (id?: string) =>
    action.run(async () => {
      await api<void>(
        id ? `/notifications/${id}/read` : "/notifications/read",
        { method: "PATCH" },
      );
      await queries.invalidateQueries({ queryKey: ["notifications"] });
    });
  return (
    <Dialog.Root
      open={open}
      onOpenChange={(next) => {
        setOpen(next);
        if (next) void list.refetch();
      }}
    >
      <Dialog.Trigger asChild>
        <button
          className="button outline notification-bell"
          aria-label={`Notifications${list.data?.unread ? `, ${list.data.unread} unread` : ""}`}
        >
          <Bell size={19} />
          {!!list.data?.unread && <span className="unread-dot" />}
        </button>
      </Dialog.Trigger>
      <Dialog.Portal>
        <Dialog.Overlay className="dialog-overlay" />
        <Dialog.Content className="dialog">
          <Dialog.Title>Notifications</Dialog.Title>
          <Dialog.Description>
            Appointment, treatment, and invoice updates.
          </Dialog.Description>
          <div className="actions">
            {!!list.data?.unread && (
              <button
                className="button outline"
                disabled={action.busy}
                onClick={() => void mark()}
              >
                Mark all as read
              </button>
            )}
            <Dialog.Close asChild>
              <button className="button subtle">Close</button>
            </Dialog.Close>
          </div>
          <State
            loading={list.isPending}
            error={list.error}
            empty={
              !list.data?.items.length ? "No notifications yet." : undefined
            }
          />
          <Feedback error={action.error} />
          <ul className="rows">
            {list.data?.items.map((item) => (
              <li key={item.id}>
                <Link
                  className="notice-link"
                  to={item.destination}
                  onClick={() => {
                    if (!item.read) void mark(item.id);
                    setOpen(false);
                  }}
                >
                  {!item.read && (
                    <span className="unread-marker" aria-label="Unread" />
                  )}{" "}
                  {item.title}
                </Link>
                <p>{dateLabel(item.created_at)} UTC</p>
              </li>
            ))}
          </ul>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

type Invoice = {
  id: string;
  counterpart: string;
  amount_minor: number;
  currency: string;
  description: string;
  created_at: string;
  email_queued?: boolean;
};
const currencies = ["INR", "USD", "EUR", "GBP", "CAD", "AUD"];

export function Invoices({ doctor }: { doctor: boolean }) {
  const [offset, setOffset] = useState(0);
  const invoices = useQuery({
    queryKey: ["invoices", offset],
    queryFn: () => api<Invoice[]>(`/invoices?offset=${offset}`),
  });
  const patients = useQuery({
    queryKey: ["patients"],
    queryFn: () => api<User[]>("/patients"),
    enabled: doctor,
  });
  const action = useAction<Invoice>();
  const [sent, setSent] = useState("");
  return (
    <>
      <PageTitle title="Invoices" />
      {doctor && (
        <Card title="Issue invoice">
          <form
            className="stack"
            onSubmit={(event) => {
              const target = event.currentTarget;
              const data = form(event);
              setSent("");
              void action.run(async () => {
                const [major, minor = ""] = text(data, "amount").split(".");
                const invoice = await api<Invoice>(
                  "/invoices",
                  json("POST", {
                    patient_id: text(data, "patient"),
                    description: text(data, "description"),
                    currency: text(data, "currency"),
                    amount_minor:
                      Number(major) * 100 + Number(minor.padEnd(2, "0")),
                    email_patient: data.has("email"),
                  }),
                );
                target.reset();
                setOffset(0);
                await queries.invalidateQueries({ queryKey: ["invoices"] });
                setSent(
                  invoice.email_queued
                    ? "Invoice issued and email queued."
                    : "Invoice issued in the app.",
                );
                return invoice;
              });
            }}
          >
            <State error={patients.error} />
            <div className="form-grid">
              <Field label="Assigned patient">
                <select name="patient" required>
                  <option value="">Choose a patient</option>
                  {patients.data?.map((patient) => (
                    <option key={patient.id} value={patient.id}>
                      {patient.name}
                    </option>
                  ))}
                </select>
              </Field>
              <Field label="Currency">
                <select name="currency">
                  {currencies.map((currency) => (
                    <option key={currency}>{currency}</option>
                  ))}
                </select>
              </Field>
              <Field label="Amount">
                <input
                  name="amount"
                  inputMode="decimal"
                  pattern="[0-9]{1,7}(\.[0-9]{1,2})?"
                  placeholder="0.00"
                  required
                />
              </Field>
            </div>
            <Field label="Service description">
              <textarea name="description" maxLength={500} required />
            </Field>
            <label className="check">
              <input name="email" type="checkbox" defaultChecked /> Email
              invoice to the patient’s account address
            </label>
            <Feedback error={action.error} success={sent} />
            <button
              className="button primary fit"
              disabled={action.busy || !patients.data?.length}
            >
              Issue invoice
            </button>
          </form>
        </Card>
      )}
      <Card title={doctor ? "Issued invoices" : "Your invoices"}>
        <State
          loading={invoices.isPending}
          error={invoices.error}
          empty={
            !invoices.data?.length ? "No invoices on this page." : undefined
          }
        />
        <ul className="rows">
          {invoices.data?.map((invoice) => (
            <li key={invoice.id}>
              <div className="row-main">
                <div>
                  <strong>{invoice.counterpart}</strong>
                  <p className="preserve">{invoice.description}</p>
                  <p>Issued {dateLabel(invoice.created_at)} UTC</p>
                  <p className="invoice-reference">Reference {invoice.id}</p>
                </div>
                <strong>
                  {new Intl.NumberFormat(undefined, {
                    style: "currency",
                    currency: invoice.currency,
                  }).format(invoice.amount_minor / 100)}
                </strong>
              </div>
            </li>
          ))}
        </ul>
        {(offset > 0 || invoices.data?.length === 50) && (
          <div className="actions">
            <button
              className="button outline"
              disabled={!offset}
              onClick={() => setOffset(offset - 50)}
            >
              Previous
            </button>
            <button
              className="button outline"
              disabled={invoices.data?.length !== 50}
              onClick={() => setOffset(offset + 50)}
            >
              Next
            </button>
          </div>
        )}
      </Card>
    </>
  );
}

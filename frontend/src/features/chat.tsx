import * as Dialog from "@radix-ui/react-dialog";
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { MessageCircle, Plus, Send, X } from "lucide-react";
import { api, apiResponse, json, queries, readEvents } from "../api/client";
import {
  Card,
  dateLabel,
  Feedback,
  Field,
  form,
  PageTitle,
  Sources,
  State,
  text,
  useAction,
} from "../components/ui";
import type { Citation, Conversation, Message, User } from "../types";

export function ChatPopup({ user }: { user: User }) {
  return (
    <Dialog.Root>
      <Dialog.Trigger asChild>
        <button className="chat-launcher" aria-label="Open PhysioAI chat">
          <MessageCircle size={24} />
        </button>
      </Dialog.Trigger>
      <Dialog.Portal>
        <Dialog.Overlay className="dialog-overlay chat-overlay" />
        <Dialog.Content className="chat-popup">
          <div className="chat-popup-header">
            <Dialog.Title>
              {user.role === "DOCTOR"
                ? "Clinical AI copilot"
                : "Physio chatbot"}
            </Dialog.Title>
            <Dialog.Close asChild>
              <button className="button subtle" aria-label="Close chat">
                <X size={20} />
              </button>
            </Dialog.Close>
          </div>
          <Dialog.Description className="sr-only">
            Ask about rehabilitation or choose a help topic.
          </Dialog.Description>
          <Chat user={user} compact />
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

export function Chat({
  user,
  compact = false,
}: {
  user: User;
  compact?: boolean;
}) {
  const doctor = user.role === "DOCTOR";
  const [patient, setPatient] = useState(doctor ? "" : user.id);
  const [conversation, setConversation] = useState("");
  const [threadVersion, setThreadVersion] = useState(0);
  const [help, setHelp] = useState(false);
  const patients = useQuery({
    queryKey: ["patients"],
    queryFn: () => api<User[]>("/patients"),
    enabled: doctor,
  });
  const history = useQuery({
    queryKey: ["chat"],
    queryFn: () => api<Conversation[]>("/chat"),
  });
  return (
    <>
      {!compact && (
        <PageTitle
          title={doctor ? "Clinical AI copilot" : "Physio chatbot"}
          detail="Ask about rehabilitation in the context of the assigned treatment plan."
        />
      )}
      <div className={compact ? "chat-grid chat-compact" : "chat-grid"}>
        {compact && (
          <details className="chat-history">
            <summary>Conversation history</summary>
            <div className="stack">
              <button
                className="button outline fit"
                onClick={() => {
                  setConversation("");
                  setThreadVersion((value) => value + 1);
                }}
              >
                <Plus size={16} /> New conversation
              </button>
              <State loading={history.isPending} error={history.error} />
              <div className="chat-list">
                {history.data?.map((row) => (
                  <button
                    key={row.id}
                    onClick={() => {
                      setPatient(row.patient_id);
                      setConversation(row.id);
                    }}
                  >
                    {doctor
                      ? `${patients.data?.find((person) => person.id === row.patient_id)?.name ?? "Patient"} · `
                      : ""}
                    {dateLabel(row.created_at)} UTC
                  </button>
                ))}
              </div>
            </div>
          </details>
        )}
        {!compact && (
          <Card title="Conversations">
            <button
              className="button outline full"
              onClick={() => {
                setConversation("");
                setThreadVersion((value) => value + 1);
              }}
            >
              <Plus size={16} /> New conversation
            </button>
            <State loading={history.isPending} error={history.error} />
            <div className="chat-list">
              {history.data?.map((row) => (
                <button
                  className={row.id === conversation ? "selected" : ""}
                  key={row.id}
                  aria-pressed={row.id === conversation}
                  onClick={() => {
                    setPatient(row.patient_id);
                    setConversation(row.id);
                  }}
                >
                  {doctor && (
                    <strong>
                      {patients.data?.find((item) => item.id === row.patient_id)
                        ?.name ?? "Patient"}
                    </strong>
                  )}
                  <span>{dateLabel(row.created_at)} UTC</span>
                </button>
              ))}
            </div>
          </Card>
        )}
        <Card>
          <button
            className="button outline"
            aria-expanded={help}
            onClick={() => setHelp(!help)}
          >
            What can you do?
          </button>
          {help && (
            <div className="notice spaced">
              <ul className="help-topics">
                {(doctor
                  ? [
                      "Summarize assigned treatment plans",
                      "Review reported recovery trends",
                      "Find rehabilitation guidance and sources",
                    ]
                  : [
                      "Explain prescribed exercises",
                      "Summarize the treatment plan",
                      "Review recorded recovery progress",
                    ]
                ).map((topic) => (
                  <li key={topic}>{topic}</li>
                ))}
              </ul>
            </div>
          )}
          {doctor && (
            <Field label="Patient">
              <select
                value={patient}
                onChange={(event) => {
                  setPatient(event.target.value);
                  setConversation("");
                }}
              >
                <option value="">Select an assigned patient</option>
                {patients.data?.map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.name}
                  </option>
                ))}
              </select>
            </Field>
          )}
          <State error={patients.error} />
          {patient ? (
            <Thread
              key={`${patient}:${conversation}:${threadVersion}`}
              patient={patient}
              initial={conversation}
            />
          ) : (
            <State empty="Choose an assigned patient to start." />
          )}
        </Card>
      </div>
    </>
  );
}

function Thread({ initial, patient }: { initial: string; patient: string }) {
  const [id, setId] = useState(initial);
  const [question, setQuestion] = useState("");
  const [live, setLive] = useState<Message[]>([]);
  const history = useQuery({
    queryKey: ["thread", id],
    queryFn: () => api<Message[]>(`/chat/${id}`),
    enabled: Boolean(id),
  });
  const action = useAction<void>();
  const all = live.length ? live : (history.data ?? []);
  return (
    <div className="stack spaced">
      <p className="notice">
        AI guidance is informational and cannot diagnose a condition or replace
        your clinician.
      </p>
      {initial && (
        <State
          loading={history.isPending && !live.length}
          error={history.error}
        />
      )}
      {all.length === 0 && (
        <div className="chat-empty">
          <MessageCircle size={28} />
          <strong>Start a conversation</strong>
          <p>Ask about your plan, exercises, or recovery.</p>
        </div>
      )}
      <div className="messages" aria-label="Conversation">
        {all.map((message, index) => (
          <article
            className={`message ${message.role} ${message.urgent ? "urgent" : ""}`}
            key={index}
          >
            <strong>
              {message.role === "user"
                ? "You"
                : message.urgent
                  ? "Urgent symptom warning"
                  : "PhysioAI"}
            </strong>
            <p className="preserve">
              {message.body || "Working on a response…"}
            </p>
            <Sources citations={message.citations} />
          </article>
        ))}
      </div>
      <form
        className="stack"
        onSubmit={(event) => {
          const message = text(form(event), "message").trim();
          if (!message) return;
          void action.run(async () => {
            let next = id;
            let done = false;
            const messages: Message[] = [
              ...all,
              { role: "user", body: message, citations: [] },
              { role: "assistant", body: "", citations: [] },
            ];
            const assistant = messages[messages.length - 1];
            setLive([...messages]);
            try {
              const response = await apiResponse(
                id ? `/chat/${id}` : "/chat",
                json("POST", { patient_id: patient, message }),
              );
              await readEvents(response, (kind, payload) => {
                if (kind === "conversation")
                  next = (payload as { id: string }).id;
                if (kind === "delta") {
                  const data = payload as { text: string; urgent?: boolean };
                  assistant.body += data.text;
                  assistant.urgent ||= data.urgent;
                  setLive([...messages]);
                }
                if (kind === "done") {
                  done = true;
                  assistant.citations = (
                    payload as { citations: Citation[] }
                  ).citations;
                  setLive([...messages]);
                }
                if (kind === "error")
                  throw new Error((payload as { detail: string }).detail);
              });
              if (!done)
                throw new Error("The response was interrupted. Try again.");
              setId(next);
              setQuestion("");
              await Promise.all([
                queries.invalidateQueries({ queryKey: ["chat"] }),
                queries.invalidateQueries({ queryKey: ["thread", next] }),
              ]);
              queries.setQueryData(["thread", next], messages);
              setLive([]);
            } catch (error) {
              setLive([]);
              throw error;
            }
          });
        }}
      >
        <Field label="Message">
          <textarea
            name="message"
            value={question}
            onChange={(event) => setQuestion(event.target.value)}
            required
            maxLength={3000}
            placeholder="Type your question…"
          />
        </Field>
        <Feedback error={action.error} />
        <button
          className="button primary fit"
          disabled={action.busy || !question.trim()}
        >
          <Send size={16} /> {action.busy ? "Responding…" : "Send"}
        </button>
      </form>
    </div>
  );
}

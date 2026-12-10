import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api, json, queries } from "../api/client";
import {
  Card,
  Feedback,
  Field,
  form,
  PageTitle,
  State,
  Status,
  useAction,
} from "../components/ui";
import type { KnowledgeEntry } from "../types";

const entryTypes = {
  CONDITION: "New detection / condition",
  EXERCISE: "New exercise protocol",
  CASE: "Complicated clinical case",
  RULE: "Updated clinical rule / contraindication",
};
const fields = [
  ["symptoms", "Symptoms / diagnostic indicators"],
  ["protocol", "Recommended protocol / exercise steps"],
  ["red_flags", "Contraindications / red flags"],
  ["notes", "Clinical notes"],
] as const;

export function Knowledge() {
  const [search, setSearch] = useState("");
  const [type, setType] = useState("");
  const [edit, setEdit] = useState<KnowledgeEntry | null>(null);
  const [offset, setOffset] = useState(0);
  const list = useQuery({
    queryKey: ["knowledge", search, type, offset],
    queryFn: () =>
      api<KnowledgeEntry[]>(
        `/knowledge?${new URLSearchParams({ search, entry_type: type, offset: String(offset) })}`,
      ),
  });
  const action = useAction<KnowledgeEntry>();
  const archive = useAction<KnowledgeEntry>();
  return (
    <>
      <PageTitle
        title="Clinical Knowledge & New Case Entry"
        detail="Add de-identified guidance for use in plan suggestions and clinical chat."
      />
      <Card title={edit ? "Edit knowledge entry" : "New knowledge entry"}>
        <form
          className="stack"
          key={edit?.id ?? "new"}
          onSubmit={(event) => {
            const target = event.currentTarget;
            const data = form(event);
            const body = Object.fromEntries(data.entries());
            void action.run(async () => {
              const result = await api<KnowledgeEntry>(
                edit ? `/knowledge/${edit.id}` : "/knowledge",
                json(edit ? "PUT" : "POST", {
                  ...body,
                  reference: body.reference || null,
                }),
              );
              setEdit(null);
              target.reset();
              await queries.invalidateQueries({ queryKey: ["knowledge"] });
              return result;
            }, "Entry saved and indexed.");
          }}
        >
          <div className="form-grid">
            <Field label="Entry type">
              <select name="entry_type" defaultValue={edit?.entry_type}>
                {Object.entries(entryTypes).map(([key, label]) => (
                  <option key={key} value={key}>
                    {label}
                  </option>
                ))}
              </select>
            </Field>
            <Field label="Title">
              <input
                name="title"
                required
                maxLength={120}
                defaultValue={edit?.title}
              />
            </Field>
            <Field label="Affected body region">
              <input
                name="region"
                required
                maxLength={120}
                defaultValue={edit?.region}
              />
            </Field>
            <Field label="Complexity">
              <select name="severity" defaultValue={edit?.severity}>
                <option value="LOW">Low</option>
                <option value="MODERATE">Moderate</option>
                <option value="HIGH">High</option>
              </select>
            </Field>
            {fields.map(([key, label]) => (
              <Field key={key} label={label}>
                <textarea
                  name={key}
                  defaultValue={edit?.[key]}
                  required={key === "protocol"}
                  maxLength={4000}
                />
              </Field>
            ))}
            <Field label="Reference URL">
              <input
                type="url"
                name="reference"
                defaultValue={edit?.reference ?? ""}
              />
            </Field>
          </div>
          <Feedback error={action.error} success={action.success} />
          <div className="actions">
            <button className="button primary" disabled={action.busy}>
              {action.busy ? "Indexing…" : "Save and index"}
            </button>
            {edit && (
              <button
                type="button"
                className="button outline"
                onClick={() => setEdit(null)}
              >
                Cancel edit
              </button>
            )}
          </div>
        </form>
      </Card>
      <Card title="Your knowledge entries">
        <div className="form-grid">
          <Field label="Search titles">
            <input
              value={search}
              onChange={(event) => {
                setSearch(event.target.value);
                setOffset(0);
              }}
            />
          </Field>
          <Field label="Filter by type">
            <select
              value={type}
              onChange={(event) => {
                setType(event.target.value);
                setOffset(0);
              }}
            >
              <option value="">All types</option>
              {Object.entries(entryTypes).map(([key, label]) => (
                <option key={key} value={key}>
                  {label}
                </option>
              ))}
            </select>
          </Field>
        </div>
        <State
          loading={list.isPending}
          error={list.error}
          empty={list.data?.length === 0 ? "No matching entries." : undefined}
        />
        <ul className="rows">
          {list.data?.map((entry) => (
            <li key={entry.id}>
              <div className="row-main">
                <div>
                  <strong>{entry.title}</strong>
                  <p>
                    {entryTypes[entry.entry_type]} · {entry.region} · Version{" "}
                    {entry.version}
                  </p>
                </div>
                <Status value={entry.status} />
              </div>
              {!entry.archived && (
                <div className="actions">
                  <button
                    className="button outline"
                    onClick={() => {
                      setEdit(entry);
                      window.scrollTo({ top: 0, behavior: "smooth" });
                    }}
                  >
                    Edit
                  </button>
                  <button
                    className="button subtle"
                    disabled={archive.busy}
                    onClick={() =>
                      void archive.run(async () => {
                        const result = await api<KnowledgeEntry>(
                          `/knowledge/${entry.id}`,
                          { method: "DELETE" },
                        );
                        if (edit?.id === entry.id) setEdit(null);
                        await queries.invalidateQueries({
                          queryKey: ["knowledge"],
                        });
                        return result;
                      }, "Entry archived.")
                    }
                  >
                    Archive
                  </button>
                </div>
              )}
            </li>
          ))}
        </ul>
        <Feedback error={archive.error} success={archive.success} />
        {(offset > 0 || list.data?.length === 50) && (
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
              disabled={list.data?.length !== 50}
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

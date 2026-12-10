import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { UserRound } from "lucide-react";
import { api, apiResponse } from "../api/client";
import {
  Card,
  Feedback,
  Field,
  form,
  PageTitle,
  State,
  useAction,
} from "../components/ui";
import type { User } from "../types";

export function Photo({
  id,
  name,
  version = 0,
}: {
  id: string;
  name: string;
  version?: number;
}) {
  const [url, setUrl] = useState("");
  useEffect(() => {
    const controller = new AbortController();
    let objectUrl = "";
    void apiResponse(`/profiles/${id}/photo`, { signal: controller.signal })
      .then((response) => response.blob())
      .then((blob) => {
        if (!controller.signal.aborted) {
          objectUrl = URL.createObjectURL(blob);
          setUrl(objectUrl);
        }
      })
      .catch(() => {
        if (!controller.signal.aborted) setUrl("");
      });
    return () => {
      controller.abort();
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [id, version]);
  return url ? (
    <img className="contact-photo" src={url} alt={`${name}’s profile photo`} />
  ) : (
    <span className="contact-photo contact-placeholder" aria-hidden="true">
      <UserRound />
    </span>
  );
}

export function PhotoUpload({ user }: { user: User }) {
  const action = useAction<void>();
  const [version, setVersion] = useState(0);
  return (
    <Card title="Profile photo">
      <form
        className="stack"
        onSubmit={(event) => {
          const target = event.currentTarget;
          const file = form(event).get("photo");
          if (!(file instanceof File)) return;
          void action.run(async () => {
            await api<void>("/profile/photo", {
              method: "PUT",
              body: file,
              headers: { "Content-Type": file.type },
            });
            setVersion((previous) => previous + 1);
            target.reset();
          }, "Profile photo saved.");
        }}
      >
        <Photo key={version} id={user.id} name={user.name} />
        <Field label="JPEG or PNG, up to 5 MB">
          <input
            type="file"
            name="photo"
            accept="image/jpeg,image/png"
            required
          />
        </Field>
        <Feedback error={action.error} success={action.success} />
        <button className="button outline fit" disabled={action.busy}>
          Save photo
        </button>
      </form>
    </Card>
  );
}

type CareDoctor = Pick<User, "id" | "name" | "profile">;

export function CareTeam() {
  const team = useQuery({
    queryKey: ["care-team"],
    queryFn: () => api<CareDoctor[]>("/patients/me/care-team"),
  });
  return (
    <>
      <PageTitle title="Care team" />
      <State
        loading={team.isPending}
        error={team.error}
        empty={
          !team.data?.length
            ? "Your assigned physiotherapists will appear here."
            : undefined
        }
      />
      {team.data?.map((doctor) => (
        <Card key={doctor.id}>
          <div className="row-main">
            <Photo id={doctor.id} name={doctor.name} />
            <div>
              <h2>{doctor.name}</h2>
              <p>{String(doctor.profile.specialization ?? "")}</p>
              <p>{String(doctor.profile.clinic ?? "")}</p>
              <dl>
                <dt>Contact number</dt>
                <dd>{String(doctor.profile.phone || "Not provided")}</dd>
                <dt>Clinic address</dt>
                <dd className="preserve">
                  {String(doctor.profile.address || "Not provided")}
                </dd>
              </dl>
            </div>
          </div>
        </Card>
      ))}
    </>
  );
}

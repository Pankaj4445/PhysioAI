"""Live tests using a disposable development stack and synthetic accounts."""

import asyncio
import os
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import httpx
import pytest

BASE = os.getenv("PHYSIO_TEST_URL")
pytestmark = pytest.mark.skipif(
    not BASE, reason="Set PHYSIO_TEST_URL for live PostgreSQL/Redis checks"
)
PASSWORD = "temporary-test-password"


async def register(client: httpx.AsyncClient, role: str, name: str) -> dict:
    response = await client.post(
        "/api/v1/auth/register",
        json={
            "email": f"{uuid4().hex}@example.com",
            "name": name,
            "role": role,
            "password": PASSWORD,
        },
    )
    assert response.status_code == 201, response.text
    client.headers["Authorization"] = f"Bearer {response.json()['access_token']}"
    user = await client.get("/api/v1/auth/me")
    assert user.status_code == 200, user.text
    return user.json()


@pytest.mark.asyncio
async def test_clinical_workflow():
    assert BASE is not None
    async with (
        httpx.AsyncClient(base_url=BASE, timeout=20) as doctor,
        httpx.AsyncClient(base_url=BASE, timeout=20) as outsider,
        httpx.AsyncClient(base_url=BASE, timeout=20) as patient,
        httpx.AsyncClient(base_url=BASE, timeout=20) as other_patient,
    ):
        clinician = await register(doctor, "DOCTOR", "Test Clinician")
        await register(outsider, "DOCTOR", "Outside Clinician")
        person = await register(patient, "PATIENT", "Synthetic Patient")
        other = await register(other_patient, "PATIENT", "Other Synthetic Patient")
        slot = (datetime.now(UTC) + timedelta(days=2)).replace(
            hour=9, minute=0, second=0, microsecond=0
        )
        profile = await doctor.put(
            "/api/v1/doctors/profile",
            json={
                "specialization": "Musculoskeletal",
                "license_number": "TEST",
                "clinic": "Test Clinic",
                "availability": [
                    {"weekday": slot.weekday(), "start_minute": 540, "end_minute": 630}
                ],
            },
        )
        assert profile.status_code == 200, profile.text
        assert (await doctor.get(f"/api/v1/patients/{person['id']}")).status_code == 404
        data = {"doctor_id": clinician["id"], "starts_at": slot.isoformat(), "mode": "TELE_REHAB"}
        first, second = await asyncio.gather(
            patient.post("/api/v1/appointments", json=data),
            other_patient.post("/api/v1/appointments", json=data),
        )
        assert sorted([first.status_code, second.status_code]) == [201, 409], [
            first.text,
            second.text,
        ]
        if first.status_code != 201:
            first, patient, other_patient, person, other = (
                second,
                other_patient,
                patient,
                other,
                person,
            )
        appointment_id = first.json()["id"]
        target = f"/api/v1/patients/{person['id']}"
        assert (
            await other_patient.patch(
                f"/api/v1/appointments/{appointment_id}", json={"status": "CANCELLED"}
            )
        ).status_code == 404
        confirmed = await doctor.patch(
            f"/api/v1/appointments/{appointment_id}", json={"status": "CONFIRMED"}
        )
        assert confirmed.status_code == 200, confirmed.text
        assert (await doctor.get(target)).status_code == 200
        assert (await outsider.get(target)).status_code == 404
        assert (await doctor.get(f"/api/v1/patients/{other['id']}")).status_code == 404
        assert (await other_patient.get(target + "/treatments")).status_code == 404

        exercise = await doctor.post(
            "/api/v1/exercises", json={"name": "Knee extension", "instructions": "Demo only"}
        )
        assert exercise.status_code == 201, exercise.text
        exercise_id = exercise.json()["id"]
        prescription = {
            "diagnosis": "Synthetic knee case",
            "goals": "Measure mobility",
            "weeks": 4,
            "exercises": [
                {
                    "exercise_id": exercise_id,
                    "sets": 2,
                    "reps": 8,
                    "frequency": "Three times weekly",
                    "difficulty": "GENTLE",
                }
            ],
        }
        media_upload = f"/api/v1/exercises/{exercise_id}/video"
        video_headers = {"Content-Type": "video/mp4"}
        first_video = b"\x00\x00\x00\x18ftypisom" + b"first video"
        assert (await doctor.post(target + "/treatments", json=prescription)).status_code == 422
        assert (
            await patient.put(media_upload, content=first_video, headers=video_headers)
        ).status_code == 403
        assert (
            await outsider.put(media_upload, content=first_video, headers=video_headers)
        ).status_code == 404
        upload = await doctor.put(media_upload, content=first_video, headers=video_headers)
        assert upload.status_code == 200, upload.text
        assert upload.json()["has_video"]
        plan = await doctor.post(target + "/treatments", json=prescription)
        assert plan.status_code == 201, plan.text
        patient_plans = await patient.get(target + "/treatments")
        assert patient_plans.json()[0]["exercises"][0]["name"] == "Knee extension"
        progress = await patient.put(
            "/api/v1/progress",
            json={
                "day": datetime.now(UTC).date().isoformat(),
                "pain": 8,
                "rom": 90,
                "completed_exercises": [exercise_id],
            },
        )
        assert progress.status_code == 200, progress.text
        assert (await doctor.get(target + "/progress")).json()["streak"] == 1
        alert = await doctor.get("/api/v1/patients/alerts")
        assert alert.status_code == 200, alert.text
        assert any(row["patient_id"] == person["id"] for row in alert.json())
        assert (await outsider.get("/api/v1/patients/alerts")).json() == []

        entry_data = {
            "entry_type": "EXERCISE",
            "title": f"Knee mobility test {uuid4().hex[:10]}",
            "region": "knee",
            "protocol": "Knee extension mobility progression",
            "severity": "LOW",
        }
        entry = await doctor.post("/api/v1/knowledge", json=entry_data)
        assert entry.status_code == 201, entry.text
        assert entry.json()["status"] == "INDEXED"
        entry_id = entry.json()["id"]
        edit = await doctor.put(
            f"/api/v1/knowledge/{entry_id}", json={**entry_data, "notes": "Updated"}
        )
        assert edit.status_code == 200 and edit.json()["version"] == 2, edit.text
        assert (await outsider.delete(f"/api/v1/knowledge/{entry_id}")).status_code == 404
        suggested = await doctor.post(
            target + "/suggest-plan", json={"symptoms": entry_data["title"], "region": "knee"}
        )
        assert suggested.status_code == 200, suggested.text
        assert entry_id in {citation["entry_id"] for citation in suggested.json()["citations"]}
        reply = await patient.post("/api/v1/chat", json={"message": entry_data["title"]})
        assert reply.status_code == 200, reply.text
        assert entry_id in reply.text and "event: done" in reply.text, reply.text
        chat_id = (await patient.get("/api/v1/chat")).json()[0]["id"]
        urgent = await patient.post(
            f"/api/v1/chat/{chat_id}", json={"message": "I have chest pain"}
        )
        assert '"urgent": true' in urgent.text
        assert len((await patient.get(f"/api/v1/chat/{chat_id}")).json()) == 4
        assert (await other_patient.get(f"/api/v1/chat/{chat_id}")).status_code == 404
        archived = await doctor.delete(f"/api/v1/knowledge/{entry_id}")
        assert archived.status_code == 200 and archived.json()["status"] == "ARCHIVED", (
            archived.text
        )
        suggested = await doctor.post(
            target + "/suggest-plan", json={"symptoms": entry_data["title"], "region": "knee"}
        )
        assert entry_id not in {citation["entry_id"] for citation in suggested.json()["citations"]}

        media = f"/api/v1/treatments/{plan.json()['id']}/exercises/{exercise_id}/video"
        assert (await patient.get(media)).content == first_video
        assert (await other_patient.get(media)).status_code == 404
        assert (
            await doctor.put(media_upload, content=b"invalid", headers=video_headers)
        ).status_code == 422
        assert (await patient.get(media)).content == first_video
        replacement = first_video + b"replacement"
        assert (
            await doctor.put(media_upload, content=replacement, headers=video_headers)
        ).status_code == 200
        saved = await patient.get(media, headers={"Range": "bytes=0-11"})
        assert saved.status_code == 206 and saved.content == replacement[:12]
        assert (await patient.get(media)).content == replacement

        original = (await doctor.get("/api/v1/appointments")).json()[0]
        new_slot = (slot + timedelta(minutes=30)).isoformat()
        proposed = await doctor.patch(
            f"/api/v1/appointments/{appointment_id}",
            json={"status": "RESCHEDULED", "starts_at": new_slot},
        )
        assert proposed.status_code == 200, proposed.text
        assert proposed.json()["starts_at"] == original["starts_at"]
        assert proposed.json()["created_at"] == original["created_at"]
        assert proposed.json()["proposal_by"] == clinician["id"]
        decision = f"/api/v1/appointments/{appointment_id}/reschedule-decision"
        assert (await doctor.post(decision, json={"accept": True})).status_code == 403
        assert (await other_patient.post(decision, json={"accept": True})).status_code == 404
        accepted = await patient.post(decision, json={"accept": True})
        assert accepted.status_code == 200, accepted.text
        assert datetime.fromisoformat(accepted.json()["starts_at"]) == datetime.fromisoformat(
            new_slot
        )
        assert accepted.json()["proposed_start"] is None
        assert accepted.json()["status"] == "CONFIRMED"

        assert (
            await patient.put("/api/v1/patients/profile", json={"phone": "+1 555 0100"})
        ).status_code == 200
        assert (await doctor.get(target)).json()["profile"]["phone"] == "+1 555 0100"
        team = await patient.get("/api/v1/patients/me/care-team")
        assert team.status_code == 200 and team.json()[0]["id"] == clinician["id"]
        photo = b"\x89PNG\r\n\x1a\n" + bytes(20)
        assert (
            await doctor.put(
                "/api/v1/profile/photo", content=photo, headers={"Content-Type": "image/png"}
            )
        ).status_code == 204
        assert (await patient.get(f"/api/v1/profiles/{clinician['id']}/photo")).content == photo
        assert (
            await other_patient.get(f"/api/v1/profiles/{clinician['id']}/photo")
        ).status_code == 404

        invoice_data = {
            "patient_id": person["id"],
            "description": "Consultation",
            "currency": "INR",
            "amount_minor": 150000,
            "email_patient": False,
        }
        assert (await outsider.post("/api/v1/invoices", json=invoice_data)).status_code == 404
        invoice = await doctor.post("/api/v1/invoices", json=invoice_data)
        assert invoice.status_code == 201, invoice.text
        assert (await patient.get("/api/v1/invoices")).json()[0]["id"] == invoice.json()["id"]
        assert (await other_patient.get("/api/v1/invoices")).json() == []
        notices = (await patient.get("/api/v1/notifications")).json()
        assert notices["unread"] >= 3
        assert any(row["destination"] == "/patient/invoices" for row in notices["items"])
        notification_id = notices["items"][0]["id"]
        assert (
            await other_patient.patch(f"/api/v1/notifications/{notification_id}/read")
        ).status_code == 404
        assert (await patient.patch("/api/v1/notifications/read")).status_code == 204
        assert (await patient.get("/api/v1/notifications")).json()["unread"] == 0

        help_reply = await patient.post(f"/api/v1/chat/{chat_id}", json={"message": "help"})
        assert "Summarize your treatment plan" in help_reply.text

        old_access = patient.headers["Authorization"]
        old_refresh = patient.cookies["physio_refresh"]
        rotated = await patient.post("/api/v1/auth/refresh")
        assert rotated.status_code == 200, rotated.text
        assert (
            await patient.get("/api/v1/auth/me", headers={"Authorization": old_access})
        ).status_code == 401
        assert (
            await patient.post(
                "/api/v1/auth/refresh", headers={"Cookie": f"physio_refresh={old_refresh}"}
            )
        ).status_code == 401
        patient.headers["Authorization"] = f"Bearer {rotated.json()['access_token']}"
        assert (await patient.post("/api/v1/auth/logout")).status_code == 204
        assert (await patient.get("/api/v1/auth/me")).status_code == 401

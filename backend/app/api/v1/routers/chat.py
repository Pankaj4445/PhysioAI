import asyncio
import json
import logging
from uuid import UUID

import httpx
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import select

from app.ai.chatbot.service import DISCLAIMER, ESCALATION, RED_FLAGS, ClinicalContext
from app.ai.providers.clients import generation_timeout, llm
from app.api.v1.dependencies import DB, Actor, Doctor, rate_limit, scoped_patient
from app.models import Conversation, Message
from app.schemas import ChatInput, SuggestInput

logger = logging.getLogger("physio.ai")

router = APIRouter(tags=["Clinical AI"])


def event(kind: str, payload):
    return f"event: {kind}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"


@router.post("/patients/{patient_id}/suggest-plan")
async def suggest(patient_id: UUID, data: SuggestInput, actor: Doctor, db: DB, request: Request):
    await rate_limit(request, "ai", 15, str(actor.id))
    patient = await scoped_patient(db, actor, patient_id)
    if RED_FLAGS.search(data.symptoms):
        return {"draft": ESCALATION, "citations": [], "disclaimer": DISCLAIMER, "urgent": True}
    try:
        system, refs = await ClinicalContext(db).build(
            actor, patient, data.symptoms, True, data.region, data.severity
        )
        answer = await asyncio.wait_for(
            llm().complete(system, [{"role": "user", "content": data.symptoms}]),
            generation_timeout(),
        )
    except (httpx.TimeoutException, TimeoutError) as error:
        logger.warning("AI plan suggestion timed out (%s)", type(error).__name__)
        raise HTTPException(
            504, "AI plan generation timed out. Try a shorter symptom summary."
        ) from error
    except (httpx.HTTPError, ValueError) as error:
        logger.warning("AI plan suggestion failed (%s)", type(error).__name__)
        raise HTTPException(502, "AI provider is unavailable") from error
    return {"draft": answer, "citations": refs, "disclaimer": DISCLAIMER, "urgent": False}


async def get_conversation(key: UUID, actor: Actor, db: DB):
    row = await db.scalar(
        select(Conversation).where(Conversation.id == key, Conversation.owner_id == actor.id)
    )
    if row is None:
        raise HTTPException(404, "Conversation not found")
    return row, await scoped_patient(db, actor, row.patient_id)


@router.get("/chat")
async def conversations(actor: Actor, db: DB):
    rows = await db.scalars(
        select(Conversation)
        .where(Conversation.owner_id == actor.id)
        .order_by(Conversation.created_at.desc())
        .limit(30)
    )
    return [
        {"id": row.id, "patient_id": row.patient_id, "created_at": row.created_at} for row in rows
    ]


@router.get("/chat/{conversation_id}")
async def history(conversation_id: UUID, actor: Actor, db: DB):
    row, _ = await get_conversation(conversation_id, actor, db)
    messages = list(
        await db.scalars(
            select(Message)
            .where(Message.conversation_id == row.id)
            .order_by(Message.created_at.desc(), Message.id.desc())
            .limit(100)
        )
    )
    return [
        {"role": item.role, "body": item.body, "citations": item.citations}
        for item in reversed(messages)
    ]


@router.post("/chat")
async def new_chat(data: ChatInput, actor: Actor, db: DB, request: Request):
    patient = await scoped_patient(db, actor, data.patient_id or actor.id)
    await rate_limit(request, "ai", 15, str(actor.id))
    row = Conversation(owner_id=actor.id, patient_id=patient.id)
    db.add(row)
    await db.flush()
    return reply(row, actor, patient, data, db)


@router.post("/chat/{conversation_id}")
async def continue_chat(
    conversation_id: UUID, data: ChatInput, actor: Actor, db: DB, request: Request
):
    row, patient = await get_conversation(conversation_id, actor, db)
    if data.patient_id and data.patient_id != patient.id:
        raise HTTPException(422, "Conversation belongs to another patient")
    await rate_limit(request, "ai", 15, str(actor.id))
    return reply(row, actor, patient, data, db)


def reply(row, actor, patient, data, db):
    async def stream():
        key = row.id
        try:
            # Serialize turns in the same conversation so assistant responses retain their ordering.
            await db.execute(
                select(Conversation.id).where(Conversation.id == key).with_for_update()
            )
            history = list(
                await db.scalars(
                    select(Message)
                    .where(Message.conversation_id == key)
                    .order_by(Message.created_at.desc(), Message.id.desc())
                    .limit(12)
                )
            )
            yield event("conversation", {"id": str(key)})
            turns = [{"role": item.role, "content": item.body} for item in reversed(history)]
            turns.append({"role": "user", "content": data.message})
            refs = []
            if RED_FLAGS.search(data.message):
                answer = ESCALATION + "\n\n" + DISCLAIMER
                yield event("delta", {"text": answer, "urgent": True})
            elif data.message.lower().strip(" ?.!") in {
                "help",
                "chatbot help",
                "what can you do",
                "show help",
                "help me",
            }:
                options = (
                    "• Summarize a patient’s assigned treatment plan.\n"
                    "• Review recent recovery trends.\n"
                    "• Find rehabilitation guidance and sources."
                    if actor.role == "DOCTOR"
                    else "• Explain an exercise prescribed by your physiotherapist.\n"
                    "• Summarize your treatment plan.\n"
                    "• Review your recorded recovery progress."
                )
                answer = f"I can help you with these topics:\n{options}\n\n{DISCLAIMER}"
                yield event("delta", {"text": answer})
            else:
                async with asyncio.timeout(generation_timeout()):
                    system, refs = await ClinicalContext(db).build(actor, patient, data.message)
                    parts = []
                    async for part in llm().stream(system, turns):
                        parts.append(part)
                        yield event("delta", {"text": part})
                footer = "\n\n" + DISCLAIMER
                yield event("delta", {"text": footer})
                answer = "".join(parts) + footer
            db.add(Message(conversation_id=key, role="user", body=data.message))
            await db.flush()
            from sqlalchemy import func

            db.add(
                Message(
                    conversation_id=key,
                    role="assistant",
                    body=answer,
                    citations=refs,
                    created_at=func.clock_timestamp(),
                )
            )
            await db.commit()
            yield event("done", {"citations": refs})
        except (httpx.HTTPError, TimeoutError, ValueError):
            await db.rollback()
            yield event(
                "error", {"detail": "The AI provider could not complete the response. Try again."}
            )

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )

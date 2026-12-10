from datetime import UTC, date, datetime
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.ai.chatbot.service import RED_FLAGS
from app.ai.providers.clients import MockProvider
from app.ai.rag.engine import ReciprocalRankFusion, chunk_text
from app.core.security import decode_access, new_session
from app.services.appointments import scheduled_slots


def test_slot_boundaries_and_blocked_dates():
    day = date(2030, 1, 7)
    profile = {
        "duration": 30,
        "availability": [
            {"weekday": 0, "start_minute": 540, "end_minute": 610},
            {"weekday": 0, "start_minute": 540, "end_minute": 570},
        ],
    }
    assert scheduled_slots(profile, day) == [
        (datetime(2030, 1, 7, 9, 0, tzinfo=UTC), datetime(2030, 1, 7, 9, 30, tzinfo=UTC)),
        (datetime(2030, 1, 7, 9, 30, tzinfo=UTC), datetime(2030, 1, 7, 10, 0, tzinfo=UTC)),
    ]
    assert scheduled_slots({**profile, "blocked_dates": [day.isoformat()]}, day) == []


def test_hybrid_fusion_and_chunk_overlap():
    candidate, sparse, dense = uuid4(), uuid4(), uuid4()
    assert ReciprocalRankFusion().fuse([sparse, candidate], [dense, candidate])[0] == candidate
    assert chunk_text("one two three four five", size=3, overlap=1) == [
        "one two three",
        "three four five",
    ]


@pytest.mark.asyncio
async def test_mock_embedding_is_deterministic_and_normalized():
    provider = MockProvider()
    first, second = await provider.embed(["knee extension", "KNEE EXTENSION"])
    assert first == second
    assert len(first) == 384
    assert sum(value**2 for value in first) == pytest.approx(1)


def test_access_token_claims_and_tamper_rejection():
    user = uuid4()
    access, refresh, access_id, _ = new_session(user)
    assert decode_access(access) == (user, access_id)
    assert refresh not in access
    with pytest.raises(HTTPException, match="Invalid or expired session"):
        decode_access(access + "invalid")


@pytest.mark.parametrize("phrase", ["I have chest pain", "new saddle numbness", "sudden swelling"])
def test_urgent_symptoms(phrase):
    assert RED_FLAGS.search(phrase)

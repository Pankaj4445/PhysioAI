from datetime import UTC, date, datetime, timedelta

from app.models import Progress


def analytics(rows: list[Progress], sessions_per_week: int) -> dict:
    today = datetime.now(UTC).date()
    completed = {row.day for row in rows if row.content["completed_exercises"]}
    cursor = today if today in completed else today - timedelta(days=1)
    streak = 0
    while cursor in completed:
        cursor -= timedelta(days=1)
        streak += 1
    weekly = []
    monday = today - timedelta(days=today.weekday())
    for index in range(3, -1, -1):
        first = monday - timedelta(weeks=index)
        count = sum(first <= day < first + timedelta(days=7) for day in completed)
        weekly.append(
            {
                "week": first,
                "sessions": count,
                "completion_rate": min(100, round(100 * count / sessions_per_week))
                if sessions_per_week
                else None,
            }
        )
    return {
        "streak": streak,
        "weekly": weekly,
        "pain_delta": rows[-1].content["pain"] - rows[0].content["pain"] if len(rows) > 1 else None,
    }


def view(row: Progress) -> dict:
    return {"day": row.day, **row.content}


def cutoff() -> date:
    return datetime.now(UTC).date() - timedelta(days=89)

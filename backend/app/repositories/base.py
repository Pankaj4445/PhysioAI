from typing import Generic, TypeVar
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Appointment, Assignment, Base

Model = TypeVar("Model", bound=Base)


class BaseRepository(Generic[Model]):
    def __init__(self, db: AsyncSession, model: type[Model]):
        self.db = db
        self.model = model

    async def get(self, key: UUID) -> Model | None:
        return await self.db.get(self.model, key)


class AssignmentRepository(BaseRepository[Assignment]):
    def __init__(self, db: AsyncSession):
        super().__init__(db, Assignment)

    async def linked(self, doctor: UUID, patient: UUID) -> bool:
        return await self.db.get(Assignment, (doctor, patient)) is not None


class AppointmentRepository(BaseRepository[Appointment]):
    def __init__(self, db: AsyncSession):
        super().__init__(db, Appointment)

    async def for_update(self, key: UUID) -> Appointment | None:
        return await self.db.scalar(
            select(Appointment)
            .where(Appointment.id == key)
            .with_for_update()
            .execution_options(populate_existing=True)
        )

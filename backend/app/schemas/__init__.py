from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, EmailStr, Field, HttpUrl, model_validator


class DTO(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


Short = Annotated[str, Field(min_length=1, max_length=120)]
Long = Annotated[str, Field(max_length=4000)]
Password = Annotated[str, Field(min_length=12, max_length=128)]
Rating = Annotated[int, Field(ge=0, le=10)]


class Register(DTO):
    email: EmailStr
    name: Short
    role: Literal["DOCTOR", "PATIENT"]
    password: Password
    registration_code: str = Field(default="", max_length=256)


class Login(DTO):
    email: EmailStr
    password: Password


class ChangePassword(DTO):
    current_password: Password
    new_password: Password


class UserView(DTO):
    id: UUID
    name: str
    email: EmailStr
    role: str
    profile: dict


class Window(DTO):
    weekday: int = Field(ge=0, le=6)
    start_minute: int = Field(ge=0, lt=1440)
    end_minute: int = Field(gt=0, le=1440)

    @model_validator(mode="after")
    def check_range(self):
        if self.start_minute >= self.end_minute:
            raise ValueError("Availability must end after it starts")
        return self


class DoctorProfile(DTO):
    phone: str = Field(default="", max_length=40)
    address: str = Field(default="", max_length=500)
    specialization: Short
    license_number: Short
    clinic: Short
    bio: Long = ""
    duration: int = Field(default=30, ge=10, le=180)
    availability: list[Window] = Field(default_factory=list, max_length=35)
    blocked_dates: list[date] = Field(default_factory=list, max_length=366)


class PatientProfile(DTO):
    phone: str = Field(default="", max_length=40)
    date_of_birth: date | None = None
    demographics: Long = ""
    primary_complaint: Long = ""
    medical_history: Long = ""
    mobility_baseline: Long = ""


class Booking(DTO):
    doctor_id: UUID
    patient_id: UUID | None = None
    starts_at: AwareDatetime
    mode: Literal["IN_PERSON", "TELE_REHAB"]


class AppointmentChange(DTO):
    status: Literal["CONFIRMED", "COMPLETED", "CANCELLED", "RESCHEDULED"]
    starts_at: AwareDatetime | None = None


class ExerciseCreate(DTO):
    name: Short
    instructions: Long


class Prescription(DTO):
    exercise_id: UUID
    sets: int = Field(ge=1, le=20)
    reps: int = Field(ge=1, le=100)
    hold_seconds: int = Field(default=0, ge=0, le=600)
    frequency: Short
    difficulty: Literal["GENTLE", "MODERATE", "CHALLENGING"]
    sessions_per_week: int = Field(default=3, ge=1, le=7)


class Plan(DTO):
    diagnosis: Long
    goals: Long
    weeks: int = Field(ge=1, le=104)
    precautions: Long = ""
    exercises: list[Prescription] = Field(min_length=1, max_length=40)

    @model_validator(mode="after")
    def unique_exercises(self):
        if len({exercise.exercise_id for exercise in self.exercises}) != len(self.exercises):
            raise ValueError("Each exercise can be prescribed once per plan")
        return self


class ProgressInput(DTO):
    mobility: Rating | None = None
    day: date
    completed_exercises: set[UUID] = Field(default_factory=set, max_length=40)
    pain: Rating
    rom: float | None = Field(default=None, ge=0, le=360)
    fatigue: Rating = 0
    stiffness: Rating = 0
    notes: Long = ""


class KnowledgeInput(DTO):
    entry_type: Literal["CONDITION", "EXERCISE", "CASE", "RULE"]
    title: Short
    region: Short
    symptoms: Long = ""
    protocol: Long
    red_flags: Long = ""
    severity: Literal["LOW", "MODERATE", "HIGH"]
    notes: Long = ""
    reference: HttpUrl | None = None


class ChatInput(DTO):
    patient_id: UUID | None = None
    message: Annotated[str, Field(min_length=1, max_length=3000)]


class SuggestInput(DTO):
    symptoms: Annotated[str, Field(min_length=1, max_length=3000)]
    region: Short | None = None
    severity: Literal["LOW", "MODERATE", "HIGH"] | None = None


class RescheduleDecision(DTO):
    accept: bool


class InvoiceCreate(DTO):
    patient_id: UUID
    description: str = Field(min_length=1, max_length=500)
    currency: Literal["INR", "USD", "EUR", "GBP", "CAD", "AUD"]
    amount_minor: int = Field(gt=0, le=999999999)
    email_patient: bool = True


class ExerciseReminderPreference(DTO):
    email: EmailStr | None = Field(default=None, max_length=254)

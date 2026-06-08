import datetime as dt
import logging
from typing import Optional

from fastapi import FastAPI, Depends, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import AliasChoices, BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import func, select, text, and_
from sqlalchemy.orm import Session
import uvicorn

logger = logging.getLogger("voicehospitalbot")

from database import init_db, Appointment, DoctorAvailability, get_db, engine, is_sqlite

init_db()


def ensure_sqlite_schema() -> None:
    """
    Local SQLite helper for development/testing.
    - create_all() creates missing tables.
    - This helper adds missing columns to old existing tables.
    """
    if not is_sqlite():
        return

    with engine.begin() as connection:
        appointment_columns = {
            row[1]
            for row in connection.execute(text("PRAGMA table_info(appointments)"))
        }

        if "doctor_name" not in appointment_columns:
            connection.execute(text("ALTER TABLE appointments ADD COLUMN doctor_name VARCHAR"))

        if "speciality" not in appointment_columns:
            connection.execute(text("ALTER TABLE appointments ADD COLUMN speciality VARCHAR"))

        if "phone_number" not in appointment_columns:
            connection.execute(text("ALTER TABLE appointments ADD COLUMN phone_number VARCHAR"))


ensure_sqlite_schema()

app = FastAPI(title="Clinic Appointment Backend for Vapi")


@app.middleware("http")
async def log_requests(request: Request, call_next):
    logger.info("%s %s", request.method, request.url.path)
    response = await call_next(request)
    logger.info("%s %s -> %s", request.method, request.url.path, response.status_code)
    return response


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    logger.error(
        "Validation error on %s %s: %s",
        request.method,
        request.url.path,
        exc.errors(),
    )
    return JSONResponse(
        status_code=422,
        content={
            "success": False,
            "message": "Invalid request parameters. Use date in YYYY-MM-DD format.",
            "detail": exc.errors(),
        },
    )


@app.get("/health")
def health_check():
    return {"status": "ok"}


def _parse_flexible_date(value) -> dt.date:
    if isinstance(value, dt.date):
        return value
    if isinstance(value, dt.datetime):
        return value.date()
    if isinstance(value, str):
        cleaned = value.strip()
        for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%B %d, %Y", "%b %d, %Y", "%d-%m-%Y"):
            try:
                return dt.datetime.strptime(cleaned, fmt).date()
            except ValueError:
                continue
        try:
            return dt.date.fromisoformat(cleaned[:10])
        except ValueError:
            pass
    raise ValueError(f"Could not parse date: {value}")


# -----------------------------------------------------------------------------
# Pydantic models
# -----------------------------------------------------------------------------
class AppointmentRequest(BaseModel):
    patient_name: str
    phone_number: Optional[str] = None
    reason: Optional[str] = None
    start_time: dt.datetime


class AppointmentResponse(BaseModel):
    id: int
    patient_name: str
    phone_number: Optional[str] = None
    reason: Optional[str] = None
    start_time: dt.datetime
    canceled: bool
    created_at: dt.datetime
    doctor_name: Optional[str] = None
    speciality: Optional[str] = None


class CancelAppointmentRequest(BaseModel):
    patient_name: str
    date: dt.date


class CancelAppointmentResponse(BaseModel):
    canceled_count: int


class DoctorAvailabilitySeedItem(BaseModel):
    doctor_name: str
    speciality: str
    date: dt.date
    start_time: str = Field(..., description="Example: 10:00 AM")
    end_time: str = Field(..., description="Example: 10:30 AM")
    status: str = Field(default="available", description="available or booked")


class SeedDoctorAvailabilityRequest(BaseModel):
    slots: list[DoctorAvailabilitySeedItem]


class SeedDoctorAvailabilityResponse(BaseModel):
    inserted_count: int
    updated_count: int
    message: str


class DoctorAvailabilityListItem(BaseModel):
    id: int
    doctor_name: str
    speciality: str
    date: dt.date
    start_time: str
    end_time: str
    status: str


class GetAvailableDoctorsRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    date: dt.date = Field(
        ...,
        description="Appointment date in YYYY-MM-DD format",
        validation_alias=AliasChoices("date", "appointment_date"),
    )
    speciality: Optional[str] = Field(default=None, description="Requested speciality, for example Cardiologist")
    reason: Optional[str] = Field(
        default=None,
        description="Patient reason or symptoms, for example headache or chest pain",
        validation_alias=AliasChoices("reason", "symptoms", "complaint"),
    )
    doctor_name: Optional[str] = Field(default=None, description="Optional preferred doctor name")
    start_time: Optional[str] = Field(
        default=None,
        description="Optional preferred time, for example 10:00 AM",
        validation_alias=AliasChoices("start_time", "time", "appointment_time"),
    )

    @field_validator("date", mode="before")
    @classmethod
    def parse_date(cls, value):
        return _parse_flexible_date(value)


class AvailableSlotResponse(BaseModel):
    start_time: str
    end_time: str
    status: str


class DoctorAvailabilityResponse(BaseModel):
    doctor_name: str
    speciality: str
    available_slots: list[AvailableSlotResponse]


class GetAvailableDoctorsResponse(BaseModel):
    success: bool
    date: dt.date
    available_doctors: list[DoctorAvailabilityResponse]
    message: str
    requested_time: Optional[str] = None
    requested_time_available: Optional[bool] = None
    resolved_speciality: Optional[str] = None
    resolved_from_reason: Optional[str] = None


class BookDoctorAppointmentRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    patient_name: str
    phone_number: Optional[str] = None
    reason: Optional[str] = Field(
        default=None,
        description="Patient reason or symptoms used to pick the right doctor",
        validation_alias=AliasChoices("reason", "symptoms", "complaint"),
    )
    doctor_name: Optional[str] = Field(
        default=None,
        description="Optional when reason or speciality is provided",
    )
    speciality: Optional[str] = None
    date: dt.date = Field(
        ...,
        description="Appointment date in YYYY-MM-DD format",
        validation_alias=AliasChoices("date", "appointment_date"),
    )
    start_time: str = Field(
        ...,
        description="Example: 10:00 AM",
        validation_alias=AliasChoices("start_time", "time", "appointment_time"),
    )

    @field_validator("date", mode="before")
    @classmethod
    def parse_date(cls, value):
        return _parse_flexible_date(value)


class BookDoctorAppointmentResponse(BaseModel):
    success: bool
    message: str
    appointment: AppointmentResponse


# -----------------------------------------------------------------------------
# Helper functions
# -----------------------------------------------------------------------------
SPECIALITY_KEYWORDS: dict[str, list[str]] = {
    "Cardiologist": [
        "chest pain",
        "heart",
        "cardiac",
        "blood pressure",
        "hypertension",
        "palpitation",
        "breathless",
        "breathlessness",
    ],
    "Dentist": [
        "toothache",
        "tooth pain",
        "dental",
        "teeth",
        "tooth",
        "gum",
        "cavity",
        "jaw pain",
    ],
    "Neurologist": [
        "headache",
        "migraine",
        "dizziness",
        "vertigo",
        "seizure",
        "numbness",
        "tingling",
    ],
}


def _normalize(value: Optional[str]) -> str:
    return (value or "").strip().lower()


def _resolve_speciality_from_reason(reason: Optional[str]) -> Optional[str]:
    """Map patient reason/symptoms to the most relevant doctor speciality."""
    if not reason:
        return None

    normalized_reason = _normalize(reason)
    for speciality, keywords in SPECIALITY_KEYWORDS.items():
        if any(keyword in normalized_reason for keyword in keywords):
            return speciality
    return None


def _parse_time(time_text: str) -> dt.time:
    """Accepts '10:00 AM', '10:00', or '14:30'."""
    cleaned = time_text.strip()
    for fmt in ("%I:%M %p", "%H:%M"):
        try:
            return dt.datetime.strptime(cleaned, fmt).time()
        except ValueError:
            continue
    raise HTTPException(
        status_code=400,
        detail=f"Invalid time format: {time_text}. Use format like '10:00 AM'.",
    )


def _format_time(value: dt.time) -> str:
    return value.strftime("%I:%M %p")


def _appointment_to_response(appointment: Appointment) -> AppointmentResponse:
    return AppointmentResponse(
        id=appointment.id,
        patient_name=appointment.patient_name,
        phone_number=appointment.phone_number,
        reason=appointment.reason,
        start_time=appointment.start_time,
        canceled=appointment.cancelled,
        created_at=appointment.created_at,
        doctor_name=appointment.doctor_name,
        speciality=appointment.speciality,
    )


def _seed_initial_doctor_availability(db: Session) -> None:
    """Adds your sample doctor availability data only if the table is empty."""
    existing_count = db.execute(select(func.count(DoctorAvailability.id))).scalar_one()
    if existing_count > 0:
        return

    sample_slots = [
        {
            "doctor_name": "Dr. Ramesh",
            "speciality": "Cardiologist",
            "date": dt.date(2026, 6, 6),
            "start_time": _parse_time("10:00 AM"),
            "end_time": _parse_time("10:30 AM"),
            "status": "available",
        },
        {
            "doctor_name": "Dr. Ramesh",
            "speciality": "Cardiologist",
            "date": dt.date(2026, 6, 6),
            "start_time": _parse_time("10:30 AM"),
            "end_time": _parse_time("11:00 AM"),
            "status": "booked",
        },
        {
            "doctor_name": "Dr. Ramesh",
            "speciality": "Cardiologist",
            "date": dt.date(2026, 6, 6),
            "start_time": _parse_time("11:00 AM"),
            "end_time": _parse_time("11:30 AM"),
            "status": "available",
        },
        {
            "doctor_name": "Dr. Ramesh",
            "speciality": "Cardiologist",
            "date": dt.date(2026, 6, 6),
            "start_time": _parse_time("11:30 AM"),
            "end_time": _parse_time("12:00 PM"),
            "status": "available",
        },
        {
            "doctor_name": "Dr. Ramesh",
            "speciality": "Cardiologist",
            "date": dt.date(2026, 6, 6),
            "start_time": _parse_time("12:00 PM"),
            "end_time": _parse_time("12:30 PM"),
            "status": "available",
        },
        {
            "doctor_name": "Dr. Ramesh",
            "speciality": "Cardiologist",
            "date": dt.date(2026, 6, 6),
            "start_time": _parse_time("12:30 PM"),
            "end_time": _parse_time("01:00 PM"),
            "status": "available",
        },
        {
            "doctor_name": "Dr. Priya",
            "speciality": "Dentist",
            "date": dt.date(2026, 6, 6),
            "start_time": _parse_time("11:00 AM"),
            "end_time": _parse_time("11:30 AM"),
            "status": "available",
        },
        {
            "doctor_name": "Dr. Priya",
            "speciality": "Dentist",
            "date": dt.date(2026, 6, 6),
            "start_time": _parse_time("11:30 AM"),
            "end_time": _parse_time("12:00 PM"),
            "status": "available",
        },
        {
            "doctor_name": "Dr. Priya",
            "speciality": "Dentist",
            "date": dt.date(2026, 6, 6),
            "start_time": _parse_time("12:00 PM"),
            "end_time": _parse_time("12:30 PM"),
            "status": "available",
        },
        {
            "doctor_name": "Dr. Priya",
            "speciality": "Dentist",
            "date": dt.date(2026, 6, 6),
            "start_time": _parse_time("12:30 PM"),
            "end_time": _parse_time("01:00 PM"),
            "status": "available",
        },
        {
            "doctor_name": "Dr. Mehta",
            "speciality": "Neurologist",
            "date": dt.date(2026, 6, 6),
            "start_time": _parse_time("10:00 AM"),
            "end_time": _parse_time("10:30 AM"),
            "status": "available",
        },
        {
            "doctor_name": "Dr. Mehta",
            "speciality": "Neurologist",
            "date": dt.date(2026, 6, 6),
            "start_time": _parse_time("02:00 PM"),
            "end_time": _parse_time("02:30 PM"),
            "status": "available",
        },
    ]

    for slot in sample_slots:
        db.add(DoctorAvailability(**slot))
    db.commit()


@app.on_event("startup")
def startup_seed_data() -> None:
    db = next(get_db())
    try:
        _seed_initial_doctor_availability(db)
    finally:
        db.close()


# -----------------------------------------------------------------------------
# Existing appointment endpoints
# -----------------------------------------------------------------------------
@app.post("/schedule_appointment/", response_model=AppointmentResponse)
def schedule_appointment(request: AppointmentRequest, db: Session = Depends(get_db)):
    new_appointment = Appointment(
        patient_name=request.patient_name.strip(),
        phone_number=request.phone_number.strip() if request.phone_number else None,
        reason=request.reason,
        start_time=request.start_time,
    )
    db.add(new_appointment)
    db.commit()
    db.refresh(new_appointment)
    return _appointment_to_response(new_appointment)


@app.post("/cancel_appointment/", response_model=CancelAppointmentResponse)
def cancel_appointment(request: CancelAppointmentRequest, db: Session = Depends(get_db)):
    patient_name = request.patient_name.strip()
    start_dt = dt.datetime.combine(request.date, dt.time.min)
    end_dt = start_dt + dt.timedelta(days=1)

    all_appointments = db.execute(
        select(Appointment).where(
            func.lower(Appointment.patient_name) == patient_name.lower(),
            Appointment.start_time >= start_dt,
            Appointment.start_time < end_dt,
        )
    ).scalars().all()

    if not all_appointments:
        raise HTTPException(
            status_code=404,
            detail=f"No appointments found for '{patient_name}' on {request.date.isoformat()}",
        )

    appointments = [a for a in all_appointments if not a.cancelled]
    if not appointments:
        raise HTTPException(
            status_code=404,
            detail=f"All appointments for '{patient_name}' on {request.date.isoformat()} are already canceled",
        )

    for appointment in appointments:
        appointment.cancelled = True

        # Free the related doctor availability slot, if appointment_id is mapped.
        slot = db.execute(
            select(DoctorAvailability).where(DoctorAvailability.appointment_id == appointment.id)
        ).scalar_one_or_none()
        if slot:
            slot.status = "available"
            slot.appointment_id = None

    db.commit()
    return CancelAppointmentResponse(canceled_count=len(appointments))


@app.get("/list_appointments/", response_model=list[AppointmentResponse])
def list_appointments(
    date: dt.date | None = Query(default=None, description="Date to list appointments for, defaults to today"),
    db: Session = Depends(get_db),
):
    list_date = date or dt.date.today()
    start_dt = dt.datetime.combine(list_date, dt.time.min)
    end_dt = start_dt + dt.timedelta(days=1)

    result = db.execute(
        select(Appointment)
        .where(Appointment.cancelled == False)
        .where(Appointment.start_time >= start_dt)
        .where(Appointment.start_time < end_dt)
        .order_by(Appointment.start_time.asc())
    )

    return [_appointment_to_response(appointment) for appointment in result.scalars().all()]


# -----------------------------------------------------------------------------
# Optional endpoint to ingest doctor availability rows into the new table
# -----------------------------------------------------------------------------
@app.post("/seed_doctor_availability/", response_model=SeedDoctorAvailabilityResponse)
def seed_doctor_availability(request: SeedDoctorAvailabilityRequest, db: Session = Depends(get_db)):
    inserted_count = 0
    updated_count = 0

    for item in request.slots:
        start_time = _parse_time(item.start_time)
        end_time = _parse_time(item.end_time)
        status = _normalize(item.status)

        if status not in {"available", "booked"}:
            raise HTTPException(status_code=400, detail="status must be either 'available' or 'booked'")

        existing_slot = db.execute(
            select(DoctorAvailability).where(
                func.lower(DoctorAvailability.doctor_name) == _normalize(item.doctor_name),
                DoctorAvailability.date == item.date,
                DoctorAvailability.start_time == start_time,
            )
        ).scalar_one_or_none()

        if existing_slot:
            existing_slot.speciality = item.speciality.strip()
            existing_slot.end_time = end_time
            existing_slot.status = status
            if status == "available":
                existing_slot.appointment_id = None
            updated_count += 1
        else:
            db.add(
                DoctorAvailability(
                    doctor_name=item.doctor_name.strip(),
                    speciality=item.speciality.strip(),
                    date=item.date,
                    start_time=start_time,
                    end_time=end_time,
                    status=status,
                )
            )
            inserted_count += 1

    db.commit()

    return SeedDoctorAvailabilityResponse(
        inserted_count=inserted_count,
        updated_count=updated_count,
        message=(
            f"Doctor availability saved. "
            f"Inserted: {inserted_count}, updated: {updated_count}."
        ),
    )


@app.get("/list_doctor_availability/", response_model=list[DoctorAvailabilityListItem])
def list_doctor_availability(
    date: dt.date | None = Query(default=None, description="Date to list all doctor slots for"),
    db: Session = Depends(get_db),
):
    list_date = date or dt.date.today()
    slots = db.execute(
        select(DoctorAvailability)
        .where(DoctorAvailability.date == list_date)
        .order_by(DoctorAvailability.doctor_name.asc(), DoctorAvailability.start_time.asc())
    ).scalars().all()

    return [
        DoctorAvailabilityListItem(
            id=slot.id,
            doctor_name=slot.doctor_name,
            speciality=slot.speciality,
            date=slot.date,
            start_time=_format_time(slot.start_time),
            end_time=_format_time(slot.end_time),
            status=slot.status,
        )
        for slot in slots
    ]


# -----------------------------------------------------------------------------
# Vapi tool endpoint 1: get_available_doctors
# -----------------------------------------------------------------------------
def _slot_summary(available_doctors: list[DoctorAvailabilityResponse]) -> str:
    parts = []
    for doctor in available_doctors:
        slot_times = ", ".join(slot.start_time for slot in doctor.available_slots)
        parts.append(f"{doctor.doctor_name} ({doctor.speciality}) at {slot_times}")
    return "; ".join(parts)


def _get_available_doctors(
    date: dt.date,
    db: Session,
    speciality: Optional[str] = None,
    doctor_name: Optional[str] = None,
    start_time: Optional[str] = None,
    reason: Optional[str] = None,
) -> GetAvailableDoctorsResponse:
    resolved_speciality = speciality or _resolve_speciality_from_reason(reason)

    query = select(DoctorAvailability).where(
        DoctorAvailability.date == date,
        func.lower(DoctorAvailability.status) == "available",
    )

    if resolved_speciality:
        query = query.where(
            func.lower(DoctorAvailability.speciality).contains(_normalize(resolved_speciality))
        )

    if doctor_name:
        query = query.where(func.lower(DoctorAvailability.doctor_name).contains(_normalize(doctor_name)))

    available_slots = db.execute(
        query.order_by(
            DoctorAvailability.doctor_name.asc(),
            DoctorAvailability.start_time.asc(),
        )
    ).scalars().all()

    doctors_map: dict[tuple[str, str], list[AvailableSlotResponse]] = {}

    for slot in available_slots:
        key = (slot.doctor_name, slot.speciality)
        doctors_map.setdefault(key, []).append(
            AvailableSlotResponse(
                start_time=_format_time(slot.start_time),
                end_time=_format_time(slot.end_time),
                status=slot.status,
            )
        )

    available_doctors = [
        DoctorAvailabilityResponse(
            doctor_name=doctor_name_value,
            speciality=speciality_value,
            available_slots=slots,
        )
        for (doctor_name_value, speciality_value), slots in doctors_map.items()
    ]

    reason_prefix = ""
    if reason and resolved_speciality:
        reason_prefix = f"For '{reason}', we recommend a {resolved_speciality}. "

    requested_time_formatted = None
    requested_time_available = None

    if start_time:
        requested_time_formatted = _format_time(_parse_time(start_time))
        matching_doctors = []
        for doctor in available_doctors:
            matching_slots = [
                slot for slot in doctor.available_slots if slot.start_time == requested_time_formatted
            ]
            if matching_slots:
                matching_doctors.append(
                    DoctorAvailabilityResponse(
                        doctor_name=doctor.doctor_name,
                        speciality=doctor.speciality,
                        available_slots=matching_slots,
                    )
                )

        requested_time_available = bool(matching_doctors)
        if matching_doctors:
            available_doctors = matching_doctors
            message = (
                f"{reason_prefix}{requested_time_formatted} is available on {date.isoformat()}: "
                f"{_slot_summary(available_doctors)}."
            )
        elif not available_doctors:
            message = f"{reason_prefix}No doctors are available on {date.isoformat()}."
        else:
            message = (
                f"{reason_prefix}{requested_time_formatted} is not available on {date.isoformat()}. "
                f"Other available slots: {_slot_summary(available_doctors)}."
            )
    elif not available_doctors:
        message = f"{reason_prefix}No doctors are available on {date.isoformat()}."
    else:
        message = (
            f"{reason_prefix}Available doctors on {date.isoformat()}: "
            f"{_slot_summary(available_doctors)}."
        )

    return GetAvailableDoctorsResponse(
        success=True,
        date=date,
        available_doctors=available_doctors,
        message=message,
        requested_time=requested_time_formatted,
        requested_time_available=requested_time_available,
        resolved_speciality=resolved_speciality,
        resolved_from_reason=reason,
    )


@app.post("/get_available_doctors/", response_model=GetAvailableDoctorsResponse)
def get_available_doctors_post(request: GetAvailableDoctorsRequest, db: Session = Depends(get_db)):
    return _get_available_doctors(
        date=request.date,
        db=db,
        speciality=request.speciality,
        doctor_name=request.doctor_name,
        start_time=request.start_time,
        reason=request.reason,
    )


@app.get("/get_available_doctors/", response_model=GetAvailableDoctorsResponse)
def get_available_doctors_get(
    date: dt.date = Query(..., description="Appointment date in YYYY-MM-DD format"),
    speciality: Optional[str] = Query(default=None),
    reason: Optional[str] = Query(default=None),
    doctor_name: Optional[str] = Query(default=None),
    start_time: Optional[str] = Query(default=None, description="Example: 10:00 AM"),
    db: Session = Depends(get_db),
):
    return _get_available_doctors(
        date=date,
        db=db,
        speciality=speciality,
        doctor_name=doctor_name,
        start_time=start_time,
        reason=reason,
    )


# -----------------------------------------------------------------------------
# Vapi tool endpoint 2: book_doctor_appointment
# -----------------------------------------------------------------------------
@app.post("/book_doctor_appointment/", response_model=BookDoctorAppointmentResponse)
def book_doctor_appointment(request: BookDoctorAppointmentRequest, db: Session = Depends(get_db)):
    selected_start_time = _parse_time(request.start_time)
    resolved_speciality = request.speciality or _resolve_speciality_from_reason(request.reason)

    slot_query = select(DoctorAvailability).where(
        DoctorAvailability.date == request.date,
        DoctorAvailability.start_time == selected_start_time,
        func.lower(DoctorAvailability.status) == "available",
    )

    if request.doctor_name:
        slot_query = slot_query.where(
            func.lower(DoctorAvailability.doctor_name) == _normalize(request.doctor_name)
        )
    elif resolved_speciality:
        slot_query = slot_query.where(
            func.lower(DoctorAvailability.speciality).contains(_normalize(resolved_speciality))
        )
    else:
        raise HTTPException(
            status_code=400,
            detail=(
                "Provide doctor_name, speciality, or a reason/symptom such as headache "
                "so the correct doctor can be selected."
            ),
        )

    selected_slot = db.execute(slot_query.order_by(DoctorAvailability.doctor_name.asc())).scalars().first()

    if not selected_slot:
        if resolved_speciality:
            detail_message = (
                f"No available {resolved_speciality} slot on {request.date.isoformat()} "
                f"at {request.start_time}."
            )
        elif request.doctor_name:
            detail_message = (
                f"No slot found for {request.doctor_name} on {request.date.isoformat()} "
                f"at {request.start_time}."
            )
        else:
            detail_message = (
                f"No available slot on {request.date.isoformat()} at {request.start_time}."
            )

        alternative_slots = db.execute(
            select(DoctorAvailability)
            .where(
                DoctorAvailability.date == request.date,
                func.lower(DoctorAvailability.status) == "available",
                *(
                    [func.lower(DoctorAvailability.speciality).contains(_normalize(resolved_speciality))]
                    if resolved_speciality
                    else []
                ),
            )
            .order_by(DoctorAvailability.start_time.asc())
        ).scalars().all()

        raise HTTPException(
            status_code=404,
            detail={
                "message": detail_message,
                "resolved_speciality": resolved_speciality,
                "available_slots": [
                    {
                        "doctor_name": slot.doctor_name,
                        "speciality": slot.speciality,
                        "start_time": _format_time(slot.start_time),
                        "end_time": _format_time(slot.end_time),
                    }
                    for slot in alternative_slots
                ],
            },
        )

    appointment_datetime = dt.datetime.combine(request.date, selected_slot.start_time)
    reason_text = request.reason or "Doctor appointment"

    new_appointment = Appointment(
        patient_name=request.patient_name.strip(),
        phone_number=request.phone_number.strip() if request.phone_number else None,
        reason=reason_text,
        doctor_name=selected_slot.doctor_name,
        speciality=selected_slot.speciality,
        start_time=appointment_datetime,
    )

    db.add(new_appointment)
    db.flush()

    selected_slot.status = "booked"
    selected_slot.appointment_id = new_appointment.id

    db.commit()
    db.refresh(new_appointment)

    response_obj = _appointment_to_response(new_appointment)
    reason_note = ""
    if request.reason and resolved_speciality:
        reason_note = f" for {request.reason} with a {resolved_speciality}"

    message = (
        f"Appointment booked successfully with {selected_slot.doctor_name}{reason_note} "
        f"on {request.date.strftime('%B %d, %Y')} at {_format_time(selected_slot.start_time)}."
    )

    return BookDoctorAppointmentResponse(
        success=True,
        message=message,
        appointment=response_obj,
    )


if __name__ == "__main__":
    uvicorn.run("backend:app", host="127.0.0.1", port=4444, reload=True)

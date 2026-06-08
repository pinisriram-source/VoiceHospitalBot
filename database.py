import datetime as dt
import os

from sqlalchemy import Boolean, Column, Date, Integer, String, DateTime, Time, create_engine
from sqlalchemy.orm import Session, declarative_base, sessionmaker

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./appointments_db.db")
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()


class Appointment(Base):
    __tablename__ = "appointments"

    id = Column(Integer, primary_key=True, index=True)
    patient_name = Column(String, index=True)
    phone_number = Column(String, nullable=True, index=True)
    reason = Column(String, nullable=True)
    doctor_name = Column(String, nullable=True, index=True)
    speciality = Column(String, nullable=True, index=True)
    start_time = Column(DateTime, index=True)
    cancelled = Column(Boolean, default=False)
    created_at = Column(DateTime, default=dt.datetime.now)


class DoctorAvailability(Base):
    __tablename__ = "doctor_availability"

    id = Column(Integer, primary_key=True, index=True)
    doctor_name = Column(String, nullable=False, index=True)
    speciality = Column(String, nullable=False, index=True)
    date = Column(Date, nullable=False, index=True)
    start_time = Column(Time, nullable=False)
    end_time = Column(Time, nullable=False)
    status = Column(String, nullable=False, default="available", index=True)  # available / booked
    appointment_id = Column(Integer, nullable=True, index=True)
    created_at = Column(DateTime, default=dt.datetime.now)


def init_db() -> None:
    Base.metadata.create_all(bind=engine)


def is_sqlite() -> bool:
    return engine.url.get_backend_name() == "sqlite"


def get_db():
    db: Session = SessionLocal()
    try:
        yield db
    finally:
        db.close()


init_db()

import streamlit as st
import datetime as dt
import pandas as pd
import requests

st.set_page_config(page_title="ABC Hospital Appointment Portal", layout="wide")

st.title("ABC Hospital Booking Appointment Portal")
st.caption("Manual testing UI for Vapi FastAPI appointment and doctor availability endpoints.")

base_url = st.text_input("Enter the backend base URL", value="http://127.0.0.1:4444").rstrip("/")


def show_http_error(resp: requests.Response, default_message: str) -> None:
    """Display FastAPI error response clearly in Streamlit."""
    try:
        detail = resp.json().get("detail", resp.text)
        if isinstance(detail, dict):
            st.error(detail.get("message", default_message))
            available_slots = detail.get("available_slots")
            if available_slots:
                slot_lines = [
                    f"- {slot.get('start_time')} to {slot.get('end_time')}"
                    for slot in available_slots
                ]
                st.info("Other available slots for this doctor:\n" + "\n".join(slot_lines))
            elif "available_slots" in detail:
                st.warning("No other available slots for this doctor on that date.")
        else:
            st.error(detail)
    except ValueError:
        st.error(resp.text or default_message)


def post_json(endpoint: str, payload: dict, timeout: int = 10) -> requests.Response:
    return requests.post(f"{base_url}{endpoint}", json=payload, timeout=timeout)


def get_json(endpoint: str, params: dict | None = None, timeout: int = 10) -> requests.Response:
    return requests.get(f"{base_url}{endpoint}", params=params, timeout=timeout)


def load_doctor_slots(view_date: dt.date) -> list[dict] | None:
    try:
        resp = get_json("/list_doctor_availability/", params={"date": view_date.isoformat()})
        if resp.ok:
            return resp.json()
    except requests.RequestException:
        pass
    return None


# -----------------------------------------------------------------------------
# Existing basic appointment scheduling
# -----------------------------------------------------------------------------
st.header("1. Schedule General Appointment")

with st.form("schedule_general_appointment_form"):
    patient_name = st.text_input("Patient name", key="general_patient_name")
    phone_number = st.text_input("Phone number", key="general_phone_number")
    reason = st.text_input("Reason", key="general_reason")
    start_date = st.date_input(
        "Date",
        value=dt.date.today() + dt.timedelta(days=1),
        key="general_start_date",
    )
    start_time = st.time_input("Time", value=dt.time(9, 0), key="general_start_time")

    submitted = st.form_submit_button("Schedule General Appointment")

if submitted:
    start_dt = dt.datetime.combine(start_date, start_time)

    payload = {
        "patient_name": patient_name.strip(),
        "phone_number": phone_number.strip() or None,
        "reason": reason.strip() or None,
        "start_time": start_dt.isoformat(),
    }

    try:
        resp = post_json("/schedule_appointment/", payload)
        if resp.ok:
            st.success("Scheduled successfully.")
            st.json(resp.json())
        else:
            show_http_error(resp, "Schedule failed.")
    except requests.RequestException as exc:
        st.error(f"Schedule failed: {exc}")

st.divider()


# -----------------------------------------------------------------------------
# Seed / ingest doctor availability data
# -----------------------------------------------------------------------------
st.header("2. Add / Ingest Doctor Availability Slots")

st.info(
    "Use this section to add doctor availability rows into the doctor_availability table. "
    "This is useful for testing Vapi tool calls manually."
)

with st.form("seed_single_doctor_availability_form"):
    col1, col2 = st.columns(2)
    with col1:
        seed_doctor_name = st.text_input("Doctor name", value="Dr. Ramesh", key="seed_doctor_name")
        seed_speciality = st.text_input("Speciality", value="Cardiologist", key="seed_speciality")
        seed_date = st.date_input("Availability date", value=dt.date(2026, 6, 6), key="seed_date")
    with col2:
        seed_start_time = st.time_input("Start time", value=dt.time(10, 0), key="seed_start_time")
        seed_end_time = st.time_input("End time", value=dt.time(10, 30), key="seed_end_time")
        seed_status = st.selectbox("Status", options=["available", "booked"], key="seed_status")

    seed_submitted = st.form_submit_button("Save Doctor Availability Slot")

if seed_submitted:
    payload = {
        "slots": [
            {
                "doctor_name": seed_doctor_name.strip(),
                "speciality": seed_speciality.strip(),
                "date": seed_date.isoformat(),
                "start_time": seed_start_time.strftime("%I:%M %p"),
                "end_time": seed_end_time.strftime("%I:%M %p"),
                "status": seed_status,
            }
        ]
    }

    try:
        resp = post_json("/seed_doctor_availability/", payload)
        if resp.ok:
            data = resp.json()
            st.success(data.get("message", "Doctor availability saved."))
            st.session_state.doctor_slots = load_doctor_slots(seed_date)
            st.session_state.doctor_slots_date = seed_date
        else:
            show_http_error(resp, "Doctor availability save failed.")
    except requests.RequestException as exc:
        st.error(f"Doctor availability save failed: {exc}")

if st.button("Insert Sample Slots: Dr. Ramesh and Dr. Priya"):
    payload = {
        "slots": [
            {
                "doctor_name": "Dr. Ramesh",
                "speciality": "Cardiologist",
                "date": "2026-06-06",
                "start_time": "10:00 AM",
                "end_time": "10:30 AM",
                "status": "available",
            },
            {
                "doctor_name": "Dr. Ramesh",
                "speciality": "Cardiologist",
                "date": "2026-06-06",
                "start_time": "10:30 AM",
                "end_time": "11:00 AM",
                "status": "booked",
            },
            {
                "doctor_name": "Dr. Ramesh",
                "speciality": "Cardiologist",
                "date": "2026-06-06",
                "start_time": "11:00 AM",
                "end_time": "11:30 AM",
                "status": "available",
            },
            {
                "doctor_name": "Dr. Ramesh",
                "speciality": "Cardiologist",
                "date": "2026-06-06",
                "start_time": "11:30 AM",
                "end_time": "12:00 PM",
                "status": "available",
            },
            {
                "doctor_name": "Dr. Ramesh",
                "speciality": "Cardiologist",
                "date": "2026-06-06",
                "start_time": "12:00 PM",
                "end_time": "12:30 PM",
                "status": "available",
            },
            {
                "doctor_name": "Dr. Ramesh",
                "speciality": "Cardiologist",
                "date": "2026-06-06",
                "start_time": "12:30 PM",
                "end_time": "01:00 PM",
                "status": "available",
            },
            {
                "doctor_name": "Dr. Priya",
                "speciality": "Dentist",
                "date": "2026-06-06",
                "start_time": "11:00 AM",
                "end_time": "11:30 AM",
                "status": "available",
            },
            {
                "doctor_name": "Dr. Priya",
                "speciality": "Dentist",
                "date": "2026-06-06",
                "start_time": "11:30 AM",
                "end_time": "12:00 PM",
                "status": "available",
            },
            {
                "doctor_name": "Dr. Priya",
                "speciality": "Dentist",
                "date": "2026-06-06",
                "start_time": "12:00 PM",
                "end_time": "12:30 PM",
                "status": "available",
            },
            {
                "doctor_name": "Dr. Priya",
                "speciality": "Dentist",
                "date": "2026-06-06",
                "start_time": "12:30 PM",
                "end_time": "01:00 PM",
                "status": "available",
            },
            {
                "doctor_name": "Dr. Mehta",
                "speciality": "Neurologist",
                "date": "2026-06-06",
                "start_time": "10:00 AM",
                "end_time": "10:30 AM",
                "status": "available",
            },
            {
                "doctor_name": "Dr. Mehta",
                "speciality": "Neurologist",
                "date": "2026-06-06",
                "start_time": "02:00 PM",
                "end_time": "02:30 PM",
                "status": "available",
            },
        ]
    }

    try:
        resp = post_json("/seed_doctor_availability/", payload)
        if resp.ok:
            data = resp.json()
            sample_date = dt.date(2026, 6, 6)
            st.success(
                data.get("message", "Sample doctor availability inserted/updated.")
            )
            st.session_state.doctor_slots = load_doctor_slots(sample_date)
            st.session_state.doctor_slots_date = sample_date
        else:
            show_http_error(resp, "Sample slot insert failed.")
    except requests.RequestException as exc:
        st.error(f"Sample slot insert failed: {exc}")

st.subheader("All Saved Doctor Slots")
slots_view_date = st.date_input(
    "View slots for date",
    value=st.session_state.get("doctor_slots_date", dt.date(2026, 6, 6)),
    key="slots_view_date",
)
if st.button("Refresh Slot List"):
    st.session_state.doctor_slots = load_doctor_slots(slots_view_date)
    st.session_state.doctor_slots_date = slots_view_date

if st.session_state.get("doctor_slots_date") != slots_view_date:
    st.session_state.doctor_slots = load_doctor_slots(slots_view_date)
    st.session_state.doctor_slots_date = slots_view_date

doctor_slots = st.session_state.get("doctor_slots")
if doctor_slots is None:
    doctor_slots = load_doctor_slots(slots_view_date)
    st.session_state.doctor_slots = doctor_slots
    st.session_state.doctor_slots_date = slots_view_date

if doctor_slots:
    st.dataframe(pd.DataFrame(doctor_slots), hide_index=True, use_container_width=True)
else:
    st.info(f"No doctor slots saved for {slots_view_date.isoformat()}.")

st.divider()


# -----------------------------------------------------------------------------
# Vapi tool equivalent: get_available_doctors
# -----------------------------------------------------------------------------
st.header("3. Check Available Doctors")
st.caption(
    "This section calls POST /get_available_doctors/ with the same fields configured in Vapi. "
    "Leave Speciality and Doctor name empty to see all available doctors, including Dr. Priya (Dentist)."
)

with st.form("get_available_doctors_form"):
    col1, col2, col3 = st.columns(3)
    with col1:
        availability_date = st.date_input(
            "Date",
            value=dt.date(2026, 6, 6),
            key="availability_date",
        )
    with col2:
        availability_speciality = st.text_input(
            "Speciality (optional)",
            value="",
            placeholder="Example: Cardiologist",
            key="availability_speciality",
        )
    with col3:
        availability_doctor_name = st.text_input(
            "Doctor name (optional)",
            value="",
            placeholder="Example: Dr. Ramesh",
            key="availability_doctor_name",
        )

    availability_submitted = st.form_submit_button("Get Available Doctors")

if availability_submitted:
    payload = {
        "date": availability_date.isoformat(),
        "speciality": availability_speciality.strip() or None,
        "doctor_name": availability_doctor_name.strip() or None,
    }

    try:
        resp = post_json("/get_available_doctors/", payload)
        if resp.ok:
            data = resp.json()
            st.session_state.available_doctors_response = data
            st.success(data.get("message", "Available doctors loaded."))

            rows = []
            for doctor in data.get("available_doctors", []):
                for slot in doctor.get("available_slots", []):
                    rows.append(
                        {
                            "doctor_name": doctor.get("doctor_name"),
                            "speciality": doctor.get("speciality"),
                            "date": data.get("date"),
                            "start_time": slot.get("start_time"),
                            "end_time": slot.get("end_time"),
                            "status": slot.get("status"),
                        }
                    )

            if rows:
                st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)
            else:
                st.info("No available doctors found.")
        else:
            st.session_state.available_doctors_response = None
            show_http_error(resp, "Could not load available doctors.")
    except requests.RequestException as exc:
        st.session_state.available_doctors_response = None
        st.error(f"Could not load available doctors: {exc}")

available_response = st.session_state.get("available_doctors_response")
if available_response and available_response.get("available_doctors"):
    st.subheader("Available Doctor Slot Summary")
    rows = []
    for doctor in available_response.get("available_doctors", []):
        for slot in doctor.get("available_slots", []):
            rows.append(
                {
                    "doctor_name": doctor.get("doctor_name"),
                    "speciality": doctor.get("speciality"),
                    "date": available_response.get("date"),
                    "start_time": slot.get("start_time"),
                    "end_time": slot.get("end_time"),
                    "status": slot.get("status"),
                }
            )
    st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)

st.divider()


# -----------------------------------------------------------------------------
# Vapi tool equivalent: book_doctor_appointment
# -----------------------------------------------------------------------------
st.header("4. Book Doctor Appointment")
st.caption(
    "Calls POST /book_doctor_appointment/. Leave doctor name empty to auto-pick the right doctor "
    "from the reason, for example headache -> Neurologist."
)

with st.form("book_doctor_appointment_form"):
    col1, col2 = st.columns(2)
    with col1:
        book_patient_name = st.text_input("Patient name", key="book_patient_name")
        book_phone_number = st.text_input("Phone number", key="book_phone_number")
        book_reason = st.text_input("Reason / symptoms", value="headache", key="book_reason")
        book_date = st.date_input("Appointment date", value=dt.date(2026, 6, 6), key="book_date")
    with col2:
        book_doctor_name = st.text_input(
            "Doctor name (optional)",
            value="",
            help="Leave empty to auto-select from reason/symptoms.",
            key="book_doctor_name",
        )
        book_speciality = st.text_input("Speciality (optional)", value="", key="book_speciality")
        book_start_time = st.text_input(
            "Start time",
            value="10:00 AM",
            help="Use the exact available slot time, for example 10:00 AM.",
            key="book_start_time",
        )

    book_submitted = st.form_submit_button("Book Doctor Appointment")

if book_submitted:
    payload = {
        "patient_name": book_patient_name.strip(),
        "phone_number": book_phone_number.strip() or None,
        "reason": book_reason.strip() or None,
        "doctor_name": book_doctor_name.strip() or None,
        "speciality": book_speciality.strip() or None,
        "date": book_date.isoformat(),
        "start_time": book_start_time.strip(),
    }

    try:
        resp = post_json("/book_doctor_appointment/", payload)
        if resp.ok:
            data = resp.json()
            st.success(data.get("message", "Doctor appointment booked successfully."))
            st.session_state.appointments = None
            st.session_state.available_doctors_response = None
            if st.session_state.get("doctor_slots_date") == book_date:
                st.session_state.doctor_slots = load_doctor_slots(book_date)
        else:
            show_http_error(resp, "Doctor appointment booking failed.")
    except requests.RequestException as exc:
        st.error(f"Doctor appointment booking failed: {exc}")

st.divider()


# -----------------------------------------------------------------------------
# Existing cancel appointment
# -----------------------------------------------------------------------------
st.header("5. Cancel Appointment")

if cancel_msg := st.session_state.pop("cancel_message", None):
    st.success(cancel_msg)

with st.form("cancel_appointment_form"):
    cancel_name = st.text_input("Patient name to cancel", key="cancel_name")
    cancel_date = st.date_input("Date to cancel", key="cancel_date", value=dt.date.today())
    cancel_submitted = st.form_submit_button("Cancel Appointments")

if cancel_submitted:
    payload = {
        "patient_name": cancel_name.strip(),
        "date": cancel_date.isoformat(),
    }

    try:
        resp = post_json("/cancel_appointment/", payload)
        if resp.ok:
            data = resp.json() if resp.content else {}
            count = data.get("canceled_count", 0)
            st.session_state.cancel_message = (
                f"Successfully canceled {count} appointment(s) for "
                f"{cancel_name.strip()} on {cancel_date.isoformat()}."
            )
            st.session_state.appointments = None
            st.rerun()
        else:
            show_http_error(resp, "Cancel failed.")
    except requests.RequestException as exc:
        st.error(f"Cancel failed: {exc}")

st.divider()


# -----------------------------------------------------------------------------
# Existing list appointments
# -----------------------------------------------------------------------------
st.header("6. List Scheduled Appointments")

appointments_date = st.date_input(
    "Date to check appointments",
    key="check_appointment_date",
    value=dt.date.today(),
)

if st.button("Check Appointments"):
    try:
        params = {"date": appointments_date.isoformat()}
        resp = get_json("/list_appointments/", params=params)
        if resp.ok:
            st.session_state.appointments = resp.json()
        else:
            st.session_state.appointments = None
            show_http_error(resp, "Could not load appointments.")
    except requests.RequestException as exc:
        st.session_state.appointments = None
        st.warning(f"Could not load appointments: {exc}")

appointments = st.session_state.get("appointments")
if appointments is not None:
    if appointments:
        st.dataframe(pd.DataFrame(appointments), hide_index=True, use_container_width=True)
    else:
        st.info(f"No appointments on {appointments_date.isoformat()}.")

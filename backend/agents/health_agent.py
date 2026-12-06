"""
health_agent.py - Health Appointments Agent (clinic ki receptionist).

GP consultation, lab test at home, physiotherapy, dental check-up.
Kaam ka tareeqa booking_base.py mein hai. Yeh agent medical mashwara nahi deta,
sirf appointment book karta hai.
"""
from backend.agents import booking_base

SERVICES = ("Health appointments (GP Consultation, Lab Test at Home, Physiotherapy Session, Dental Check-up). "
            "You book appointments only; you never give medical advice or diagnosis. For emergencies tell the "
            "user to call 1122 or go to the nearest hospital")


def health_agent(state: dict) -> dict:
    return booking_base.run("Health Agent", "Health Appointments Agent", SERVICES, state)

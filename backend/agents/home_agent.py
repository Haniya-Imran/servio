"""
home_agent.py - Home Services Agent (mistri bulane wala bhai).

AC repair, electrician, plumber, deep cleaning, carpenter, pest control
aur ghar par tutors. Kaam ka tareeqa booking_base.py mein hai.
"""
from backend.agents import booking_base

SERVICES = ("Home Services (AC Repair, Electrician, Plumber, Deep Cleaning, Carpenter, Pest Control) "
            "and home Education (Home Tutor (Math), Quran Tutor, Coding Class)")


def home_agent(state: dict) -> dict:
    return booking_base.run("Home Services Agent", "Home Services Agent", SERVICES, state)

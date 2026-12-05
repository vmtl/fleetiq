"""Stable navigation contract: all legacy analytical panels remain accessible."""
from collections import Counter
import streamlit as st

SECTIONS = {
    "Executive Overview": (),
    "Vehicle Intelligence": ("Compare vehicles","Failure Hotspots","Problem categories",
        "Component deep dive","Problem Intelligence","Reported incidents","Complaint records",
        "Sales data","Vehicle report"),
    "Maintenance Intelligence": ("Maintenance timing","Repair costs","Safety recalls"),
    "Ownership Economics": ("Ownership economics",),
    "Fleet Operations": ("Fleet workspace",),
    "Data Engineering Explorer": (),
    "About & Methodology": (),
}

def expected_labels():
    return [*SECTIONS,*(panel for panels in SECTIONS.values() for panel in panels)]

def create_navigation():
    outer=dict(zip(SECTIONS,st.tabs(list(SECTIONS))))
    inner={}
    for section,panels in SECTIONS.items():
        if panels:
            with outer[section]:
                inner.update(zip(panels,st.tabs(list(panels))))
    return outer,inner

def assert_navigation(app):
    labels=[tab.label for tab in app.tabs]
    assert Counter(labels)==Counter(expected_labels()), labels

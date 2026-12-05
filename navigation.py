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
    """Render only the selected workstream and panel; no eager hidden tabs."""
    st.sidebar.header("Workspace navigation")
    section=st.sidebar.radio("Section",list(SECTIONS),key="nav_section")
    panels=SECTIONS[section]
    panel=st.sidebar.radio("Feature",panels,key="nav_panel_"+section) if panels else section
    return panel

def assert_navigation(app):
    section=app.sidebar.radio(key="nav_section")
    assert list(section.options)==list(SECTIONS), section.options
    assert not app.exception, app.exception

def visit(app,section,panel=None):
    app.sidebar.radio(key="nav_section").set_value(section).run()
    assert not app.exception, app.exception
    if SECTIONS[section]:
        control=app.sidebar.radio(key="nav_panel_"+section)
        assert list(control.options)==list(SECTIONS[section])
        if panel is not None:
            control.set_value(panel).run()
            assert not app.exception, app.exception
    return app

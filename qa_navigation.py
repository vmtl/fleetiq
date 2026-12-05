"""Exercise every route on the actual development app and record measured rerun wall time."""
import json,os
from time import perf_counter
from pathlib import Path
from streamlit.testing.v1 import AppTest
from navigation import SECTIONS,assert_navigation,visit

def run():
    records=[]
    for backend in ("strict","csv"):
        os.environ["FLEETIQ_BACKEND"]=backend
        t=perf_counter()
        app=AppTest.from_file("app.py",default_timeout=180).run()
        records.append({"backend":backend,"route":"Executive Overview","seconds":perf_counter()-t})
        assert_navigation(app)
        assert any(("Analytical backend: DuckDB" if backend=="strict" else "Analytical backend: CSV fallback") in c.value for c in app.caption)
        assert not any(r.key=="eng_section" for r in app.radio)
        for section,panels in SECTIONS.items():
            if section=="Executive Overview": continue
            for panel in panels or (None,):
                t=perf_counter()
                visit(app,section,panel)
                records.append({"backend":backend,"route":panel or section,"seconds":perf_counter()-t})
                assert not app.exception,app.exception
        app.sidebar.multiselect(key="filter_classes").set_value([]).run()
        visit(app,"Fleet Operations","Fleet workspace")
        assert any("Fleet Workspace" in x.value for x in app.markdown)
        visit(app,"Data Engineering Explorer")
        assert any(r.key=="eng_section" for r in app.radio)
        visit(app,"Vehicle Intelligence","Component deep dive")
        assert any("No complaint records match" in i.value for i in app.info)
        visit(app,"Ownership Economics","Ownership economics")
        assert not app.exception
    Path("/tmp/fleetiq-navigation-profile.json").write_text(json.dumps(records,indent=2))
    print(json.dumps(records,indent=2))
if __name__=="__main__":
    run()

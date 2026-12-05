"""Small human-readable annotation seed; not representative or independently reviewed."""
from pathlib import Path
import json
import pandas as pd
from analyze_complaints import classify_issues

def evaluate(data_dir):
    p=Path(data_dir)
    labels=pd.read_csv(p/"narrative_evaluation.csv",dtype={"odi_number":str}).fillna("")
    narratives=pd.read_csv(p/"problem_analysis.csv",dtype={"odi_number":str})
    joined=labels.merge(narratives[["odi_number","description"]],on="odi_number",validate="one_to_one")
    if len(joined)!=len(labels):
        raise ValueError("Evaluation cohort missing; pinned sample must be reviewed")
    rows=[]
    for r in joined.itertuples():
        predicted,_,specific=classify_issues(r.description)
        rows.append({"odi_number":r.odi_number,"expected_specific":bool(r.expected_specific),
                     "predicted_specific":specific,"expected_issue":r.expected_issue,
                     "expected_issue_found":r.expected_issue in predicted if r.expected_issue else None,
                     "predicted_issues":predicted})
    tp=sum(r["expected_specific"] and r["predicted_specific"] for r in rows)
    fp=sum(not r["expected_specific"] and r["predicted_specific"] for r in rows)
    fn=sum(r["expected_specific"] and not r["predicted_specific"] for r in rows)
    tn=len(rows)-tp-fp-fn
    return {"sample_size":len(rows),"tp":tp,"fp":fp,"fn":fn,"tn":tn,
            "precision":tp/(tp+fp) if tp+fp else None,"recall":tp/(tp+fn) if tp+fn else None,
            "scope":"Convenience sample, assistant-annotated, not a held-out benchmark","rows":rows}

if __name__=="__main__":
    print(json.dumps(evaluate(Path(__file__).resolve().parent/"data"),indent=2))

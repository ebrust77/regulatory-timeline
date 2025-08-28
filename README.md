# Regulatory Timeline Generator (IND → BLA)

A simple Streamlit app that drafts a strawman IND→BLA CMC timeline with core activities and interdependencies by modality and phase. 
Use it to quickly visualize an approximate plan and export the schedule.

## Features
- Start date picker (project kickoff or Pre-IND start)
- Modality templates (mAb, Autologous Cell Therapy, Allogeneic Cell Therapy, AAV Gene Therapy, mRNA/LNP, Small Molecule)
- Phase- and activity-level interdependencies
- Adjustable duration multiplier (compress/expand)
- Optional bridging/comparability scenario insertion
- Pretty Plotly Gantt (no overlapping text on bars; clean typography)
- Export schedule to CSV or Excel
- Download as a ready-to-use ZIP repo

## Quickstart
```bash
pip install -r requirements.txt
streamlit run app.py
```

## Notes
- All timelines are **strawman** estimates intended for planning discussions. 
- Durations and dependencies are **illustrative** only; update in-app or edit `timeline_engine.py` for your program.
- Defaults assume US submission path. EU/ROW not included by default.

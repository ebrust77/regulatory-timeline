# app.py
import streamlit as st
import pandas as pd
import plotly.express as px
from datetime import date
from dateutil.relativedelta import relativedelta
from timeline_engine import modality_templates, schedule, insert_comparability_bridge, PHASE_ORDER

st.set_page_config(page_title="Regulatory Timeline Generator (IND → BLA)", layout="wide")

# ---- Sidebar Controls ----
st.sidebar.title("⚙️ Controls")
modality = st.sidebar.selectbox(
    "Modality",
    ["mAb","Autologous Cell Therapy","Allogeneic Cell Therapy","AAV Gene Therapy","mRNA/LNP","Small Molecule"],
    index=0
)

start_date = st.sidebar.date_input("Project Start Date", value=date.today())
mult = st.sidebar.slider("Duration Multiplier", 0.5, 1.5, 1.0, 0.05, help="Compress/expand all durations.")
add_bridge = st.sidebar.checkbox("Insert Comparability/Bridging Scenario", value=False, help="Adds a comparability task (pushes downstream).")
bridge_anchor = st.sidebar.selectbox("Bridge anchor (task to follow)", ["ppq_proto","lock","scaleup","pc","p1_mfg"], index=0, help="Where to insert the bridge (depends on template).")
bridge_weeks = st.sidebar.slider("Bridge duration (weeks)", 4, 24, 8, 1)

st.sidebar.markdown("---")
st.sidebar.caption("All timelines are strawman estimates for planning discussions only. Update durations and dependencies to match your program.")

# ---- Data / Schedule ----
acts = modality_templates(modality)
df = schedule(acts, pd.Timestamp(start_date), duration_multiplier=mult)
if add_bridge:
    df = insert_comparability_bridge(df, anchor_activity_id=bridge_anchor, extra_weeks=int(bridge_weeks))

# Derived metrics
total_duration_days = (df["Finish"].max() - df["Start"].min()).days
total_months = round(total_duration_days/30.4, 1)
ind_row = df[df["ID"]=="indsub"]
bla_row = df[df["ID"].str.contains("blasub")]
ind_date = ind_row.iloc[0]["Finish"].date() if not ind_row.empty else None
bla_date = bla_row.iloc[0]["Finish"].date() if not bla_row.empty else None

# ---- Header ----
st.markdown("<h2 style='margin-bottom:0'>Regulatory Timeline Generator</h2>", unsafe_allow_html=True)
st.caption("Strawman CMC timeline from IND to BLA with modality-specific activities & dependencies.")

# ---- KPIs ----
k1, k2, k3 = st.columns(3)
k1.metric("Total Duration (months)", f"{total_months}")
k2.metric("IND Submission (est.)", f"{ind_date}" if ind_date else "—")
k3.metric("BLA Submission (est.)", f"{bla_date}" if bla_date else "—")

st.markdown("### Timeline")

# ---- Gantt Plot ----
plot_df = df.copy()
# Keep clean aesthetics: no text labels on bars to avoid crowding/overlap. Hover shows details.
fig = px.timeline(
    plot_df,
    x_start="Start",
    x_end="Finish",
    y="Activity",
    color="Phase",
    category_orders={"Phase": list(PHASE_ORDER)},
)
fig.update_yaxes(autorange="reversed")
fig.update_layout(
    height=max(600, 25*len(plot_df)),
    margin=dict(l=10, r=10, t=30, b=10),
    legend_title_text="Phase",
)
# Hide bar text to prevent overlapping font clutter
fig.update_traces(text=None)

st.plotly_chart(fig, use_container_width=True)

# ---- Table & Downloads ----
st.markdown("### Schedule Table")
show_cols = ["Activity","Phase","Start","Finish","Duration_weeks","Dependencies","ID"]
st.dataframe(plot_df[show_cols], use_container_width=True, hide_index=True)

st.markdown("### Export")
csv = plot_df.to_csv(index=False).encode("utf-8")
st.download_button("Download CSV", data=csv, file_name=f"regulatory_timeline_{modality.replace(' ','_')}.csv", mime="text/csv")

# Excel
from io import BytesIO
bio = BytesIO()
with pd.ExcelWriter(bio, engine="openpyxl") as writer:
    plot_df.to_excel(writer, index=False, sheet_name="Timeline")
    # Add a simple assumptions sheet
    assumptions = pd.DataFrame({
        "Assumption": [
            "Durations are strawman and phase-appropriate.",
            "Dependencies enforce earliest-start scheduling.",
            "PPQ and BLA authoring occur after process lock & method validation.",
            "Stability durations represent time-on-study windows (overlap allowed).",
            "Bridge scenario adds a comparability package and pushes downstream tasks."
        ]
    })
    assumptions.to_excel(writer, index=False, sheet_name="Assumptions")
bio.seek(0)
st.download_button("Download Excel", data=bio.getvalue(), file_name=f"regulatory_timeline_{modality.replace(' ','_')}.xlsx", mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

# ---- Assumptions & Interdependencies ----
with st.expander("View Key Assumptions & Interdependencies"):
    st.markdown("""
- **Strawman durations** are generic and intended for planning discussions only.
- **Dependencies** drive earliest-start scheduling; independent tasks may run in parallel.
- **Phase gating:** Process Lock precedes Method Validation; PPQ requires MV + Tech Transfer readiness.
- **IND** depends on method development/qualification and tox material; **BLA** requires PPQ lots, MV completion, and registration stability.
- **Bridge/comparability** (optional) can be inserted after a chosen anchor to reflect a process or site change.
- **Modality nuances:** Templates approximate typical CMC pathways for mAb, cell therapy (auto/allo), AAV gene therapy, mRNA/LNP, and small molecule.
- **Facilities/PAI readiness** progress in parallel post-tech transfer.
""")

st.caption("© 2025 – MIT License")

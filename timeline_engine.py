# timeline_engine.py
from dataclasses import dataclass, field
from typing import List, Dict, Optional, Tuple
import pandas as pd
from dateutil.relativedelta import relativedelta
from collections import defaultdict, deque

@dataclass
class Activity:
    id: str
    name: str
    phase: str
    duration_wks: int
    deps: List[str] = field(default_factory=list)

PHASE_ORDER = [
    "Pre-IND",
    "IND",
    "Phase 1",
    "Phase 2",
    "Phase 3",
    "BLA"
]

def _weeks(n: int):
    return pd.Timedelta(weeks=n)

def topological_sort(nodes: Dict[str, Activity]) -> List[str]:
    indeg = defaultdict(int)
    graph = defaultdict(list)
    for aid, act in nodes.items():
        for d in act.deps:
            graph[d].append(aid)
            indeg[aid] += 1
        if aid not in indeg:
            indeg[aid] = indeg[aid]  # ensure key exists

    q = deque([k for k,v in indeg.items() if v == 0])
    order = []
    while q:
        u = q.popleft()
        order.append(u)
        for v in graph[u]:
            indeg[v] -= 1
            if indeg[v] == 0:
                q.append(v)
    if len(order) != len(nodes):
        # cycle guard: fall back to insertion order
        return list(nodes.keys())
    return order

def schedule(activities: List[Activity], start_date, duration_multiplier: float = 1.0) -> pd.DataFrame:
    """Compute earliest-start schedule from dependencies with given start_date."""
    # map id -> Activity
    acts = {a.id: a for a in activities}
    order = topological_sort(acts)

    start_map = {}
    finish_map = {}
    for aid in order:
        act = acts[aid]
        if act.deps:
            est = max(finish_map[d] for d in act.deps)
        else:
            est = pd.Timestamp(start_date)
        dur = _weeks(max(1, int(round(act.duration_wks * duration_multiplier))))
        start_map[aid] = est
        finish_map[aid] = est + dur

    rows = []
    for aid in order:
        a = acts[aid]
        rows.append({
            "ID": a.id,
            "Activity": a.name,
            "Phase": a.phase,
            "Start": start_map[aid],
            "Finish": finish_map[aid],
            "Duration_weeks": int(round(a.duration_wks * duration_multiplier)),
            "Dependencies": ", ".join(a.deps)
        })
    df = pd.DataFrame(rows).sort_values(["Start","Finish"]).reset_index(drop=True)
    # order phases
    df["Phase"] = pd.Categorical(df["Phase"], categories=PHASE_ORDER, ordered=True)
    df = df.sort_values(["Start", "Phase"]).reset_index(drop=True)
    return df

def insert_comparability_bridge(df: pd.DataFrame, anchor_activity_id: str, extra_weeks: int = 8) -> pd.DataFrame:
    """Insert a comparability bridge task that depends on anchor_activity_id and pushes subsequent tasks."""
    # create new task ID
    bridge_id = "cmp_bridge"
    if bridge_id in df["ID"].values:
        return df  # already inserted
    # Find anchor end
    anchor = df[df["ID"] == anchor_activity_id]
    if anchor.empty:
        return df
    anchor_finish = anchor.iloc[0]["Finish"]

    bridge = {
        "ID": bridge_id,
        "Activity": "Comparability Package & Bridging Data",
        "Phase": "Phase 3",
        "Start": anchor_finish,
        "Finish": anchor_finish + pd.Timedelta(weeks=extra_weeks),
        "Duration_weeks": extra_weeks,
        "Dependencies": anchor_activity_id
    }
    # Insert and then push downstream tasks that depend (directly or indirectly) on anchor
    # For simplicity, push anything starting after anchor_finish by extra_weeks
    after_mask = df["Start"] >= anchor_finish
    df.loc[after_mask, "Start"] = df.loc[after_mask, "Start"] + pd.Timedelta(weeks=extra_weeks)
    df.loc[after_mask, "Finish"] = df.loc[after_mask, "Finish"] + pd.Timedelta(weeks=extra_weeks)
    df2 = pd.concat([df, pd.DataFrame([bridge])], ignore_index=True)
    df2["Phase"] = pd.Categorical(df2["Phase"], categories=PHASE_ORDER, ordered=True)
    return df2.sort_values(["Start","Phase","Finish"]).reset_index(drop=True)

def modality_templates(modality: str) -> List[Activity]:
    """Return a list of Activity objects for the selected modality."""
    base = modality.lower().strip()

    if base in ("mab", "monoclonal antibody", "monoclonal antibodies"):
        return _mab_template()
    if base in ("autologous cell therapy", "autologous", "cell therapy (autologous)"):
        return _autologous_cell_template()
    if base in ("allogeneic cell therapy", "allogeneic", "cell therapy (allogeneic)"):
        return _allogeneic_cell_template()
    if base in ("aav gene therapy", "aav", "gene therapy (aav)"):
        return _aav_template()
    if base in ("mrna", "mrna/lnp", "mrna vaccine", "lnp"):
        return _mrna_template()
    if base in ("small molecule", "sm"):
        return _small_molecule_template()
    # default
    return _mab_template()

def _mab_template() -> List[Activity]:
    acts = [
        Activity("cld","Cell Line Development","Pre-IND",12,[]),
        Activity("mcb","Master Cell Bank (MCB)","Pre-IND",8,["cld"]),
        Activity("pd","Process Development (USP/DSP)","Pre-IND",12,["cld"]),
        Activity("form","Formulation Development","Pre-IND",8,["pd"]),
        Activity("ad","Analytical Method Development","Pre-IND",10,[]),
        Activity("rs","Reference Standard Generation","Pre-IND",4,["ad","pd"]),
        Activity("tox","Nonclinical/Tox Batch Manufacture","Pre-IND",6,["pd"]),
        Activity("spec","Draft Specifications","Pre-IND",2,["ad"]),
        Activity("indcmc","IND CMC Authoring","IND",4,["ad","tox","spec","rs"]),
        Activity("indsub","IND Submission","IND",1,["indcmc"]),

        Activity("p1_mfg","Phase 1 DS/DP GMP Manufacture","Phase 1",6,["indsub"]),
        Activity("mq","Method Qualification","Phase 1",6,["ad"]),
        Activity("st_p1","Stability Studies (Phase-1 Lots)","Phase 1",12,["p1_mfg"]),

        Activity("scaleup","Scale-up & Process Characterization","Phase 2",16,["p1_mfg"]),
        Activity("lock","Process Lock","Phase 2",2,["scaleup"]),
        Activity("mv","Method Validation","Phase 2",12,["mq","lock"]),
        Activity("tt","Tech Transfer to Commercial Site","Phase 2",12,["lock"]),

        Activity("ppq_proto","PPQ Protocol & Readiness","Phase 3",4,["mv","tt"]),
        Activity("ppq","PPQ Campaign (≥3 Lots)","Phase 3",12,["ppq_proto"]),
        Activity("st_reg","Registration Stability (PPQ Lots)","Phase 3",12,["ppq"]),

        Activity("bla_cmc","BLA CMC Authoring & Publishing","BLA",8,["ppq","mv","st_reg"]),
        Activity("pai_prep","PAI/Readiness (Facility & QA)","BLA",8,["ppq","tt"]),
        Activity("blasub","BLA Submission","BLA",1,["bla_cmc"]),
    ]
    return acts

def _autologous_cell_template() -> List[Activity]:
    acts = [
        Activity("coc","Chain-of-Identity/Chain-of-Custody System","Pre-IND",8,[]),
        Activity("vec_sup","Viral Vector Supply (LVV/AAV) Contracts","Pre-IND",6,[]),
        Activity("pd","Process Development (Activation/Transduction/Expansion)","Pre-IND",12,[]),
        Activity("cryo","Cryopreservation & Thaw Dev","Pre-IND",6,["pd"]),
        Activity("potency","Potency Assay Development","Pre-IND",10,[]),
        Activity("ad","Release/IPC Method Development","Pre-IND",10,[]),
        Activity("spec","Draft Specifications","Pre-IND",2,["ad","potency"]),
        Activity("tox","Nonclinical/Tox Material Generation","Pre-IND",6,["pd"]),
        Activity("indcmc","IND CMC Authoring","IND",4,["ad","tox","spec"]),
        Activity("indsub","IND Submission","IND",1,["indcmc"]),

        Activity("p1_mfg","Phase 1 GMP Manufacturing (Patient Lots)","Phase 1",12,["indsub"]),
        Activity("mq","Method Qualification (incl. Potency)","Phase 1",8,["ad","potency"]),
        Activity("st_p1","Stability (Cryo & DP)","Phase 1",12,["p1_mfg"]),

        Activity("scaleout","Scale-out/Throughput Modeling","Phase 2",12,["p1_mfg"]),
        Activity("lock","Process Lock","Phase 2",2,["scaleout"]),
        Activity("mv","Method Validation (Potency/ID/Safety)","Phase 2",12,["mq","lock"]),
        Activity("tt","Tech Transfer / Site Network Stand-up","Phase 2",12,["lock"]),

        Activity("ppq_proto","PPQ Design (Aseptic/Process Performance)","Phase 3",4,["mv","tt"]),
        Activity("ppq","PPQ/Conformance Lots","Phase 3",12,["ppq_proto"]),
        Activity("st_reg","Registration Stability (Cryo Shelf-life)","Phase 3",12,["ppq"]),

        Activity("bla_cmc","BLA/BTD CMC Authoring","BLA",10,["ppq","mv","st_reg"]),
        Activity("pai_prep","PAI/Network Readiness","BLA",10,["ppq","tt"]),
        Activity("blasub","BLA Submission","BLA",1,["bla_cmc"]),
    ]
    return acts

def _allogeneic_cell_template() -> List[Activity]:
    acts = [
        Activity("don_sel","Donor Selection/Screening Strategy","Pre-IND",8,[]),
        Activity("pd","Process Development (Expansion/Editing)","Pre-IND",12,[]),
        Activity("bank","Cell Bank Establishment (MCB/WCB)","Pre-IND",8,["pd"]),
        Activity("potency","Potency Assay Development","Pre-IND",10,[]),
        Activity("ad","Analytical Method Development","Pre-IND",10,[]),
        Activity("spec","Draft Specifications","Pre-IND",2,["ad","potency"]),
        Activity("tox","Tox/BioDist Material Manufacture","Pre-IND",6,["pd"]),
        Activity("indcmc","IND CMC Authoring","IND",4,["ad","tox","spec"]),
        Activity("indsub","IND Submission","IND",1,["indcmc"]),

        Activity("p1_mfg","Phase 1 GMP Manufacture (Clinical Lots)","Phase 1",10,["indsub"]),
        Activity("mq","Method Qualification","Phase 1",8,["ad"]),
        Activity("st_p1","Stability","Phase 1",12,["p1_mfg"]),

        Activity("scaleup","Scale-up & Process Characterization","Phase 2",16,["p1_mfg"]),
        Activity("lock","Process Lock","Phase 2",2,["scaleup"]),
        Activity("mv","Method Validation","Phase 2",12,["mq","lock"]),
        Activity("tt","Tech Transfer to Commercial Site","Phase 2",12,["lock"]),

        Activity("ppq_proto","PPQ Protocol & Readiness","Phase 3",4,["mv","tt"]),
        Activity("ppq","PPQ Campaign","Phase 3",12,["ppq_proto"]),
        Activity("st_reg","Registration Stability","Phase 3",12,["ppq"]),

        Activity("bla_cmc","BLA CMC Authoring","BLA",8,["ppq","mv","st_reg"]),
        Activity("pai_prep","PAI/Readiness","BLA",8,["ppq","tt"]),
        Activity("blasub","BLA Submission","BLA",1,["bla_cmc"]),
    ]
    return acts

def _aav_template() -> List[Activity]:
    acts = [
        Activity("vec_eng","Vector Design & Plasmid Supply","Pre-IND",8,[]),
        Activity("up_dn","Upstream/Downstream Dev (AAV)","Pre-IND",14,[]),
        Activity("ad","Analytical Dev (Capsid/Titer/Impurities)","Pre-IND",12,[]),
        Activity("potency","Potency Assay Dev","Pre-IND",12,[]),
        Activity("tox_mat","Tox & Biodistribution Material","Pre-IND",8,["up_dn"]),
        Activity("spec","Draft Specifications","Pre-IND",2,["ad","potency"]),
        Activity("indcmc","IND CMC Authoring","IND",4,["ad","tox_mat","spec"]),
        Activity("indsub","IND Submission","IND",1,["indcmc"]),

        Activity("p1_mfg","Phase 1 GMP Vector/DP Manufacture","Phase 1",10,["indsub"]),
        Activity("mq","Method Qualification (ddPCR, AUC, etc.)","Phase 1",10,["ad"]),
        Activity("st_p1","Stability Studies","Phase 1",12,["p1_mfg"]),

        Activity("pc","Process Characterization","Phase 2",18,["p1_mfg"]),
        Activity("lock","Process Lock","Phase 2",2,["pc"]),
        Activity("mv","Method Validation","Phase 2",14,["mq","lock"]),
        Activity("tt","Tech Transfer to Commercial Site","Phase 2",12,["lock"]),

        Activity("ppq_proto","PPQ Protocol & Readiness","Phase 3",4,["mv","tt"]),
        Activity("ppq","PPQ Campaign","Phase 3",14,["ppq_proto"]),
        Activity("st_reg","Registration Stability","Phase 3",12,["ppq"]),

        Activity("bla_cmc","BLA CMC Authoring","BLA",10,["ppq","mv","st_reg"]),
        Activity("pai_prep","PAI/Readiness","BLA",10,["ppq","tt"]),
        Activity("blasub","BLA Submission","BLA",1,["bla_cmc"]),
    ]
    return acts

def _mrna_template() -> List[Activity]:
    acts = [
        Activity("pDNA","pDNA Supply & Template Prep","Pre-IND",6,[]),
        Activity("ivt","IVT Process Dev (Enzymes/NTPs)","Pre-IND",10,[]),
        Activity("lnp","LNP Formulation Optimization","Pre-IND",10,["ivt"]),
        Activity("ad","Analytical Dev (Potency/Integrity)","Pre-IND",10,[]),
        Activity("tox","Tox Material (DP)","Pre-IND",6,["lnp"]),
        Activity("spec","Draft Specifications","Pre-IND",2,["ad"]),
        Activity("indcmc","IND CMC Authoring","IND",4,["ad","tox","spec"]),
        Activity("indsub","IND Submission","IND",1,["indcmc"]),

        Activity("p1_mfg","Phase 1 GMP Manufacture (DS+LNP DP)","Phase 1",8,["indsub"]),
        Activity("mq","Method Qualification","Phase 1",8,["ad"]),
        Activity("st_p1","Stability (Accelerated/RT)","Phase 1",10,["p1_mfg"]),

        Activity("pc","Process Characterization","Phase 2",14,["p1_mfg"]),
        Activity("lock","Process Lock","Phase 2",2,["pc"]),
        Activity("mv","Method Validation","Phase 2",10,["mq","lock"]),
        Activity("tt","Tech Transfer to Commercial Site","Phase 2",10,["lock"]),

        Activity("ppq_proto","PPQ Protocol & Readiness","Phase 3",4,["mv","tt"]),
        Activity("ppq","PPQ Campaign","Phase 3",10,["ppq_proto"]),
        Activity("st_reg","Registration Stability","Phase 3",10,["ppq"]),

        Activity("bla_cmc","BLA CMC Authoring","BLA",8,["ppq","mv","st_reg"]),
        Activity("pai_prep","PAI/Readiness","BLA",8,["ppq","tt"]),
        Activity("blasub","BLA Submission","BLA",1,["bla_cmc"]),
    ]
    return acts

def _small_molecule_template() -> List[Activity]:
    acts = [
        Activity("route","Route Scouting & Risk Assess","Pre-IND",8,[]),
        Activity("procdev","Process Dev (API)","Pre-IND",12,[]),
        Activity("polymorph","Polymorph & Solid Form Screening","Pre-IND",8,["procdev"]),
        Activity("ad","Analytical Method Development","Pre-IND",10,[]),
        Activity("tox","Tox Batch (API/DP)","Pre-IND",6,["procdev"]),
        Activity("spec","Draft Specs (API/DP)","Pre-IND",2,["ad"]),
        Activity("form","DP Formulation Dev","Pre-IND",10,["polymorph"]),
        Activity("indcmc","IND CMC Authoring","IND",4,["ad","tox","spec","form"]),
        Activity("indsub","IND Submission","IND",1,["indcmc"]),

        Activity("p1_api","Phase 1 GMP API Manufacture","Phase 1",8,["indsub"]),
        Activity("p1_dp","Phase 1 GMP DP Manufacture","Phase 1",6,["p1_api"]),
        Activity("mq","Method Qualification","Phase 1",8,["ad"]),
        Activity("st_p1","Stability (DP)","Phase 1",10,["p1_dp"]),

        Activity("pc","Process Characterization (API/DP)","Phase 2",14,["p1_dp"]),
        Activity("lock","Process Lock","Phase 2",2,["pc"]),
        Activity("mv","Method Validation","Phase 2",10,["mq","lock"]),
        Activity("tt","Tech Transfer to Commercial Site","Phase 2",10,["lock"]),

        Activity("ppq_proto","PPQ Protocol & Readiness","Phase 3",4,["mv","tt"]),
        Activity("ppq","PPQ Campaign","Phase 3",10,["ppq_proto"]),
        Activity("st_reg","Registration Stability","Phase 3",10,["ppq"]),

        Activity("bla_cmc","BLA/NDA CMC Authoring","BLA",8,["ppq","mv","st_reg"]),
        Activity("pai_prep","PAI/Readiness","BLA",8,["ppq","tt"]),
        Activity("blasub","BLA/NDA Submission","BLA",1,["bla_cmc"]),
    ]
    return acts

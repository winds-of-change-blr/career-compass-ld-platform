"""Stage 3b - Multi-layer stores.

Analytical warehouse (OLAP)  : DuckDB  -> lakehouse/warehouse_olap.duckdb  (silver tables, offline features, plan history, cohort)
Vector / document store      : TF-IDF vectors (scikit-learn) + metadata -> lakehouse/vector_store/  (JDs, rubrics, modules, PoC
                               briefs, KT docs, transcripts) - interface-compatible stand-in for pgvector / Azure AI Search
Operational store (OLTP)     : SQLite -> lakehouse/operational_oltp.sqlite (active plans, plan versions, timeline diffs,
                               online features, event inbox for idempotency, notification outbox, audit)
"""

from __future__ import annotations

import json
import pickle
import sqlite3
from typing import Any

import duckdb
import numpy as np
import pandas as pd
from scipy import sparse
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from ..common import OLTP_DB, SOURCES, VECTOR_DIR, WAREHOUSE_DB, log

STAGE = "3-storage"


# ----------------------------------------------------------------------------- OLAP
def load_warehouse(silver: dict):
    con = duckdb.connect(str(WAREHOUSE_DB))
    for name, rows in silver.items():
        if not rows or not isinstance(rows, list):
            continue
        df = pd.DataFrame(
            [{k: (json.dumps(v) if isinstance(v, (list, dict)) else v) for k, v in r.items()} for r in rows]
        )
        con.register("tmp_df", df)
        con.execute(f"create or replace table silver_{name} as select * from tmp_df")
        con.unregister("tmp_df")
    for f in ("cohort_history", "cohort_current"):
        con.execute(
            f"create or replace table {f} as select * from read_csv_auto('{SOURCES / 'cohort' / (f + '.csv')}')"
        )
    tables = [r[0] for r in con.execute("show tables").fetchall()]
    con.close()
    log(STAGE, "olap_warehouse_loaded", tables=len(tables), path="warehouse_olap.duckdb")
    return tables


def wh():
    return duckdb.connect(str(WAREHOUSE_DB))


# ----------------------------------------------------------------------------- Vector store
class VectorStore:
    def __init__(self):
        self.vec: TfidfVectorizer | None = None
        self.mat: sparse.spmatrix | None = None
        self.meta: list[dict[str, Any]] = []

    def build(self, silver: dict, ref: dict, adhoc: list):
        docs = []
        for (jid, ver), jd in ref["jds"].items():
            req = ", ".join(f"{r['skill']} L{r['level']} ({r['priority']})" for r in jd["requirements"])
            docs.append(
                {
                    "doc_type": "jd",
                    "ref": f"{jid}_v{ver}",
                    "status": jd["status"],
                    "text": f"{jd['title']}. {jd['summary']} Requirements: {req}",
                    "prov_bronze_id": jd["_prov"]["bronze_id"],
                }
            )
        for m in silver["modules"]:
            docs.append(
                {
                    "doc_type": "module",
                    "ref": m["module_id"],
                    "status": "active",
                    "text": f"{m['title']}. {m['description']} Evaluation: {m['evaluation_task']}. Skills: {' '.join(m['skills'])}",
                    "prov_bronze_id": ref["_prov"]["catalog/modules.json"]["bronze_id"],
                }
            )
        for r in silver["rubrics"]:
            docs.append(
                {
                    "doc_type": "rubric",
                    "ref": f"{r['rubric_id']}_v{r['version']}",
                    "status": "active",
                    "text": f"{r['task_type']} rubric: "
                    + "; ".join(c["name"] for c in r["criteria"])
                    + f". Pass {r['pass_threshold_pct']}%",
                    "prov_bronze_id": ref["_prov"]["catalog/rubric_templates.json"]["bronze_id"],
                }
            )
        for b in silver["assignment_briefs"]:
            docs.append(
                {
                    "doc_type": "poc_brief",
                    "ref": b["assignment_id"],
                    "status": "active",
                    "text": f"{b['title']}. {b['text']}",
                    "prov_bronze_id": b["prov_bronze_id"],
                }
            )
        for a in adhoc:
            for i, chunk in enumerate([c for c in a["text"].split("\n") if len(c.strip()) > 20]):
                docs.append(
                    {
                        "doc_type": "adhoc",
                        "ref": f"{a['doc_id']}#{i}",
                        "status": "active",
                        "text": chunk.strip(),
                        "prov_bronze_id": a["provenance"]["bronze_id"],
                    }
                )
        self.meta = docs
        self.vec = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, stop_words="english")
        self.mat = self.vec.fit_transform([d["text"] for d in docs])
        VECTOR_DIR.mkdir(parents=True, exist_ok=True)
        sparse.save_npz(VECTOR_DIR / "embeddings.npz", self.mat)
        (VECTOR_DIR / "metadata.json").write_text(json.dumps(docs, indent=1))
        with open(VECTOR_DIR / "vectorizer.pkl", "wb") as f:
            pickle.dump(self.vec, f)
        log(
            STAGE,
            "vector_store_built",
            chunks=len(docs),
            dims=self.mat.shape[1],
            by_type=",".join(
                f"{t}:{sum(d['doc_type'] == t for d in docs)}" for t in ["jd", "module", "rubric", "poc_brief", "adhoc"]
            ),
        )
        return self

    @classmethod
    def load(cls):
        vs = cls()
        vs.mat = sparse.load_npz(VECTOR_DIR / "embeddings.npz")
        vs.meta = json.loads((VECTOR_DIR / "metadata.json").read_text())
        with open(VECTOR_DIR / "vectorizer.pkl", "rb") as f:
            vs.vec = pickle.load(f)
        return vs

    def search(self, query: str, doc_type: str | None = None, k: int = 3) -> list[dict[str, Any]]:
        if self.vec is None or self.mat is None:
            raise RuntimeError("vector store not built or loaded")
        sims = cosine_similarity(self.vec.transform([query]), self.mat).ravel()
        order = np.argsort(-sims)
        out = []
        for i in order:
            if doc_type and self.meta[i]["doc_type"] != doc_type:
                continue
            out.append({**self.meta[i], "score": round(float(sims[i]), 4)})
            if len(out) == k:
                break
        return out


# ----------------------------------------------------------------------------- OLTP
OLTP_DDL = """
create table if not exists plans(plan_id text primary key, pid text, track text, status text, current_version int,
  approved_by text, created_at text, updated_at text);
create table if not exists plan_versions(plan_id text, version int, parent_version int, trigger text, payload_json text,
  lineage_json text, content_hash text, created_at text, primary key(plan_id, version));
create table if not exists plan_items(plan_id text, version int, seq int, module_id text, start_date text, end_date text,
  checkpoint_date text, hours real, status text, primary key(plan_id, version, seq));
create table if not exists timeline_diffs(diff_id text primary key, plan_id text, from_version int, to_version int,
  event_id text, diff_json text, created_at text);
create table if not exists online_features(pid text, feature_view text, feature text, value text, as_of text,
  feature_set_version text, written_at text, primary key(pid, feature_view, feature));
create table if not exists event_inbox(event_id text primary key, pid text, event_type text, status text, received_at text,
  processed_at text, latency_ms real, detail text);
create table if not exists notification_outbox(id integer primary key autoincrement, plan_id text, recipient_role text,
  message text, created_at text, sent int default 0);
create table if not exists access_audit(id integer primary key autoincrement, actor_role text, pid text, fields_returned text,
  fields_denied text, at text);
"""


def oltp():
    con = sqlite3.connect(str(OLTP_DB))
    con.executescript(OLTP_DDL)
    return con


def init_oltp():
    con = oltp()
    con.commit()
    con.close()
    log(STAGE, "oltp_initialised", path="operational_oltp.sqlite", tables=8)

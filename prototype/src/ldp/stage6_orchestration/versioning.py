"""Content-addressed versioning (DVC-style) for datasets, configs, code, features, rules and plans."""

from __future__ import annotations

import json

from ..common import CFG, CONFIG, OUT, ROOT, SILVER, SOURCES, load_yaml, log, sha256_file, sha256_obj, write_json


def _tree_hash(base, pattern="*"):
    files = sorted(p for p in base.rglob(pattern) if p.is_file())
    entries = {p.relative_to(ROOT).as_posix(): sha256_file(p)[:16] for p in files}
    return sha256_obj(entries)[:16], entries


def dataset_manifest() -> dict:
    src_h, src = _tree_hash(SOURCES)
    sil_h, sil = _tree_hash(SILVER / "tables")
    m = {"raw_sources": {"hash": src_h, "files": src}, "silver_tables": {"hash": sil_h, "files": sil}}
    write_json(OUT / "versions" / f"dataset_{src_h}_{sil_h}.json", m)
    return {"raw_sources": src_h, "silver_tables": sil_h}


def artifact_versions(feature_set_version: str) -> dict:
    code_h, _ = _tree_hash(ROOT / "src", "*.py")
    return {
        "pipeline_version": CFG["pipeline_version"],
        "code_hash": code_h,
        "feature_set_version": feature_set_version,
        "plan_rules": f"{load_yaml('plan_rules.yaml')['version']}#{sha256_file(CONFIG / 'plan_rules.yaml')[:8]}",
        "skills_taxonomy": f"{load_yaml('skills_taxonomy.yaml')['version']}#{sha256_file(CONFIG / 'skills_taxonomy.yaml')[:8]}",
        "rbac_policy": f"{load_yaml('rbac_policy.yaml')['version']}#{sha256_file(CONFIG / 'rbac_policy.yaml')[:8]}",
        "catalog": sha256_file(SOURCES / "catalog" / "modules.json")[:12],
        "rubrics": sha256_file(SOURCES / "catalog" / "rubric_templates.json")[:12],
    }


def register_run(manifest: dict):
    reg = OUT / "versions" / "run_registry.jsonl"
    reg.parent.mkdir(parents=True, exist_ok=True)
    with open(reg, "a") as f:
        f.write(json.dumps(manifest, default=str) + "\n")
    write_json(OUT / "versions" / f"run_manifest_{manifest['run_id']}.json", manifest)
    log("versioning", "run_registered", run_id=manifest["run_id"], dataset=manifest["dataset"]["raw_sources"])

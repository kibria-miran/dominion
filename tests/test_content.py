"""Content JSON loading, schema checks, and cross-reference validation."""

from __future__ import annotations

import json
import shutil

import pytest

from dominion import config
from dominion.core.content import ContentValidationError, load_content


def test_content_loads_expected_volumes(content):
    assert len(content.units) >= 24
    assert len(content.buildings) >= 24
    assert len(content.techs) >= 40
    assert len(content.events) >= 10
    assert len(content.wonders) >= 4


def test_every_reference_resolves(content):
    for uid, u in content.units.items():
        if u.get("tech"):
            assert u["tech"] in content.techs, f"unit {uid} references missing tech"
        if u.get("upgrade_to"):
            assert u["upgrade_to"] in content.units, f"unit {uid} bad upgrade target"
    for bid, b in content.buildings.items():
        if b.get("tech"):
            assert b["tech"] in content.techs, f"building {bid} references missing tech"
    for wid, w in content.wonders.items():
        if w.get("tech"):
            assert w["tech"] in content.techs, f"wonder {wid} references missing tech"
    for tid, t in content.techs.items():
        for prereq in t["prereqs"]:
            assert prereq in content.techs
        for uid in t["unlocks"].get("units", []):
            assert uid in content.units
        for bid in t["unlocks"].get("buildings", []):
            assert bid in content.buildings
        for wid in t["unlocks"].get("wonders", []):
            assert wid in content.wonders


def test_tech_graph_is_acyclic(content):
    visiting: set[str] = set()
    done: set[str] = set()

    def visit(tid: str) -> None:
        assert tid not in visiting, f"tech cycle through {tid}"
        if tid in done:
            return
        visiting.add(tid)
        for prereq in content.techs[tid]["prereqs"]:
            visit(prereq)
        visiting.remove(tid)
        done.add(tid)

    for tid in content.techs:
        visit(tid)
    assert done == set(content.techs)


def test_agriculture_has_no_prerequisites(content):
    assert content.techs["agriculture"]["prereqs"] == []


def test_content_load_is_deterministic(content):
    again = load_content()
    assert again.units == content.units
    assert again.techs == content.techs


def _copy_content(tmp_path):
    dst = tmp_path / "data"
    shutil.copytree(config.CONTENT_DIR, dst)
    return dst


def test_invalid_unit_schema_is_rejected(tmp_path):
    data_dir = _copy_content(tmp_path)
    units = json.loads((data_dir / "units.json").read_text())
    units[0]["max_hp"] = -1
    (data_dir / "units.json").write_text(json.dumps(units))
    with pytest.raises(ContentValidationError):
        load_content(data_dir)


def test_duplicate_tech_id_is_rejected(tmp_path):
    data_dir = _copy_content(tmp_path)
    techs = json.loads((data_dir / "techs.json").read_text())
    techs.append(dict(techs[0]))
    (data_dir / "techs.json").write_text(json.dumps(techs))
    with pytest.raises(ContentValidationError, match="duplicate"):
        load_content(data_dir)


def test_tech_cycle_is_rejected(tmp_path):
    data_dir = _copy_content(tmp_path)
    techs = json.loads((data_dir / "techs.json").read_text())
    # agriculture initially has no prereqs; make pottery depend on it and vice versa
    by_id = {t["id"]: t for t in techs}
    by_id["pottery"]["prereqs"] = ["agriculture"]
    by_id["agriculture"]["prereqs"] = ["pottery"]
    (data_dir / "techs.json").write_text(json.dumps(techs))
    with pytest.raises(ContentValidationError, match="cycle"):
        load_content(data_dir)


def test_unknown_unlock_reference_is_rejected(tmp_path):
    data_dir = _copy_content(tmp_path)
    techs = json.loads((data_dir / "techs.json").read_text())
    techs[0]["unlocks"].setdefault("units", []).append("no_such_unit")
    (data_dir / "techs.json").write_text(json.dumps(techs))
    with pytest.raises(ContentValidationError, match="unknown unit"):
        load_content(data_dir)

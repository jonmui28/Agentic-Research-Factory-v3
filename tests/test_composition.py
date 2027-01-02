"""Off-matrix examples, execution limits and negative checks."""
import json

import pytest

from research_factory import workflow as wf, formula_skills as fs, model_roles
from research_factory.research_project import write_new


def plan(root, source, analysis, **updates):
    mode = "source_audit" if analysis["kind"] == "sources" else "calculation"
    project = dict(schema_version=1, author="Fixture", revision="A", question="Test an operation",
                   goal="Observe its output", stages=[dict(mode=mode,source="input.json")],
                   allow=["statistics","screen"], skill_rounds=2, analysis=analysis)
    write_new(root / "research.json", {**project, **updates})
    write_new(root / "input.json", source)
    return wf.propose(root)


def execute(root, proposal):
    key = proposal["digest"]
    wf.approve(root, key, "Test reviewer", "Check synthetic procedure.")
    result = wf.run(root,key)
    assert result["status"] == "awaiting_review"
    return json.loads((wf.directory(root,key)/(result["results"][0]+".json")).read_bytes())


def ratio():
    return dict(kind="formula", paths=["raw.1.a","raw.0.b"], equations=[dict(label="rate",expression="x0 / x1")])


DATA = dict(raw=[dict(b=3),dict(a=12)])


def test_nested_mapping_reuse_and_pin(tmp_path):
    item = plan(tmp_path, DATA, ratio())
    assert execute(tmp_path,item)["values"] == {"rate":4}
    assert wf.propose(tmp_path)["digest"] == item["digest"]
    package = next(tmp_path.glob("plans/_skills/executable/*/skill.json"))
    doc = json.loads(package.read_bytes())
    doc["program"] = ["x0 x1 *"]
    package.write_text(json.dumps(doc))
    with pytest.raises(ValueError):
        wf.run(tmp_path, item["digest"])


def test_integer_search(tmp_path):
    item = plan(tmp_path, dict(w=[1,1],c=[1,1],limit=6),dict(kind="allocation", weights="w",
                costs="c", budget="limit", minimum=1, maximum=5, term="x0/x1"))
    assert execute(tmp_path,item)["allocation"] == [3,3]


def test_spectrum(tmp_path):
    item = plan(tmp_path,[0,2,0,-2]*6,dict(kind="spectrum",series="$",shortest=3,longest=8))
    assert execute(tmp_path,item)["period"] == 4


def test_interpolation(tmp_path):
    item = plan(tmp_path, [[0,1,0],[0,-1,4],[1,0,2]],dict(kind="spatial", observations="$",
                predict=[dict(x=0,y=0,label="center")],threshold=1.5))
    result = execute(tmp_path,item)
    assert result["predictions"] == {"center":2} and result["hotspots"] == ["center"]


def test_traceability(tmp_path):
    item = plan(tmp_path,["X","Y"],dict(kind="sources",citations=[
        dict(identifier="X",quote="doors opened",date="1 Jun",locator="p1",relation="supports",cites=[]),
        dict(identifier="Y",quote="as recorded in X",date="3 Jun",locator="p2",relation="dependent",cites=["X"])],
        gaps=["Earlier logs missing"]),context="X, 1 Jun p1 doors opened. Y, 3 Jun p2 as recorded in X.")
    assert execute(tmp_path,item)["actual_first"] == "unresolved"


@pytest.mark.parametrize("expr",["x0**2","open(x0)","3.0","x0//2","x0[-1]","x999"])
def test_no_untrusted_code_or_constants(expr):
    with pytest.raises(ValueError):
        fs.parse(1,[expr])


def test_repair_without_sharing_rows(tmp_path, monkeypatch):
    zero = plan(tmp_path, DATA, ratio(), restricted=False, allow=["model","network","statistics"],
                skill_rounds=0)
    assert zero["status"] == "blocked"
    path = tmp_path / "research.json"
    path.write_text(json.dumps({**json.loads(path.read_bytes()), "skill_rounds":2}))
    calls = []

    def developer(role, packet, trace):
        assert role == "formula_developer"
        assert set(packet) == {"variables","expressions","previous","failures"}
        assert list(tmp_path.glob("plans/_skills/executable/*/suite.json"))
        calls.append(packet)
        return dict(postfix=["x0 x1 /" if packet["failures"] else "x0 x1 *"])

    monkeypatch.setattr(model_roles, "invoke_role", developer)
    item = wf.propose(tmp_path, model=True)
    assert execute(tmp_path,item)["values"]["rate"] == 4 and len(calls)==2
    assert len(list(tmp_path.glob("plans/_skills/executable/*/attempt-*.json"))) == 2


def test_size_limits(tmp_path):
    with pytest.raises(ValueError,match="oversized"):
        plan(tmp_path, dict(w=[1,1],c=[1,1],limit=6),dict(kind="allocation", weights="w",
             costs="c", budget="limit", minimum=1, maximum=1000, term="x0/x1"))


def test_partial_keeps_gap_visible(tmp_path):
    req = dict(objective="Compute rate", capability="calculation@1", input_key="file",
               expected_output="analysis", verification="Check denominator", route_steps=[], needs="procedure")
    other = dict(req,objective="Unrelated analysis",capability="unavailable@1")
    item = plan(tmp_path, DATA, ratio(), stages=[], inputs={"file":"input.json"}, requirements=[req,other])
    assert item["status"] == "blocked"
    partial = wf.propose(tmp_path,partial=True)
    assert partial["digest"] != item["digest"]
    assert execute(tmp_path,partial)["deferred"] == ["Unrelated analysis"]


def test_unbound_shapes_detected(tmp_path):
    req = dict(objective="Compute rate", capability="observational@1", input_key="file",
               expected_output="estimates", verification="Check panel", route_steps=[], needs="procedure")
    item = plan(tmp_path, DATA, ratio(), stages=[], inputs={"file":"input.json"}, requirements=[req])
    assert item["plan"]["requirements"][0]["status"] == "requires_adaptation"
    assert not item["plan"]["steps"]


def test_layout_sharing_requires_opt_in(tmp_path):
    from research_factory.workflow_compiler import _packet
    from research_factory.research_project import load
    plan(tmp_path,DATA,ratio(),inputs={"file":"input.json"})
    project = load(tmp_path)
    assert "Input file layout" not in str(_packet(tmp_path,project))
    project.share_input_layouts = True
    layout = _packet(tmp_path,project)["supported"][-1]
    assert "Input file layout" in layout and "12" not in layout

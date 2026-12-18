import asyncio
import re
from importlib.resources import files

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from sciencelogo_mcp.server import create_server

ENTRY = "pendulum/workflow.rkt"


@pytest.fixture
def call(helper, tmp_path):
    server = create_server(helper=helper, root=tmp_path)

    def run(tool, **arguments):
        result = asyncio.run(server.call_tool(tool, arguments))
        assert not result.is_error, result.content
        return result.structured_content

    run.root = tmp_path
    return run


@pytest.fixture
def pendulum(call):
    assert call(
        "create_workflow",
        file=ENTRY,
        title="Pendulum period",
        about="Does the period change as the swing gets smaller?",
    )["saved"]
    return call


def text(call, path):
    return (call.root / "pendulum" / path).read_text(encoding="utf-8")


def test_construct_tools_build_a_valid_workflow(pendulum):
    call = pendulum
    saves = [
        call("declare_performer", entry=ENTRY, name="researcher", fields={"kind": "human"}),
        call("declare_resource", entry=ENTRY, name="timer", fields={"kind": "stopwatch"}),
        call(
            "declare_proposition",
            entry=ENTRY,
            type="hypothesis",
            name="constant-period",
            statement="The period stays constant.",
        ),
        call(
            "declare_procedure",
            entry=ENTRY,
            name="time-swings",
            inputs=["count"],
            about="Time a number of full swings with a stopwatch.",
            result=[{"name": "elapsed", "type": "number", "unit": "seconds"}],
            uncertainty=[{"name": "reaction-time", "description": "Reaction time."}],
        ),
        call("add_stage", entry=ENTRY, name="Setup", about="Set up the pendulum."),
        call(
            "add_paired_stage",
            entry=ENTRY,
            name="Measure",
            performer="researcher",
            about="Time the swings.",
            entry_state={"information": {"swing-count": 10}},
            calls=[
                {
                    "procedure": "time-swings",
                    "inputs": {"count": "information.swing-count"},
                    "into": "information.elapsed",
                }
            ],
        ),
        call("add_phase", entry=ENTRY, name="Measurement", about="Measure.", members=["Setup"]),
        call("add_requirement", entry=ENTRY, kind="stage_order", targets=["Setup", "Measure"]),
        call("add_requirement", entry=ENTRY, kind="call", targets=["time-swings"]),
    ]
    assert all(s["saved"] for s in saves), saves
    assert text(call, "stages/02-measure.rkt").splitlines()[-1] == (
        "end stage with state [information = [swing-count = 10 elapsed = unknown]]"
    )
    main = text(call, "workflow.rkt")
    assert main.index('include "stages/01-setup.rkt"') < main.index('include "stages/02-measure')
    outline = call("outline", entry=ENTRY)
    assert [s["name"] for s in outline["stages"]] == ["Setup", "Measure"]
    assert outline["phases"] == [{"name": "Measurement", "about": "Measure.", "members": ["Setup"]}]
    assert call("check", entry=ENTRY)["advice"] == []


def test_a_rejected_write_changes_nothing(pendulum):
    before = text(pendulum, "workflow.rkt")
    result = pendulum("write_fragment", entry=ENTRY, text="stage Broken [")
    assert result["saved"] is False
    assert "expected ]" in result["message"]
    assert result["file"] == "workflow.rkt"
    assert text(pendulum, "workflow.rkt") == before

    result = pendulum("write_fragment", entry=ENTRY, text="stage Lost [", file="stages/lost.rkt")
    assert result["saved"] is False
    assert not (pendulum.root / "pendulum" / "stages" / "lost.rkt").exists()
    assert text(pendulum, "workflow.rkt") == before


def test_declaring_again_replaces(pendulum):
    pendulum("declare_performer", entry=ENTRY, name="researcher", fields={"role": "a"})
    pendulum("declare_performer", entry=ENTRY, name="researcher", fields={"role": "b"})
    main = text(pendulum, "workflow.rkt")
    assert main.count("performer researcher") == 1
    assert 'role = "b"' in main


def test_replacing_a_procedure_replaces_its_result_interface(pendulum):
    for unit in ("seconds", "minutes"):
        pendulum(
            "declare_procedure",
            entry=ENTRY,
            name="fit",
            inputs=[],
            about="Fit.",
            result=[{"name": "period", "type": "number", "unit": unit}],
        )
    main = text(pendulum, "workflow.rkt")
    assert main.count("interface fit-result") == 1
    assert '"minutes"' in main and '"seconds"' not in main


def test_set_workflow_keeps_what_is_not_given(pendulum):
    pendulum("set_workflow", entry=ENTRY, about="A new summary.")
    lines = text(pendulum, "workflow.rkt").splitlines()
    assert lines[1:3] == ['workflow "Pendulum period"', 'about "A new summary."']


def test_author_credits_are_ordered_and_can_share_a_name(pendulum):
    assert pendulum("outline", entry=ENTRY)["authors"] == []
    first = {
        "name": "Zoë Lee",
        "orcid": "0000-0000-0000-0001",
        "affiliation": "Lab A",
        "contribution": 'Wrote the "timing" section.',
    }
    assert pendulum("declare_author", entry=ENTRY, **first)["saved"]
    assert pendulum("declare_author", entry=ENTRY, name="Zoë Lee", affiliation="Lab B")["saved"]
    outline = pendulum("outline", entry=ENTRY)
    assert outline["authors"] == [
        first,
        {"name": "Zoë Lee", "orcid": None, "affiliation": "Lab B", "contribution": None},
    ]
    assert outline["performers"] == []
    assert [item["name"] for item in outline["items"] if item["kind"] == "author"] == ["1", "2"]
    second = pendulum("read_workflow", entry=ENTRY, item="author:2")["text"]
    assert 'set affiliation to "Lab B"' in second and "Lab A" not in second

    assert pendulum("declare_author", entry=ENTRY, name="Jo", position=2)["saved"]
    authors = pendulum("outline", entry=ENTRY)["authors"]
    assert authors[0] == first
    assert authors[1]["name"] == "Jo" and authors[1]["affiliation"] is None
    assert pendulum("remove_item", entry=ENTRY, item="author:1")["saved"]
    assert pendulum("outline", entry=ENTRY)["authors"] == [authors[1]]
    credit = pendulum("read_workflow", entry=ENTRY, item="author:1", syntax_form="compact")
    assert credit["text"] == 'author [name = "Jo"]'


def test_invalid_credit_edits_leave_workflow_unchanged(pendulum):
    assert pendulum("declare_author", entry=ENTRY, name="Lee")["saved"]
    before = text(pendulum, "workflow.rkt")
    result = pendulum("declare_author", entry=ENTRY, name="Lee", position=1, affiliation="  ")
    assert not result["saved"] and "nonblank" in result["message"]
    with pytest.raises(ToolError, match="author"):
        pendulum("declare_author", entry=ENTRY, name="Sam", position=2)
    with pytest.raises(ToolError, match="workflow header"):
        pendulum("move_item", entry=ENTRY, item="author:1", to_file="credits.rkt")
    assert text(pendulum, "workflow.rkt") == before


def test_multiline_author_and_adjacent_edits(call):
    path = call.root / ENTRY
    path.parent.mkdir()
    credit = (
        'author [set name to "Ari ] Lee"\r\n'
        "  #| nested #| ] |# ] |# ; ]\r\n"
        '  contribution = "Planned the study."]'
    )
    path.write_bytes(f"#lang sciencelogo\r\n{credit}\r\nperformer Lee []\r\n".encode())
    item = call("read_workflow", entry=ENTRY, item="author:1", syntax_form="compact")
    assert 'name = "Ari ] Lee"' in item["text"] and "performer" not in item["text"]
    assert call("remove_item", entry=ENTRY, item="performer:Lee")["saved"]
    assert call("set_workflow", entry=ENTRY, title="Study", about="A plan.")["saved"]
    assert call("add_stage", entry=ENTRY, name="Plan", file="workflow.rkt")["saved"]
    assert call("move_item", entry=ENTRY, item="stage:Plan", to_file="plan.rkt")["saved"]
    assert credit.encode() in path.read_bytes()
    assert call("outline", entry=ENTRY)["authors"][0]["name"] == "Ari ] Lee"


def test_move_keeps_method_order_and_remove(pendulum):
    pendulum("add_stage", entry=ENTRY, name="First", about="One.", file="workflow.rkt")
    pendulum("add_stage", entry=ENTRY, name="Second", about="Two.", file="workflow.rkt")
    assert pendulum("move_item", entry=ENTRY, item="stage:First", to_file="stages/first.rkt")[
        "saved"
    ]
    outline = pendulum("outline", entry=ENTRY)
    assert [s["name"] for s in outline["stages"]] == ["First", "Second"]
    assert pendulum("remove_item", entry=ENTRY, item="stage:Second")["saved"]
    assert "Second" not in text(pendulum, "workflow.rkt")


def test_read_workflow(pendulum):
    pendulum("add_stage", entry=ENTRY, name="Report", about="Report.", commands="x = 2\nprint x")
    item = pendulum("read_workflow", entry=ENTRY, item="stage:Report", syntax_form="compact")
    assert item["text"] == 'stage Report about "Report."\nx = 2\nprint x'
    verbose = pendulum("read_workflow", entry=ENTRY)
    assert "set x to 2" in verbose["files"]["stages/01-report.rkt"]


def test_read_workflow_returns_a_rejected_workflow_as_stored(call):
    old = call.root / "old" / "workflow.rkt"
    old.parent.mkdir()
    old.write_text('#lang sciencelogo\nto plan [about "Inside." output 1]\n', encoding="utf-8")
    result = call("read_workflow", entry="old/workflow.rkt")
    assert result["status"] == "invalid"
    assert result["files"]["workflow.rkt"] == old.read_text(encoding="utf-8")


def test_library_project(call):
    assert call("create_library", file="timing/library.rkt", name="timing")["saved"]
    assert call(
        "declare_procedure",
        entry="timing/library.rkt",
        name="time-swings",
        inputs=["count"],
        about="Time the swings.",
        result=[{"name": "elapsed", "type": "number", "unit": "seconds"}],
    )["saved"]
    library = (call.root / "timing" / "library.rkt").read_text(encoding="utf-8")
    assert library.startswith('#lang sciencelogo\nlibrary timing language "0.3" [\n')
    assert library.rstrip().endswith("]")
    outline = call("outline", entry="timing/library.rkt")
    assert outline["kind"] == "library" and outline["authors"] == []
    with pytest.raises(ToolError, match="workflow header"):
        call("declare_author", entry="timing/library.rkt", name="Lee")


def test_tool_errors_are_reported(pendulum):
    with pytest.raises(ToolError, match="kind:name"):
        pendulum("remove_item", entry=ENTRY, item="nothing")
    with pytest.raises(ToolError, match="outside"):
        pendulum("write_fragment", entry=ENTRY, text="stage X", file="../elsewhere.rkt")


def test_the_guide_example_is_valid(call):
    guide = files("sciencelogo_mcp").joinpath("guide.md").read_text(encoding="utf-8")
    example = re.search(r"```\n(#lang sciencelogo\n.*?)```", guide, re.S).group(1)
    folder = call.root / "guide"
    (folder / "stages").mkdir(parents=True)
    (folder / "workflow.rkt").write_text(example, encoding="utf-8")
    (folder / "stages" / "01-setup.rkt").write_text(
        '#lang sciencelogo\nstage Setup about "Set up the pendulum."\n', encoding="utf-8"
    )
    assert call("check", entry="guide/workflow.rkt")["status"] == "valid"


def test_language_reference(call):
    listing = call("language_reference")
    assert listing["language_version"] == "0.3"
    assert "example:workflow-authors.rkt" in listing["examples"]
    assert "stages" in listing["topics"] and "changelog" in listing["topics"]
    grammar = call("language_reference", topic="grammar-ebnf")["text"]
    assert "phase" in grammar and "author-field" in grammar


def make_library(folder):
    """A library in a local Git repository, tagged v1.0.0; returns its URL."""
    import subprocess

    (folder / "parts").mkdir(parents=True)
    (folder / "library.rkt").write_text(
        "#lang sciencelogo\n"
        'library timing language "0.3" [\n'
        '  include "parts/extra.rkt"\n'
        '  interface Timing [must [duration unit = "seconds"]]\n'
        '  to time-swings :count about "Time a number of swings." [\n'
        "    output Timing.[duration = unknown]\n"
        "  ]\n"
        "]\n",
        encoding="utf-8",
    )
    (folder / "parts" / "extra.rkt").write_text(
        '#lang sciencelogo\nto helper-proc about "Help." [output 1]\n', encoding="utf-8"
    )

    def git(*args):
        subprocess.run(["git", "-C", str(folder), *args], check=True, capture_output=True)

    git("init", "--initial-branch=main")
    git("add", ".")
    git("-c", "user.name=Tests", "-c", "user.email=tests@example.invalid", "commit", "-m", "lib")
    git("tag", "v1.0.0")
    return f"file://{folder}"


def test_describe_and_import_a_library(pendulum, tmp_path_factory):
    url = make_library(tmp_path_factory.mktemp("timing"))
    library = pendulum("describe_library", url=url, version="v1.0.0")
    assert library["name"] == "timing" and library["language"] == "0.3"
    assert {"name": "time-swings", "inputs": ["count"], "about": "Time a number of swings."} in (
        library["procedures"]
    )
    assert library["interfaces"] == [{"name": "Timing", "fields": ["duration", "unit"]}]

    assert pendulum("declare_author", entry=ENTRY, name="Lee")["saved"]
    assert pendulum("import_library", entry=ENTRY, url=url, version="v1.0.0", alias="timing")[
        "saved"
    ]
    assert pendulum("declare_author", entry=ENTRY, name="Sam")["saved"]
    assert pendulum("add_stage", entry=ENTRY, name="Measure")["saved"]
    lines = text(pendulum, "workflow.rkt").splitlines()
    assert lines[3:] == [
        'author [name = "Lee"]',
        'author [name = "Sam"]',
        f'import "{url}" at "v1.0.0" as timing',
        'include "stages/01-measure.rkt"',
    ]
    assert pendulum("outline", entry=ENTRY)["imports"][0]["alias"] == "timing"
    assert pendulum("remove_item", entry=ENTRY, item="include:stages/01-measure.rkt")["saved"]
    assert text(pendulum, "workflow.rkt").splitlines() == lines[:-1]


def test_convert_syntax(pendulum):
    pendulum("declare_author", entry=ENTRY, name="Jo")
    pendulum("add_stage", entry=ENTRY, name="Report", about="Report.", commands="x = 2")
    assert pendulum("convert_syntax", entry=ENTRY, to="verbose")["saved"]
    assert 'set name to "Jo"' in text(pendulum, "workflow.rkt")
    assert "set x to 2" in text(pendulum, "stages/01-report.rkt")
    assert pendulum("convert_syntax", entry=ENTRY, to="compact")["saved"]
    assert 'author [name = "Jo"]' in text(pendulum, "workflow.rkt")
    assert "x = 2" in text(pendulum, "stages/01-report.rkt")


def test_files_outside_the_folder_are_refused(pendulum):
    with pytest.raises(ToolError, match="outside the folder"):
        pendulum("check", entry="../elsewhere/workflow.rkt")

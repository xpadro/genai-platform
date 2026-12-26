"""The spec is the single source of the task rules: the runner must use it."""

import json
import re

from llm_evals._offline import FakeSUT
from llm_evals.dataset import EvalCase
from llm_evals.runner import generate
from tasks.commit_extraction.task import OUTPUT_SCHEMA, RULES_PATH, TYPES


def _types_listed_in_rules() -> set[str]:
    rules = RULES_PATH.read_text(encoding="utf-8")
    section = rules.split("## type", 1)[1].split("\n## ", 1)[0]
    return set(re.findall(r"^- `([a-z]+)`:", section, flags=re.M))


def test_schema_types_match_the_types_in_the_spec():
    assert set(TYPES) == _types_listed_in_rules()
    assert OUTPUT_SCHEMA["properties"]["type"]["enum"] == list(TYPES)


def test_runner_sends_the_spec_as_system_prompt_and_records_it(tmp_path):
    rules = tmp_path / "rules.md"
    rules.write_text("Custom rules for this test.", encoding="utf-8")
    dataset = tmp_path / "cases.jsonl"
    dataset.write_text('{"id": "c1", "input": "fix: x"}', encoding="utf-8")
    case = EvalCase(id="c1", input="fix: x", golden=None)

    generate([case], FakeSUT(), tmp_path / "run", task="commit_extraction", dataset=dataset,
             rules_path=rules, output_schema=OUTPUT_SCHEMA)

    meta = json.loads((tmp_path / "run" / "meta.json").read_text(encoding="utf-8"))
    assert meta["system"] == "Custom rules for this test."
    assert meta["rules_path"] == rules.as_posix()
    assert len(meta["rules_sha256"]) == 64


def test_default_rules_file_exists():
    assert RULES_PATH.is_file()

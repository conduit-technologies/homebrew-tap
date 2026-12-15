"""Exercise public-tap workflow trust and explicit native-allocation boundaries."""
import ast
import copy
import itertools
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

WORKFLOW = Path(__file__).resolve().parents[1] / ".github/workflows/maccurrent-cask-pilot.yml"


def load_workflow(source=None):
    # Use Ruby's standard YAML parser rather than installing a parser in CI.
    result = subprocess.run(["ruby", "-rjson", "-ryaml", "-e",
                             'data=YAML.safe_load(STDIN.read); data["on"]=data.delete(true) if data.key?(true); puts JSON.generate(data)' ],
                            input=WORKFLOW.read_text() if source is None else source, capture_output=True, text=True, check=True)
    return json.loads(result.stdout)


def condition_matches(condition, event, native, distribution):
    expression = condition.strip().removeprefix("${{").removesuffix("}}")
    for key, value in {"github.event_name": event, "inputs.native_intel": native,
                       "inputs.qualify_distribution": distribution}.items():
        expression = expression.replace(key, repr(value))
    expression = re.sub(r"\btrue\b", "True", expression)
    expression = re.sub(r"\bfalse\b", "False", expression)
    expression = expression.replace("&&", " and ").replace("||", " or ").strip()
    parsed = ast.parse(expression, mode="eval")
    allowed = (ast.Expression, ast.BoolOp, ast.Compare, ast.Constant, ast.And, ast.Or, ast.Eq, ast.NotEq)
    if any(not isinstance(node, allowed) for node in ast.walk(parsed)):
        raise ValueError("Unsupported allocation condition")
    return bool(eval(compile(parsed, "<workflow-condition>", "eval"), {"__builtins__": {}}, {}))


def validate_public_workflow(workflow):
    # Psych treats YAML 1.1's unquoted `on` as true; JSON serialises that key.
    events = workflow.get("on", workflow.get("true"))
    if not isinstance(events, dict) or set(events) != {"workflow_dispatch"}:
        raise ValueError("Native qualification must be explicitly dispatched")
    inputs = events["workflow_dispatch"]["inputs"]
    for key in ["approved_sha", "target_version"]:
        if inputs.get(key, {}).get("required") is not True:
            raise ValueError("Exact source and target inputs must be required")
    for key in ["native_intel", "qualify_distribution"]:
        if inputs.get(key, {}).get("default") is not False:
            raise ValueError("Native compute must remain opt-in")
    if workflow.get("permissions") != {"contents": "read"}:
        raise ValueError("The public tap token must stay read-only")
    jobs = workflow.get("jobs", {})
    if set(jobs) != {"intel", "distribution"} or any(job.get("runs-on") != "macos-15-intel" for job in jobs.values()):
        raise ValueError("Only disposable native Intel qualification may allocate compute")
    dependencies = jobs["distribution"].get("needs")
    if dependencies != "intel" and dependencies != ["intel"]:
        raise ValueError("Distribution qualification must depend on the checked Intel source")
    for event, native, distribution in itertools.product(["workflow_dispatch", "pull_request", "push", "schedule"], [False, True], [False, True]):
        if condition_matches(jobs["intel"]["if"], event, native, distribution) != (event == "workflow_dispatch" and native):
            raise ValueError("Intel admission bypasses explicit native dispatch")
        if condition_matches(jobs["distribution"]["if"], event, native, distribution) != (event == "workflow_dispatch" and distribution):
            raise ValueError("Distribution admission bypasses explicit dispatch")
    for job in jobs.values():
        if job.get("permissions", {"contents": "read"}) != {"contents": "read"}:
            raise ValueError("Jobs cannot widen the read-only workflow token")
        for step in job["steps"]:
            if step.get("uses", "").startswith("actions/checkout@"):
                if step.get("with", {}).get("ref") != "${{ github.sha }}" or step["with"].get("persist-credentials") is not False:
                    raise ValueError("Source checkout must retain exact SHA and read-only credential isolation")


class WorkflowAdmissionTests(unittest.TestCase):
    def test_public_tap_has_only_explicit_disposable_native_intel_qualification(self):
        validate_public_workflow(load_workflow())

    def test_pr_events_persistent_runners_and_bypassed_native_opt_in_are_rejected(self):
        workflow = load_workflow()
        mutations = []
        candidate = copy.deepcopy(workflow)
        candidate.get("on", candidate.get("true"))["pull_request"] = {}
        mutations.append(candidate)
        for runner in [["self-hosted", "macOS", "ARM64"], "ubuntu-latest"]:
            candidate = copy.deepcopy(workflow)
            candidate["jobs"]["intel"]["runs-on"] = runner
            mutations.append(candidate)
        candidate = copy.deepcopy(workflow)
        candidate["jobs"]["intel"]["if"] += " || true"
        mutations.append(candidate)
        candidate = copy.deepcopy(workflow)
        candidate["jobs"]["distribution"].pop("needs")
        mutations.append(candidate)
        for candidate in mutations:
            with self.subTest(candidate=candidate), self.assertRaises(ValueError):
                validate_public_workflow(candidate)

    def test_multiline_dynamic_and_added_runner_paths_cannot_escape_semantic_checks(self):
        source = WORKFLOW.read_text()
        for runner in ["    runs-on:\n      - self-hosted\n      - macOS", "    runs-on: ${{ fromJSON(vars.RUNNERS) }}"]:
            candidate = source.replace("    runs-on: macos-15-intel", runner, 1)
            with self.subTest(runner=runner), self.assertRaises(ValueError):
                validate_public_workflow(load_workflow(candidate))
        candidate = load_workflow()
        candidate["jobs"]["extra"] = {"runs-on": ["self-hosted", "macOS"], "steps": []}
        with self.assertRaises(ValueError):
            validate_public_workflow(candidate)
        candidate = load_workflow()
        candidate["permissions"] = {"contents": "write"}
        with self.assertRaises(ValueError):
            validate_public_workflow(candidate)

    def test_source_and_version_input_checks_execute_before_any_checkout(self):
        first_step = load_workflow()["jobs"]["intel"]["steps"][0]
        self.assertNotIn("uses", first_step)
        self.assertEqual(first_step["env"]["APPROVED_SHA"], "${{ inputs.approved_sha }}")
        baseline = {"PATH": os.environ["PATH"], "APPROVED_SHA": "a" * 40, "GITHUB_SHA": "a" * 40,
                    "TARGET_VERSION": "1.2.0.104", "OLDER_VERSION": "1.2.0.68", "NATIVE_INTEL": "true",
                    "QUALIFY_DISTRIBUTION": "true", "PYTHONDONTWRITEBYTECODE": "1"}
        for changes, expected_success in [({}, True), ({"APPROVED_SHA": "b" * 40}, False),
                                          ({"APPROVED_SHA": "main"}, False), ({"TARGET_VERSION": "../latest"}, False),
                                          ({"NATIVE_INTEL": "false"}, False)]:
            with self.subTest(changes=changes), tempfile.TemporaryDirectory() as temporary:
                result = subprocess.run(["/bin/bash", "-e", "-o", "pipefail", "-c", first_step["run"]],
                                        env={**baseline, **changes}, cwd=temporary, capture_output=True, text=True)
                self.assertEqual(result.returncode == 0, expected_success, result.stderr)


if __name__ == "__main__":
    unittest.main()

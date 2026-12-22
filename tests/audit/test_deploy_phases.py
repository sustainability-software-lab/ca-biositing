"""Tests for the two-phase deploy: infra first, webservice after migrations."""

from __future__ import annotations

import importlib
import sys
from types import ModuleType, SimpleNamespace
from typing import Any

import pytest
import yaml

from tests.audit.test_gcp_dashboard_iam import REPO_ROOT, _install_pulumi_mocks

WEBSERVICE_URN = (
    "urn:pulumi:staging::ca-biositing-infrastructure"
    "::gcp:cloudrunv2/service:Service::webservice"
)


class FakeStack:
    def __init__(self) -> None:
        self.name = "staging"
        self.up_calls: list[dict[str, Any]] = []

    def refresh(self, **kwargs: Any) -> None:
        pass

    def up(self, **kwargs: Any) -> SimpleNamespace:
        self.up_calls.append(kwargs)
        return SimpleNamespace(summary=None)


def _import_deploy(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    _install_pulumi_mocks(monkeypatch, deploy_env="staging")
    stubs = {
        "apis": ["enable_apis"],
        "artifact_registry": ["create_artifact_registry", "create_quayio_registry"],
        "storage": ["create_storage_resources"],
        "networking": ["create_cloud_nat"],
        "cloud_run": ["create_cloud_run_resources"],
    }
    for stub_name, attrs in stubs.items():
        stub = ModuleType(stub_name)
        for attr in attrs:
            setattr(stub, attr, None)
        monkeypatch.setitem(sys.modules, stub_name, stub)
    monkeypatch.delitem(sys.modules, "deploy", raising=False)
    return importlib.import_module("deploy")


def _run(monkeypatch: pytest.MonkeyPatch, command: str) -> FakeStack:
    deploy_mod = _import_deploy(monkeypatch)
    stack = FakeStack()
    monkeypatch.setattr(deploy_mod, "get_stack", lambda: stack)
    monkeypatch.setattr(sys, "argv", ["deploy.py", command])
    deploy_mod.main()
    return stack


def test_webservice_urn(monkeypatch: pytest.MonkeyPatch) -> None:
    deploy_mod = _import_deploy(monkeypatch)
    assert deploy_mod.webservice_urn("staging") == WEBSERVICE_URN


def test_up_infra_excludes_webservice_and_dependents(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    stack = _run(monkeypatch, "up-infra")
    assert len(stack.up_calls) == 1
    assert stack.up_calls[0]["exclude"] == [WEBSERVICE_URN]
    assert stack.up_calls[0]["exclude_dependents"] is True


def test_up_applies_everything(monkeypatch: pytest.MonkeyPatch) -> None:
    stack = _run(monkeypatch, "up")
    assert len(stack.up_calls) == 1
    assert "exclude" not in stack.up_calls[0]
    assert "exclude_dependents" not in stack.up_calls[0]


def _step_index(steps: list[dict[str, Any]], needle: str) -> int:
    return next(i for i, s in enumerate(steps) if needle in s.get("run", ""))


@pytest.mark.parametrize("env", ["staging", "production"])
def test_workflow_applies_webservice_after_migrations(env: str) -> None:
    workflow = yaml.safe_load(
        (REPO_ROOT / ".github" / "workflows" / f"deploy-{env}.yml").read_text()
    )
    jobs = workflow["jobs"]

    infra_runs = [s.get("run", "") for s in jobs["deploy-infrastructure"]["steps"]]
    assert "pixi run -e deployment cloud-deploy-infra-direct" in infra_runs
    assert not any(r.endswith(" cloud-deploy-direct") for r in infra_runs)

    update = jobs["update-services"]
    assert "run-migrations" in update["needs"]
    steps = update["steps"]
    assert _step_index(steps, "install-pulumi") < _step_index(
        steps, "cloud-deploy-direct"
    )
    assert _step_index(steps, "cloud-deploy-direct") < _step_index(
        steps, "cloud-update-services"
    )


PULUMI_TASKS = ("cloud-plan-direct", "cloud-deploy-infra-direct", "cloud-deploy-direct")
MOUNT_FLAGS = ("MCP_GOOGLE_OAUTH_CONFIGURED", "WORKOS_CONFIGURED")


@pytest.mark.parametrize("env", ["staging", "production"])
def test_preview_and_deploy_read_the_same_per_stack_flags(env: str) -> None:
    """Preview jobs have no GitHub environment, so mount flags must be repo-level.

    Each Pulumi step (preview and both deploy phases) must read the same
    stack-specific repository variable, or the preview diff would differ
    from what the deploy applies.
    """
    workflow = yaml.safe_load(
        (REPO_ROOT / ".github" / "workflows" / f"deploy-{env}.yml").read_text()
    )
    pulumi_steps = [
        (name, step)
        for name, job in workflow["jobs"].items()
        for step in job.get("steps", [])
        if any(str(step.get("run", "")).endswith(t) for t in PULUMI_TASKS)
    ]
    assert {name for name, _ in pulumi_steps} >= {
        "preview",
        "deploy-infrastructure",
        "update-services",
    }
    assert "environment" not in workflow["jobs"]["preview"]
    for name, step in pulumi_steps:
        for flag in MOUNT_FLAGS:
            assert step["env"][flag] == f"${{{{ vars.{flag}_{env.upper()} }}}}", (
                f"{name}: {flag}"
            )


def test_pulumi_docker_passes_workos_flag() -> None:
    script = (REPO_ROOT / "scripts" / "pulumi-docker.sh").read_text()
    assert "-e WORKOS_CONFIGURED \\" in script

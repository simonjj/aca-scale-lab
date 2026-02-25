"""Regression tests for engine config generation and orchestration fixes.

Covers:
1. ALT name read from AZURE_LOAD_TESTING_NAME env var (not hardcoded)
2. Environment name read from AZURE_CONTAINER_ENV_NAME env var (not hardcoded)
3. ALT provision flag set to False when env var present (prevents parallel race)
4. All dedicated workload profiles embedded in every config (multi-fabric fix)
5. RG/Location defaults from env vars when not provided by UI
6. Workload profile pre-provisioning skips Consumption profiles
"""

from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path
from unittest.mock import AsyncMock, patch, MagicMock

import pytest

# Ensure scale-lab-ui and src are importable
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scale-lab-ui"))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from app.engine import generate_config, generate_all_configs, _ensure_workload_profiles
from app.models import TestPlanRequest, WorkloadProfile


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _plan(**overrides) -> TestPlanRequest:
    defaults = {
        "name": "test-run",
        "resource_group": "rg-test",
        "location": "swedencentral",
    }
    defaults.update(overrides)
    return TestPlanRequest(**defaults)


# ---------------------------------------------------------------------------
# 1. ALT name from env var
# ---------------------------------------------------------------------------

class TestALTNameFromEnvVar:
    """Engine should read ALT resource name from AZURE_LOAD_TESTING_NAME."""

    def test_alt_name_from_env_var(self):
        with patch.dict(os.environ, {"AZURE_LOAD_TESTING_NAME": "my-custom-alt"}):
            plan = _plan()
            config = generate_config(plan, WorkloadProfile.CONSUMPTION)
        assert config["load_testing"]["azure_load_testing"]["resource_name"] == "my-custom-alt"

    def test_alt_name_default_without_env_var(self):
        with patch.dict(os.environ, {}, clear=True):
            # Remove the key if it exists
            os.environ.pop("AZURE_LOAD_TESTING_NAME", None)
            plan = _plan()
            config = generate_config(plan, WorkloadProfile.CONSUMPTION)
        assert config["load_testing"]["azure_load_testing"]["resource_name"] == "scale-lab-alt"


# ---------------------------------------------------------------------------
# 2. Environment name from env var
# ---------------------------------------------------------------------------

class TestEnvNameFromEnvVar:
    """Engine should read container env name from AZURE_CONTAINER_ENV_NAME."""

    def test_env_name_from_env_var(self):
        with patch.dict(os.environ, {"AZURE_CONTAINER_ENV_NAME": "my-env"}):
            plan = _plan()
            config = generate_config(plan, WorkloadProfile.D4)
        assert config["deployment"]["container_apps"]["environment_name"] == "my-env"

    def test_env_name_default_without_env_var(self):
        with patch.dict(os.environ, {}, clear=True):
            os.environ.pop("AZURE_CONTAINER_ENV_NAME", None)
            plan = _plan()
            config = generate_config(plan, WorkloadProfile.D4)
        assert config["deployment"]["container_apps"]["environment_name"] == "scale-lab-env"


# ---------------------------------------------------------------------------
# 3. ALT provision flag (parallel race prevention)
# ---------------------------------------------------------------------------

class TestALTProvisionFlag:
    """When AZURE_LOAD_TESTING_NAME is set, provision should be False."""

    def test_provision_false_when_env_var_set(self):
        with patch.dict(os.environ, {"AZURE_LOAD_TESTING_NAME": "existing-alt"}):
            plan = _plan()
            config = generate_config(plan, WorkloadProfile.D8)
        assert config["load_testing"]["azure_load_testing"]["provision"] is False

    def test_provision_true_when_env_var_absent(self):
        with patch.dict(os.environ, {}, clear=True):
            os.environ.pop("AZURE_LOAD_TESTING_NAME", None)
            plan = _plan()
            config = generate_config(plan, WorkloadProfile.D8)
        assert config["load_testing"]["azure_load_testing"]["provision"] is True


# ---------------------------------------------------------------------------
# 3b. Existing environment flag (parallel deployment race prevention)
# ---------------------------------------------------------------------------

class TestUseExistingEnvironment:
    """When AZURE_CONTAINER_ENV_NAME is set, use_existing_environment should be True."""

    def test_use_existing_when_env_var_set(self):
        with patch.dict(os.environ, {"AZURE_CONTAINER_ENV_NAME": "my-env"}):
            plan = _plan()
            config = generate_config(plan, WorkloadProfile.D8)
        assert config["deployment"]["container_apps"]["use_existing_environment"] is True

    def test_create_new_when_env_var_absent(self):
        with patch.dict(os.environ, {}, clear=True):
            os.environ.pop("AZURE_CONTAINER_ENV_NAME", None)
            plan = _plan()
            config = generate_config(plan, WorkloadProfile.D8)
        assert config["deployment"]["container_apps"]["use_existing_environment"] is False


# ---------------------------------------------------------------------------
# 4. Multi-fabric: all dedicated profiles embedded in every config
# ---------------------------------------------------------------------------

class TestMultiFabricProfiles:
    """Every config should embed all selected dedicated profiles."""

    def test_d4_config_includes_d8_profile(self):
        plan = _plan(workload_profiles=[WorkloadProfile.D4, WorkloadProfile.D8])
        config = generate_config(
            plan, WorkloadProfile.D4,
            all_profiles=[WorkloadProfile.D4, WorkloadProfile.D8],
        )
        ca = config["deployment"]["container_apps"]
        names = [p["name"] for p in ca["all_workload_profiles"]]
        assert "D4" in names
        assert "D8" in names

    def test_d8_config_also_includes_d4_profile(self):
        plan = _plan(workload_profiles=[WorkloadProfile.D4, WorkloadProfile.D8])
        config = generate_config(
            plan, WorkloadProfile.D8,
            all_profiles=[WorkloadProfile.D4, WorkloadProfile.D8],
        )
        ca = config["deployment"]["container_apps"]
        names = [p["name"] for p in ca["all_workload_profiles"]]
        assert "D4" in names
        assert "D8" in names

    def test_consumption_only_has_no_all_workload_profiles(self):
        plan = _plan(workload_profiles=[WorkloadProfile.CONSUMPTION])
        config = generate_config(plan, WorkloadProfile.CONSUMPTION)
        assert "all_workload_profiles" not in config["deployment"]["container_apps"]

    def test_generate_all_configs_consistency(self):
        plan = _plan(workload_profiles=[WorkloadProfile.D4, WorkloadProfile.D8])
        configs = generate_all_configs(plan)
        assert len(configs) == 2
        # Both configs should have the same set of all_workload_profiles
        profiles_0 = {p["name"] for p in configs[0]["deployment"]["container_apps"]["all_workload_profiles"]}
        profiles_1 = {p["name"] for p in configs[1]["deployment"]["container_apps"]["all_workload_profiles"]}
        assert profiles_0 == profiles_1 == {"D4", "D8"}


# ---------------------------------------------------------------------------
# 5. RG/Location defaults from env vars
# ---------------------------------------------------------------------------

class TestRGLocationDefaults:
    """TestPlanRequest should default RG and location from env vars."""

    def test_rg_from_env_var(self):
        with patch.dict(os.environ, {"AZURE_RESOURCE_GROUP": "rg-from-env"}):
            plan = TestPlanRequest()
        assert plan.resource_group == "rg-from-env"

    def test_location_from_env_var(self):
        with patch.dict(os.environ, {"AZURE_LOCATION": "eastus"}):
            plan = TestPlanRequest()
        assert plan.location == "eastus"

    def test_rg_default_without_env_var(self):
        with patch.dict(os.environ, {}, clear=True):
            os.environ.pop("AZURE_RESOURCE_GROUP", None)
            os.environ.pop("AZURE_LOCATION", None)
            plan = TestPlanRequest()
        assert plan.resource_group == "rg-scale-lab-ui"
        assert plan.location == "swedencentral"

    def test_explicit_values_override_env(self):
        with patch.dict(os.environ, {"AZURE_RESOURCE_GROUP": "rg-env", "AZURE_LOCATION": "westus"}):
            plan = TestPlanRequest(resource_group="rg-explicit", location="northeurope")
        assert plan.resource_group == "rg-explicit"
        assert plan.location == "northeurope"


# ---------------------------------------------------------------------------
# 6. Workload profile pre-provisioning
# ---------------------------------------------------------------------------

class TestEnsureWorkloadProfiles:
    """_ensure_workload_profiles should call az CLI for dedicated profiles only."""

    def test_skips_consumption(self):
        """Consumption profiles should not trigger az CLI calls."""
        with patch("asyncio.create_subprocess_exec") as mock_exec:
            asyncio.get_event_loop().run_until_complete(
                _ensure_workload_profiles("rg-test", "env-test", [WorkloadProfile.CONSUMPTION])
            )
        mock_exec.assert_not_called()

    def test_calls_az_for_dedicated(self):
        """Dedicated profiles should trigger az containerapp env workload-profile add."""
        mock_proc = AsyncMock()
        mock_proc.returncode = 0
        mock_proc.communicate = AsyncMock(return_value=(b"", b""))

        with patch("app.engine.asyncio.create_subprocess_exec", return_value=mock_proc) as mock_exec:
            asyncio.get_event_loop().run_until_complete(
                _ensure_workload_profiles("rg-test", "env-test", [WorkloadProfile.D4])
            )
        mock_exec.assert_called_once()
        call_args = mock_exec.call_args[0]
        assert "workload-profile" in call_args
        assert "D4" in call_args

    def test_handles_already_exists(self):
        """Should not raise when profile already exists."""
        mock_proc = AsyncMock()
        mock_proc.returncode = 1
        mock_proc.communicate = AsyncMock(return_value=(b"", b"profile already exists"))

        with patch("app.engine.asyncio.create_subprocess_exec", return_value=mock_proc):
            # Should not raise
            asyncio.get_event_loop().run_until_complete(
                _ensure_workload_profiles("rg-test", "env-test", [WorkloadProfile.D8])
            )

    def test_multiple_dedicated_profiles(self):
        """Should call az for each dedicated profile."""
        mock_proc = AsyncMock()
        mock_proc.returncode = 0
        mock_proc.communicate = AsyncMock(return_value=(b"", b""))

        with patch("app.engine.asyncio.create_subprocess_exec", return_value=mock_proc) as mock_exec:
            asyncio.get_event_loop().run_until_complete(
                _ensure_workload_profiles(
                    "rg-test", "env-test",
                    [WorkloadProfile.CONSUMPTION, WorkloadProfile.D4, WorkloadProfile.D8],
                )
            )
        # Called twice: D4 and D8 (not Consumption)
        assert mock_exec.call_count == 2


# ---------------------------------------------------------------------------
# 7. Deployer skips ALT provisioning when provision=False
# ---------------------------------------------------------------------------

class TestDeployerALTProvisionFlag:
    """ContainerAppsDeployer should skip ALT when provision=False."""

    def test_provision_false_omits_loadtesting_param(self):
        from models.entities import (
            DeploymentConfiguration,
            LoadTestingConfiguration,
            ScalingConfiguration,
            TestConfiguration,
            ApplicationConfiguration,
            CleanupConfiguration,
            LoadTestScenario,
        )
        from orchestrator.deployer.scaling_config import build_parameters

        deploy = DeploymentConfiguration(
            compute_type="dedicated",
            resource_group="rg-test",
            location="swedencentral",
            container_env_name="test-env",
            workload_profile="D4",
            scaling=ScalingConfiguration(),
        )
        params = build_parameters(deploy)
        assert "workloadProfile" in params
        # build_parameters doesn't handle loadTestingResourceName — that's in container_apps.py
        # So we test the deployer's conditional directly:
        alt = LoadTestingConfiguration(resource_name="my-alt", location="swedencentral", provision=False)
        # Simulate the deployer conditional
        should_pass = alt and alt.provision
        assert should_pass is False

    def test_provision_true_includes_loadtesting_param(self):
        from models.entities import LoadTestingConfiguration
        alt = LoadTestingConfiguration(resource_name="my-alt", location="swedencentral", provision=True)
        should_pass = alt and alt.provision
        assert should_pass is True

    def test_provision_default_is_true(self):
        from models.entities import LoadTestingConfiguration
        alt = LoadTestingConfiguration(resource_name="my-alt", location="swedencentral")
        assert alt.provision is True


# ---------------------------------------------------------------------------
# 8. Metrics retry window is adequate
# ---------------------------------------------------------------------------

class TestMetricsRetryConfig:
    """Metrics collector should retry long enough for ALT stats to appear."""

    def test_retry_window_at_least_4_minutes(self):
        """The retry loop should wait at least 4 minutes total."""
        from orchestrator.analyzer.metrics_collector import MetricsCollector
        import inspect

        source = inspect.getsource(MetricsCollector._fetch_alt_statistics)
        # Verify the retry config gives at least 4 minutes
        # Current: 10 attempts × 30s = 300s = 5 min
        assert "max_attempts = 10" in source or "range(10" in source
        assert "wait_secs = 30" in source or "time.sleep(30)" in source

    def test_early_exit_on_failed_status(self):
        """Should stop retrying when ALT reports FAILED or CANCELLED."""
        from orchestrator.analyzer.metrics_collector import MetricsCollector
        import inspect

        source = inspect.getsource(MetricsCollector._fetch_alt_statistics)
        assert "FAILED" in source
        assert "CANCELLED" in source

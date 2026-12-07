"""Targeted offline checks; never import a real API or connect to MongoDB."""
import builtins
from dataclasses import replace
import json
import os
from pathlib import Path
import re
import runpy
import sys
from types import ModuleType
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
from developer_config import DeveloperSettings


class VercelPreparationChecks(unittest.TestCase):
    def select(self, service, **environment):
        modules = {}
        applications = {}
        for name in ("api", "api.company", "api.developer"):
            module = ModuleType(name)
            module.__path__ = []
            modules[name] = module
        for name in ("api.company.app", "api.developer.wsgi"):
            module = ModuleType(name)
            applications[name] = module.app = object()
            modules[name] = module
        values = {"VERCEL": "1", "APP_ENV": "production", "DEVELOPER_PROFILE": "production"}
        if service is not None:
            values["IRASETH_VERCEL_SERVICE"] = service
        values.update(environment)
        imported = []
        original_import = builtins.__import__

        def record(name, *args, **kwargs):
            imported.append(name)
            return original_import(name, *args, **kwargs)

        with patch.dict(os.environ, values, clear=True), patch.dict(sys.modules, modules):
            with patch("builtins.__import__", side_effect=record):
                result = runpy.run_path(str(ROOT / "app.py"))
        return result["app"], applications, imported

    def test_company_imports_only_company(self):
        app, applications, imported = self.select("company")
        self.assertIs(app, applications["api.company.app"])
        self.assertFalse(any(name.startswith("api.developer") for name in imported))

    def test_developer_imports_only_developer(self):
        app, applications, imported = self.select("developer")
        self.assertIs(app, applications["api.developer.wsgi"])
        self.assertFalse(any(name.startswith("api.company") for name in imported))

    def test_selector_rejects_unsafe_profiles_and_missing_service(self):
        cases = [(None, {}), ("unknown", {}), ("company", {"APP_ENV": "development"}),
                 ("developer", {"DEVELOPER_PROFILE": "local"}), ("company", {"VERCEL": "0"})]
        for service, environment in cases:
            with self.subTest(service=service, environment=environment):
                with self.assertRaises(RuntimeError):
                    self.select(service, **environment)

    def test_vercel_configuration_does_not_read_private_dotenv(self):
        with patch.dict(os.environ, {"VERCEL": "1"}, clear=True):
            with patch("dotenv.load_dotenv") as load:
                runpy.run_path(str(ROOT / "backend/config.py"))
                load.assert_not_called()

    def test_ordinary_configuration_keeps_dotenv_workflow(self):
        with patch.dict(os.environ, {}, clear=True):
            with patch("dotenv.load_dotenv") as load:
                runpy.run_path(str(ROOT / "backend/config.py"))
                load.assert_called_once_with()

    def test_developer_pool_configuration_defaults_and_rejects_invalid_bounds(self):
        required = ("PROFILE", "MONGO_URI", "CONTROL_DB", "COMPANY_DB", "ENVIRONMENT", "ORIGIN",
                    "RP_ID", "OPERATOR_SUBJECT", "GATEWAY_SUBJECT", "GATEWAY_ISSUER", "GATEWAY_KEY",
                    "CSRF_KEY", "ACTIVATION_ORIGIN")
        values = {"DEVELOPER_" + key: "offline-fixture" for key in required}
        # Other security validation is outside this focused settings parsing check.
        with patch.object(DeveloperSettings, "validate"):
            default = DeveloperSettings.from_environment(values)
            configured = DeveloperSettings.from_environment({**values, "DEVELOPER_MONGO_MAX_POOL_SIZE": "10",
                                                              "DEVELOPER_MONGO_MIN_POOL_SIZE": "0"})
        self.assertEqual((default.mongo_max_pool_size, default.mongo_min_pool_size), (100, 0))
        self.assertEqual((configured.mongo_max_pool_size, configured.mongo_min_pool_size), (10, 0))
        for maximum, minimum in ((0, 0), (10, -1), (10, 11)):
            with self.subTest(maximum=maximum, minimum=minimum):
                with self.assertRaisesRegex(ValueError, "Developer MongoDB pools"):
                    replace(configured, mongo_max_pool_size=maximum, mongo_min_pool_size=minimum).validate()
        with self.assertRaises(ValueError):
            DeveloperSettings.from_environment({**values, "DEVELOPER_MONGO_MAX_POOL_SIZE": "invalid"})

    def test_portal_spa_does_not_mask_missing_gateway(self):
        configuration = json.loads((ROOT / "developer-admin/vercel.json").read_text())
        pattern = re.compile(configuration["rewrites"][0]["source"])
        for path in ("/", "/login", "/security", "/developer-apiary"):
            self.assertIsNotNone(pattern.fullmatch(path), path)
        for path in ("/developer-api", "/developer-api/", "/developer-api/auth/context"):
            self.assertIsNone(pattern.fullmatch(path), path)


if __name__ == "__main__":
    unittest.main(verbosity=2)

"""ILDE — تحميل السياسات والقواعد من ملفات YAML."""

from __future__ import annotations

import os
from typing import Any, Dict
import yaml


POLICY_DIR = os.getenv("ILDE_POLICY_DIR", os.path.join(os.path.dirname(__file__), "..", "..", "policies"))


class PolicyManager:
    def __init__(self, policy_dir: str = POLICY_DIR):
        self.policy_dir = policy_dir
        self._cache: Dict[str, Any] = {}

    def _load(self, name: str) -> Any:
        if name in self._cache:
            return self._cache[name]
        path = os.path.join(self.policy_dir, f"{name}.yaml")
        if not os.path.exists(path):
            path = os.path.join(self.policy_dir, f"{name}.yml")
        with open(path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
        self._cache[name] = data
        return data

    def services(self) -> Dict[str, Any]:
        return self._load("services")

    def markets(self) -> Dict[str, Any]:
        return self._load("markets")

    def languages(self) -> Dict[str, Any]:
        return self._load("languages")

    def exclusions(self) -> Dict[str, Any]:
        return self._load("exclusions")

    def connectors(self) -> Dict[str, Any]:
        return self._load("connectors")

    def service_keys(self) -> list[str]:
        svc = self.services()
        return [s["key"] for s in svc.get("enabled", [])]

    def is_market_excluded(self, market: str) -> bool:
        mk = self.markets()
        for pat in mk.get("excluded", []):
            if pat.get("code") == market:
                return True
        return False

    def is_language_excluded(self, lang: str) -> bool:
        lg = self.languages()
        for ex in lg.get("excluded", []):
            if ex.get("code") == lang:
                return True
        return False

    def is_platform_excluded(self, domain: str) -> bool:
        ex = self.exclusions()
        for p in ex.get("platforms", []):
            if p in domain:
                return True
        return False

    def to_public(self) -> Dict[str, Any]:
        """إعدادات عامة آمنة للعرض في الواجهة."""
        return {
            "services": self.services(),
            "markets": self.markets(),
            "languages": self.languages(),
            "exclusions": self.exclusions(),
            "connectors": self.connectors(),
        }

"""ILDE — تحميل وإدارة السياسات والقواعد من ملفات YAML."""

from __future__ import annotations

import os
from typing import Any, Dict, List
import yaml


POLICY_DIR = os.getenv("ILDE_POLICY_DIR",
                       os.path.join(os.path.dirname(__file__), "..", "..", "policies"))


class PolicyManager:
    def __init__(self, policy_dir: str = POLICY_DIR):
        self.policy_dir = policy_dir
        self._cache: Dict[str, Any] = {}

    def _load(self, name: str) -> Any:
        if name in self._cache:
            return self._cache[name]
        for ext in ("yaml", "yml"):
            path = os.path.join(self.policy_dir, f"{name}.{ext}")
            if os.path.exists(path):
                with open(path, "r", encoding="utf-8") as f:
                    data = yaml.safe_load(f) or {}
                self._cache[name] = data
                return data
        raise FileNotFoundError(f"policy file not found: {name}")

    def reload(self) -> None:
        self._cache.clear()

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

    def engine(self) -> Dict[str, Any]:
        return self._load("engine")

    def service_keys(self) -> List[str]:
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
            if p and p in domain:
                return True
        return False

    def is_category_excluded(self, text: str) -> bool:
        """فحص النص ضد أنماط الفئات المستبعدة."""
        text_l = (text or "").lower()
        ex = self.exclusions()
        for cat in ex.get("categories", []):
            for pat in cat.get("patterns", []):
                if pat and pat.lower() in text_l:
                    return True
        return False

    def is_intermediary_excluded(self, text: str) -> bool:
        text_l = (text or "").lower()
        ex = self.exclusions()
        for cat in ex.get("intermediaries", []):
            for pat in cat.get("patterns", []):
                if pat and pat.lower() in text_l:
                    return True
        return False

    def to_public(self) -> Dict[str, Any]:
        """إعدادات عامة آمنة للعرض في الواجهة."""
        svc = self.services()
        return {
            "services": svc.get("services", svc),
            "markets": self.markets(),
            "languages": self.languages(),
            "exclusions": self.exclusions(),
            "connectors": self.connectors(),
            "engine": self.engine(),
        }

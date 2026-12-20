"""ILDE — إعدادات الاختبار 통합."""

import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "services", "orchestrator"))


class FakeStore:
    def __init__(self):
        self.origins = {}
        self.leads = {}
        self.events = []

    def upsert_origin(self, o):
        self.origins[o.origin_id] = o.to_dict()

    def get_origins(self, active_only=True):
        return list(self.origins.values())

    def get_origin(self, origin_id):
        return self.origins.get(origin_id)

    def upsert_instance(self, inst):
        pass

    def get_instances(self, origin_id=None):
        return []

    def upsert_branch(self, b):
        pass

    def get_branches(self, instance_id=None):
        return []

    def upsert_endpoint(self, e):
        pass

    def get_endpoints(self, branch_id=None):
        return []

    def insert_event(self, ev):
        self.events.append(ev.to_dict())
        return True

    def get_recent_events(self, limit=50):
        return list(self.events)[-limit:]

    def upsert_lead(self, lead):
        self.leads[lead.lead_id] = lead.to_dict()

    def get_leads(self, status=None, limit=100):
        items = list(self.leads.values())
        if status:
            items = [l for l in items if l["status"] == status]
        return items[:limit]

    def get_lead(self, lead_id):
        return self.leads.get(lead_id)

    def update_lead_status(self, lead_id, status):
        if lead_id in self.leads:
            self.leads[lead_id]["status"] = status
            return True
        return False

    def set_state(self, key, value):
        pass

    def get_state(self, key):
        return None

    def stats(self):
        return {
            "origins": len(self.origins),
            "instances": 0,
            "branches": 0,
            "endpoints": 0,
            "collected_events": len(self.events),
            "qualified_leads": len(self.leads),
            "leads_by_status": {},
        }


@pytest.fixture
def client(monkeypatch):
    from fastapi.testclient import TestClient  # noqa: WPS433
    import app as app_module  # noqa: WPS433
    from app import app  # noqa: WPS433
    fake = FakeStore()
    app_module.store = fake
    return TestClient(app), fake

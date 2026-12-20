"""ILDE — إعدادات الاختبار 통합."""

import sys
import os
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "services", "orchestrator"))


@pytest.fixture(autouse=True)
def reset_modules():
    """إعادة تحميل الوحدات بين الاختبارات لتجنب تسرب الحالة."""
    yield

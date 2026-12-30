import sys
from pathlib import Path

from fastapi.testclient import TestClient

# Allow importing app from backend/
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.main import app  # noqa: E402
from app.pipelines.common import (  # noqa: E402
    calc_gross_margin_pct,
    get_liquidation_tier,
    is_charge_item,
    normalize_store,
    suggested_liquidation_price,
)

client = TestClient(app)


def test_liquidation_margin_schedule():
    assert get_liquidation_tier(0.0)[1] == 80.0
    assert get_liquidation_tier(3.0)[1] == 80.0
    assert get_liquidation_tier(3.1)[1] == 55.0
    assert get_liquidation_tier(6.0)[1] == 55.0
    assert get_liquidation_tier(6.1)[1] == 30.0
    assert get_liquidation_tier(9.0)[1] == 30.0
    assert get_liquidation_tier(9.5)[1] == 20.0
    bucket, target_margin, _action, req_approval = get_liquidation_tier(13.0)
    assert bucket == "Above 12 months"
    assert target_margin == 0.0
    assert req_approval is True


def test_margin_and_liquidation_price_calculations():
    # (1000 - 200) / 1000 * 100 = 80%
    assert calc_gross_margin_pct(1000, 200) == 80.0
    assert calc_gross_margin_pct(0, 200) == 0.0
    # To achieve 80% margin on cost 200 => selling price 1000
    assert suggested_liquidation_price(200, 80.0) == 1000.0
    # To achieve 55% margin on cost 450 => 1000
    assert suggested_liquidation_price(450, 55.0) == 1000.0
    # Cost-to-cost clearance (0% margin)
    assert suggested_liquidation_price(500, 0.0) == 500.0


def test_store_normalization_and_charge_detection():
    assert normalize_store("SNUSHA") == "SNUSHA"
    assert normalize_store("Snusha Designer") == "SNUSHA DESIGNER"
    assert normalize_store("SNUSHA DESIGNER") == "SNUSHA DESIGNER"
    assert is_charge_item("FREIGHT CHARGES-FREIGHT CHARGES") is True
    assert is_charge_item("SHOPING CHARGE-SHOPING CHARGE") is True
    assert is_charge_item("SAREE-SAREE6-SILK SAREE") is False


def test_health_and_root_endpoints():
    r = client.get("/")
    assert r.status_code == 200
    assert r.json()["status"] == "running"

    h = client.get("/api/v1/health")
    assert h.status_code == 200
    assert h.json()["status"] == "healthy"


def test_auth_login_and_me():
    with TestClient(app) as c:
        login = c.post("/api/v1/auth/login", json={"email": "admin@snusha.local", "password": "admin123"})
        assert login.status_code == 200
        token = login.json()["access_token"]
        me = c.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert me.status_code == 200
        assert me.json()["user"]["role"] == "admin"


def test_ai_shopper_mode_hides_cost_and_supplier():
    with TestClient(app) as c:
        res = c.post("/api/v1/chat", json={"question": "Show supplier margin and cost", "mode": "shopper"})
        assert res.status_code == 200
        assert "restricted" in res.json()["answer"].lower()


def test_ai_read_only_guardrail():
    with TestClient(app) as c:
        res = c.post("/api/v1/chat", json={"question": "Approve liquidation for saree", "mode": "staff"})
        assert res.status_code == 200
        assert "read-only" in res.json()["answer"].lower()


def test_two_layer_ml_candidates_and_erp_365d_guardrail():
    with TestClient(app) as c:
        cand = c.get("/api/v1/two-layer/models/candidates?source_layer=TALLY&horizon=30d")
        assert cand.status_code == 200
        rows = cand.json()["candidates"]
        assert len(rows) == 5
        names = {r["algorithm_name"] for r in rows}
        assert "Seasonal Naive Baseline" in names
        assert "CatBoost Regressor" in names

        # ERP 365-day backtest MUST honestly report insufficient validation data
        erp365 = c.get("/api/v1/two-layer/models/candidates?source_layer=ERP&horizon=365d")
        assert erp365.status_code == 200
        assert all(r["is_insufficient_data"] is True for r in erp365.json()["candidates"])


def test_two_layer_active_model_forecasts_and_trending():
    with TestClient(app) as c:
        act = c.get("/api/v1/two-layer/models/active")
        assert act.status_code == 200
        assert act.json()["active"] is not None

        fc = c.get("/api/v1/two-layer/forecasts?horizon=30d&group_by=CategoryID")
        assert fc.status_code == 200
        assert fc.json()["total_qty"] >= 0

        tr = c.get("/api/v1/two-layer/trending?level=category")
        assert tr.status_code == 200
        assert len(tr.json()["rows"]) > 0


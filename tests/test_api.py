import os
import tempfile

os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{tempfile.mkdtemp()}/test.db"
os.environ["DATA_MODE"] = "simulator"

from fastapi.testclient import TestClient  # noqa: E402

from app.api.main import app  # noqa: E402


def test_api_flow():
    with TestClient(app) as c:
        d = c.get("/api/districts").json()
        assert len(d) == 6 and all(x["aqi"] is not None for x in d)
        assert {"color", "label", "advice", "polygon"} <= set(d[0])
        h = c.get("/api/districts/kuibyshevsky/history?hours=48").json()
        assert len(h["points"]) >= 40 and h["day_night"]["night_avg_aqi"] is not None
        assert c.get("/api/districts/nope/history").status_code == 404
        assert len(c.get("/api/stations").json()) == 12
        assert c.get("/api/grid?nx=10&ny=10").json()["nx"] == 10
        assert len(c.get("/api/scale").json()) == 6
        assert c.post("/api/feedback", json={"text": "Отлично!"}).status_code == 201
        assert c.get("/api/health").json()["status"] == "ok"

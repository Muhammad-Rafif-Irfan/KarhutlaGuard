from pathlib import Path
import csv

from fastapi import FastAPI
from pydantic import BaseModel, Field
from typing import Literal

app = FastAPI(title="KarhutlaGuard Demo API", version="0.1.0")
FIXTURE = Path(__file__).resolve().parents[2] / "data" / "demo" / "observations.csv"


class DemoRecord(BaseModel):
    id: str
    region: str
    latitude: float
    longitude: float
    day: int
    synthetic_activity_index: float
    type: Literal["synthetic_demo"] = "synthetic_demo"
    status: Literal["demo_only"] = "demo_only"


class ObservedRecord(BaseModel):
    """Schema reserved for sourced records; this demo never returns one."""
    type: Literal["observed"] = "observed"
    status: Literal["observed"] = "observed"
    source: str
    timestamp: str
    latitude: float
    longitude: float


class PredictedRecord(BaseModel):
    type: Literal["predicted"] = "predicted"
    status: Literal["predicted"] = "predicted"
    horizon: Literal["T+1", "T+3", "T+7"]
    region: str
    value: float


class ObservationResponse(BaseModel):
    type: str = "synthetic_demo"
    status: str = "demo_only"
    records: list[DemoRecord]


class ForecastResponse(BaseModel):
    type: Literal["predicted"] = "predicted"
    status: Literal["unavailable"] = "unavailable"
    records: list[PredictedRecord] = Field(default_factory=list)
    message: str = "No forecast model is configured."


class ScenarioRequest(BaseModel):
    rainfall_change_pct: float = Field(ge=-100, le=100, default=0)
    illustrative_toy_demo: bool = False


class ScenarioResponse(BaseModel):
    type: Literal["simulated"] = "simulated"
    status: Literal["unavailable", "illustrative"]
    disclaimer: str
    result: dict[str, float] | None = None


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.get("/api/status")
def status():
    return {"mode": "synthetic_demo", "operational": False, "forecast_generation": "scheduled_only", "latest_snapshot": None}


@app.get("/api/observations", response_model=ObservationResponse)
def observations():
    with FIXTURE.open(newline="", encoding="utf-8") as source:
        rows = list(csv.DictReader(source))
    records = [DemoRecord(id=row["id"], region=row["region"], latitude=float(row["latitude"]), longitude=float(row["longitude"]), day=int(row["day"]), synthetic_activity_index=float(row["synthetic_activity_index"])) for row in rows]
    return ObservationResponse(records=records)


@app.get("/api/forecast/horizons")
def horizons():
    return {"items": [{"horizon": h, "status": "pending", "supported": False} for h in ("T+1", "T+3", "T+7")]}


@app.get("/api/forecast/latest", response_model=ForecastResponse)
def latest_forecast():
    return ForecastResponse()


@app.post("/api/scenario", response_model=ScenarioResponse)
def scenario(request: ScenarioRequest):
    if not request.illustrative_toy_demo:
        return ScenarioResponse(status="unavailable", disclaimer="No validated model is configured; scenario analysis is unavailable.")
    return ScenarioResponse(status="illustrative", disclaimer="Hypothetical toy arithmetic only; this is not a forecast or causal estimate.", result={"rainfall_change_pct": request.rainfall_change_pct, "illustrative_index_delta": round(-request.rainfall_change_pct * 0.002, 3)})

"""
FastAPI REST layer — exposes the logistics engine as a proper API.

Endpoints:
  GET  /health
  GET  /orders               list all orders
  POST /orders               create a new order
  GET  /vehicles             list all vehicles
  GET  /shipments            list all shipments
  POST /shipments/{id}/complete   mark delivered
  POST /cycle                run one agent cycle
  POST /simulate             run N-cycle simulation
  GET  /kpis                 current KPI snapshot
  GET  /signals              last research signals
  GET  /network              road network graph data

Run:  uvicorn api:app --reload --port 8000
"""
import sys
sys.path.insert(0, ".")

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from typing import Optional

from database.db import seed, EVENT_LOG
from agents.orchestrator import Orchestrator
from tools.servers import (
    create_order, get_all_orders, get_all_vehicles,
    get_all_shipments, complete_shipment, get_all_inventory,
    get_road_network_summary,
)
from simulation import run_simulation

# ── App init ──────────────────────────────────────────────────────────────────

app = FastAPI(
    title="Supply Chain Optimizer API",
    description="Multi-agent logistics orchestration for Haiti humanitarian operations",
    version="1.0.0",
)
app.add_middleware(
    CORSMiddleware, allow_origins=["*"],
    allow_methods=["*"], allow_headers=["*"],
)

seed()
_orchestrator = Orchestrator(strategy_name="balanced")

# ── Request / response schemas ────────────────────────────────────────────────

class CreateOrderRequest(BaseModel):
    origin:      str
    destination: str
    weight_kg:   float = Field(gt=0)
    priority:    str   = Field(default="medium", pattern="low|medium|high|urgent")
    notes:       str   = ""


class CycleRequest(BaseModel):
    strategy: str = Field(default="balanced", pattern="balanced|cost_minimization|fast_delivery")


class SimulateRequest(BaseModel):
    n_cycles:             int   = Field(default=5, ge=1, le=20)
    new_orders_per_cycle: int   = Field(default=2, ge=0, le=10)
    strategy:             str   = "balanced"
    completion_rate:      float = Field(default=0.65, ge=0.0, le=1.0)

# ── Endpoints ─────────────────────────────────────────────────────────────────

@app.get("/health")
def health():
    return {"status": "ok", "cycle": _orchestrator.cycle}


@app.get("/orders")
def list_orders():
    return get_all_orders()


@app.post("/orders", status_code=201)
def new_order(req: CreateOrderRequest):
    return create_order(req.origin, req.destination, req.weight_kg, req.priority, req.notes)


@app.get("/vehicles")
def list_vehicles():
    return get_all_vehicles()


@app.get("/shipments")
def list_shipments():
    return get_all_shipments()


@app.post("/shipments/{shipment_id}/complete")
def deliver(shipment_id: str):
    result = complete_shipment(shipment_id)
    if "error" in result:
        raise HTTPException(status_code=404, detail=result["error"])
    return result


@app.post("/cycle")
def run_cycle(req: CycleRequest):
    _orchestrator.set_strategy(req.strategy)
    result = _orchestrator.run_cycle()
    return {
        "cycle":        result["cycle"],
        "plan_summary": result["plan_summary"],
        "strategy":     result.get("strategy", req.strategy),
        "shipments":    result["shipments"],
        "kpis":         result["kpis"],
        "alerts":       result["signals"].get("alerts", []),
        "reasoning":    result.get("reasoning", ""),
        "report":       result.get("report", ""),
    }


@app.post("/simulate")
def simulate(req: SimulateRequest):
    summary = run_simulation(
        n_cycles=req.n_cycles,
        new_orders_per_cycle=req.new_orders_per_cycle,
        strategy=req.strategy,
        completion_rate=req.completion_rate,
        verbose=False,
    )
    return {
        "cycles_run":       summary["cycles_run"],
        "total_dispatched": summary["total_dispatched"],
        "total_delivered":  summary["total_delivered"],
        "final_kpis":       summary["final_kpis"],
    }


@app.get("/kpis")
def kpis():
    result = _orchestrator.optimizer.run()
    return result["kpis"]


@app.get("/signals")
def signals():
    return _orchestrator.research.get_cached()


@app.get("/inventory")
def inventory():
    return get_all_inventory()


@app.get("/network")
def network():
    return get_road_network_summary()


@app.get("/events")
def events(limit: int = 50):
    return list(reversed(EVENT_LOG[-limit:]))

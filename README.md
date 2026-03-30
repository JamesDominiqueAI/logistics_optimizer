# Multi-Agent Supply Chain Optimizer

A humanitarian logistics orchestration system built for Haiti,
demonstrating multi-agent AI architecture applied to real-world supply chain problems.

## Architecture

```
Orchestrator
├── Planner Agent     — strategic: picks orders, chooses strategy
├── Dispatcher Agent  — operational: assigns vehicles, creates shipments  
└── Optimizer Agent   — analytical: computes KPIs, surfaces recommendations

MCP-style Tool Servers
├── Orders Server     — CRUD for orders
├── Fleet Server      — vehicle assignment and release
├── Routing Server    — distance and ETA calculation
└── Inventory Server  — warehouse stock levels
```

## Strategies

| Strategy | Best For |
|---|---|
| `balanced` | Default — weighs cost, speed, and capacity |
| `cost_minimization` | Tight budgets, non-urgent shipments |
| `fast_delivery` | Urgent / emergency logistics |

## Quick Start

```bash
pip install -r requirements.txt
python main.py
```

Open http://localhost:7860

## Usage

1. Click **Run Agent Cycle** to trigger the full Planner → Dispatcher → Optimizer loop
2. The Dispatcher auto-assigns vehicles to pending orders using the selected strategy
3. Mark shipments delivered manually, which releases vehicles for the next cycle
4. Add new orders from the Orders tab
5. Watch the Event Log for full agent trace

## Tech Stack

- Python 3.11+
- Gradio (UI)
- Pandas (data display)
- Custom agent architecture (no framework lock-in)

## Extending

- Swap the in-memory store for PostgreSQL in `database/db.py`
- Replace rule-based agents with LLM calls (Claude / OpenAI) in `agents/`
- Add a real routing API (OSRM, Google Maps) in `tools/servers.py`
- Wrap `tools/servers.py` functions with FastMCP `@mcp.tool()` for true MCP integration

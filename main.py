"""
Entry point.
  python main.py          → Gradio dashboard (port 7860)
  python main.py api      → FastAPI server  (port 8000)
  python main.py sim      → run simulation in terminal
  python main.py bench    → run benchmark in terminal
"""
import sys, os
sys.path.insert(0, os.path.dirname(__file__))

from database.db import seed

def main():
    seed()
    mode = sys.argv[1] if len(sys.argv) > 1 else "ui"

    if mode == "api":
        import uvicorn
        uvicorn.run("api:app", host="0.0.0.0", port=8000, reload=True)

    elif mode == "sim":
        from simulation import run_simulation
        strategy = sys.argv[2] if len(sys.argv) > 2 else "balanced"
        cycles   = int(sys.argv[3]) if len(sys.argv) > 3 else 5
        run_simulation(n_cycles=cycles, strategy=strategy, delay_seconds=0.3)

    elif mode == "bench":
        from benchmark import run_benchmark
        cycles = int(sys.argv[2]) if len(sys.argv) > 2 else 5
        run_benchmark(n_cycles=cycles)

    else:
        from ui.dashboard import build_ui
        demo = build_ui()
        demo.launch(server_port=7860, share=False, show_error=True)

if __name__ == "__main__":
    main()

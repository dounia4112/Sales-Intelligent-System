"""Sales Intelligence web app: a JSON API plus the built React frontend.

    uvicorn backend.main:app --reload          # local, API on :8000

The frontend (frontend/dist, built with `npm run build`) is served from the
same process, so one Render web service runs the whole app.
"""

from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from backend.data import get_store

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "frontend" / "dist"

app = FastAPI(title="Sales Intelligence API", version="1.0.0")


def period_or_400(period: str) -> str:
    try:
        return get_store().check_period(period)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.get("/api/meta")
def meta():
    return get_store().meta()


@app.get("/api/overview")
def overview(period: str = Query("all")):
    return get_store().overview(period_or_400(period))


@app.get("/api/accounts")
def accounts(period: str = Query("all")):
    return get_store().accounts(period_or_400(period))


@app.get("/api/accounts/{customer_id}")
def account(customer_id: int):
    found = get_store().account(customer_id)
    if found is None:
        raise HTTPException(status_code=404, detail=f"No account with id {customer_id}")
    return found


@app.get("/api/products")
def products(period: str = Query("all")):
    return get_store().products_view(period_or_400(period))


@app.get("/api/operations")
def operations(period: str = Query("all")):
    return get_store().operations(period_or_400(period))


@app.get("/api/model")
def model():
    return get_store().model()


@app.get("/api/{rest:path}", include_in_schema=False)
def api_not_found(rest: str):
    raise HTTPException(status_code=404, detail=f"Unknown API route /api/{rest}")


# ---------- the React app ----------
if DIST.exists():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        file = DIST / path
        if path and file.is_file() and DIST in file.resolve().parents:
            return FileResponse(file)
        return FileResponse(DIST / "index.html")

"""Local demonstration API; no remote fetches, credentials or production integrations."""
from pathlib import Path
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict
from contracts import compare_contracts, ContractError

app = FastAPI(title="API Contract Watch", version="1.0.0")
class Comparison(BaseModel):
    model_config = ConfigDict(extra="forbid")
    before: dict
    after: dict

@app.get("/", include_in_schema=False)
def index():
    return FileResponse(Path(__file__).parent / "web" / "index.html")

@app.post("/api/compare")
def compare(request: Comparison):
    try:
        return compare_contracts(request.before, request.after)
    except (ContractError, RecursionError) as exc:
        raise HTTPException(422, detail=str(exc)) from exc

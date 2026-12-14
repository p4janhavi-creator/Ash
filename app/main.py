from fastapi import FastAPI
from app.api.routes import router

app = FastAPI(
    title="ASH2MATERIAL Feedstock Intelligence API",
    version="0.1.0",
    description="Research prototype for traceable gypsum feedstock analysis.",
)
app.include_router(router, prefix="/api/v1")


@app.get("/health", tags=["system"])
def health():
    return {"status": "ok", "service": "ash2material-feedstock-intelligence"}

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from app.api.routes import router

app = FastAPI(
    title="ASH2MATERIAL Feedstock Intelligence API",
    version="0.1.0",
    description="Research prototype for traceable gypsum feedstock analysis.",
)
app.include_router(router, prefix="/api/v1")
app.add_middleware(CORSMiddleware,allow_origins=["http://localhost:5173","http://127.0.0.1:5173"],
                   allow_credentials=False,allow_methods=["GET","POST"],allow_headers=["Content-Type"])


@app.exception_handler(RequestValidationError)
async def request_validation_error_handler(request: Request, exc: RequestValidationError):
    return JSONResponse(status_code=422, content={"error": {
        "code": "request_validation_error", "message": "Request validation failed",
        "details": jsonable_encoder(exc.errors()),
    }})


@app.get("/health", tags=["system"])
def health():
    return {"status": "ok", "service": "ash2material-feedstock-intelligence"}

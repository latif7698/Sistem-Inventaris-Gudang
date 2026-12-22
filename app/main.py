# Standard Library
import os
import time
import logging
from contextlib import asynccontextmanager

# Third Party
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv

# Local Modules
from app.api import auth, images, inventory, reports, stock, transactions
from app.core.config import get_secret_key

load_dotenv()

@asynccontextmanager
async def lifespan(app: FastAPI):
    get_secret_key()
    yield

deskripsi_api = """
**Sistem Inventaris Gudang API** membantu perusahaan mencatat dan melacak keluar masuk barang secara *real-time*. 🚀

## Fitur Utama:
* **Authentikasi**: Sistem *Login* dan *Register* berlapis keamanan JWT Token.
* **Manajemen Barang**: Operasi CRUD (Create, Read, Update, Delete) untuk data inventaris.

*Dibuat dengan Python, FastAPI dan Postgresql (Neon Cloud).*

* API ini dikembangkan dengan fokus pada keamanan, skalabilitas, dan maintainability.
"""

app = FastAPI(
    lifespan=lifespan,
    title="Warehouse Inventory API",
    description=deskripsi_api,
    version="1.0.0",
    contact={
        "name": "Latif - CS | BE Dev",
        "url": "https://github.com/latif7698",
        "email": "hello.alatip@gmail.com",
    },
    license_info={
        "name": "MIT License",
    }
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("uvicorn")

# ======= CORS ==========
origins_env = os.getenv("CORS_ORIGINS", "")
origins = origins_env.split(",") if origins_env else ["http://localhost:3000"]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

os.makedirs("static/images", exist_ok=True)

app.include_router(auth.router)
app.include_router(inventory.router)
app.include_router(stock.router)
app.include_router(images.router)
app.include_router(images.image_file_router)
app.include_router(reports.router)
app.include_router(transactions.router)
app.include_router(transactions.inventory_history_router)

@app.middleware("http")
async def add_process_time_header(request: Request, call_next):
    start_time = time.time()
    logger.info(f"{request.method} {request.url.path} - START")
    response = await call_next(request)
    process_time = time.time() - start_time
    logger.info(f"{request.method} {request.url.path} - {response.status_code} - {process_time:.4f}s")
    response.headers["X-Process-Time"] = str(process_time)
    return response

# CONTROLLER (Endpoint)
@app.get("/")
async def read_root():
    return {"message": "Inventory API - Modular Version"}

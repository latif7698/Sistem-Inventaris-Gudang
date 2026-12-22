import os
from io import BytesIO
import uuid
from pathlib import Path
from tempfile import NamedTemporaryFile

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.routing import APIRoute
from PIL import Image, ImageOps
from starlette.formparsers import MultiPartException
from starlette.requests import Request
from starlette.exceptions import HTTPException as StarletteHTTPException
from sqlalchemy.orm import Session

from app.core import security
from app.db import models
from app.db.session import get_db
from app.services.inventory_support import clear_inventory_cache, get_owned_item, log_transaction

os.makedirs("static/images", exist_ok=True)
MAX_FILE_BYTES = 5 * 1024 * 1024
MAX_DIMENSION = 8192
MAX_PIXELS = 16_000_000
EXTENSIONS = {"JPEG": "jpg", "PNG": "png", "WEBP": "webp"}


class LimitedUploadRoute(APIRoute):
    def get_route_handler(self):
        handle = super().get_route_handler()

        async def limited(request: Request):
            received = 0
            # Bound multipart spooling too, allowing 64 KiB for headers and boundaries.
            async def receive():
                nonlocal received
                message = await request.receive()
                received += len(message.get("body", b""))
                if received > MAX_FILE_BYTES + 65536:
                    raise MultiPartException("Unggahan melebihi batas 5 MiB")
                return message

            try:
                return await handle(Request(request.scope, receive))
            except StarletteHTTPException as error:
                if received > MAX_FILE_BYTES + 65536:
                    raise HTTPException(413, "Unggahan melebihi batas 5 MiB") from error
                raise

        return limited


def reencode_image(data: bytes, output) -> str:
    try:
        with Image.open(BytesIO(data), formats=list(EXTENSIONS)) as image:
            if max(image.size) > MAX_DIMENSION or image.width * image.height > MAX_PIXELS:
                raise HTTPException(400, "Dimensi gambar terlalu besar")
            fmt = image.format
            image.verify()
        with Image.open(BytesIO(data), formats=list(EXTENSIONS)) as image:
            frames = []
            durations = []
            loop = image.info.get("loop", 0)
            pixels = 0
            for frame in range(getattr(image, "n_frames", 1)):
                image.seek(frame)
                pixels += image.width * image.height
                if max(image.size) > MAX_DIMENSION or pixels > MAX_PIXELS:
                    raise HTTPException(400, "Dimensi gambar terlalu besar")
                mode = "RGBA" if image.has_transparency_data else "RGB"
                clean = ImageOps.exif_transpose(image).convert(mode)
                clean.info.clear()
                frames.append(clean)
                durations.append(image.info.get("duration", 0))
    except (OSError, ValueError, SyntaxError, EOFError, Image.DecompressionBombError) as error:
        raise HTTPException(400, "File harus berupa gambar JPEG, PNG, atau WebP yang valid") from error

    options = {}
    if len(frames) > 1:
        options = dict(save_all=True, append_images=frames[1:], duration=durations, loop=loop)
    frames[0].save(output, format=fmt, **options)
    return EXTENSIONS[fmt]


router = APIRouter(prefix="/inventory", tags=["Inventory Images"], route_class=LimitedUploadRoute)
image_file_router = APIRouter(tags=["Inventory Images"])

# UPLOAD IMAGE
# =============================================
@router.post("/{id}/image")
def upload_item_image(
    id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: models.UserDB = Depends(security.get_current_user)
):
    db_item = get_owned_item(db, id, current_user.id, for_update=True)

    data = file.file.read(MAX_FILE_BYTES + 1)
    if len(data) > MAX_FILE_BYTES:
        raise HTTPException(413, "Unggahan melebihi batas 5 MiB")
    directory = Path("static/images")
    with NamedTemporaryFile(dir=directory, suffix=".tmp", delete=False) as output:
        temporary = Path(output.name)
        try:
            extension = reencode_image(data, output)
            output.close()
            filename = f"{uuid.uuid4().hex}.{extension}"
            published = temporary.replace(directory / filename)
        finally:
            temporary.unlink(missing_ok=True)
    image_url = f"/static/images/{filename}"
    try:
        db_item.image_url = image_url
        log_transaction(db, db_item, current_user.id, db_item.stock, "UPDATE", "Gambar barang diperbarui")
        db.commit()
    except BaseException:
        published.unlink(missing_ok=True)
        db.rollback()
        raise

    clear_inventory_cache(current_user.id)
    return {
        "message": "Gambar barang berhasil diunggah",
        "image_url": image_url
    }


@image_file_router.get("/static/images/{filename}")
def read_item_image(
    filename: str,
    db: Session = Depends(get_db),
    current_user: models.UserDB = Depends(security.get_current_user),
):
    image_url = f"/static/images/{filename}"
    item = db.query(models.InventoryDB).filter(
        models.InventoryDB.image_url == image_url,
        models.InventoryDB.owner_id == current_user.id,
    ).first()
    if item is None:
        raise HTTPException(status_code=404, detail="Barang tidak ditemukan")

    image_root = Path("static/images").resolve()
    image_path = (image_root / filename).resolve()
    if not image_path.is_relative_to(image_root) or not image_path.is_file():
        raise HTTPException(status_code=404, detail="Barang tidak ditemukan")
    return FileResponse(image_path, headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})


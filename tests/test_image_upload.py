from io import BytesIO

import pytest
from PIL import Image
from fastapi import HTTPException

from app.api import images
from tests.test_owner_privacy import account, create_item


def picture(fmt, size=(16, 16)):
    output = BytesIO()
    Image.new("RGB", size).save(output, fmt)
    return output.getvalue()


def test_image_formats_size_and_cleanup(client, monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    directory = tmp_path / "static/images"
    directory.mkdir(parents=True)
    headers = account(client, "uploader")
    item = create_item(client, headers, "Upload test")
    endpoint = f"/inventory/{item}/image"

    def upload(data):
        return client.post(endpoint, headers=headers, files={"file": ("ignored.bin", data, "application/octet-stream")})

    for fmt, extension in (("JPEG", "jpg"), ("PNG", "png"), ("WEBP", "webp")):
        data = picture(fmt)
        response = upload(data + b"discard-this-trailer")
        assert response.status_code == 200
        url = response.json()["image_url"]
        assert url.endswith("." + extension)
        stored = client.get(url, headers=headers).content
        assert b"discard-this-trailer" not in stored
        with Image.open(BytesIO(stored)) as decoded:
            decoded.load()
            assert (decoded.format, decoded.size) == (fmt, (16, 16))

    # JPEG readers allow padding after the end marker.
    boundary = picture("JPEG").ljust(images.MAX_FILE_BYTES, b"\0")
    response = upload(boundary)
    assert response.status_code == 200
    original = response.json()["image_url"]
    files = set(directory.iterdir())
    for data, status in [
        (b"not an image", 400), (picture("GIF"), 400), (picture("PNG")[:45], 400),
        (picture("PNG", (8193, 1)), 400), (picture("PNG", (4001, 4000)), 400),
        (boundary + b"x", 413), (boundary + bytes(65536), 413),
    ]:
        assert upload(data).status_code == status

    def multipart_stream():
        yield b'--boundary\r\nContent-Disposition: form-data; name="file"; filename="x"\r\n\r\n'
        for _ in range(82):
            yield bytes(65536)
        yield b"\r\n--boundary--\r\n"

    response = client.post(endpoint, content=multipart_stream(), headers={
        **headers, "Content-Type": "multipart/form-data; boundary=boundary",
    })
    assert response.status_code == 413
    assert "content-length" not in response.request.headers

    def fail_replace(temporary, destination):
        assert temporary.parent.resolve() == destination.parent.resolve() == directory
        assert temporary.suffix == ".tmp" and not destination.exists()
        raise OSError("rename failed")

    with monkeypatch.context() as scoped:
        scoped.setattr(images.Path, "replace", fail_replace)
        with pytest.raises(OSError, match="rename failed"):
            upload(picture("PNG"))
    assert set(directory.iterdir()) == files

    def fail_history(*args):
        raise HTTPException(503, "Simulated commit path failure")

    monkeypatch.setattr(images, "log_transaction", fail_history)
    assert upload(picture("PNG")).status_code == 503
    assert set(directory.iterdir()) == files
    assert client.get(f"/inventory/{item}", headers=headers).json()["image_url"] == original


def test_reencode_preserves_animation():
    source = BytesIO()
    Image.new("RGB", (3, 2), "red").save(
        source, format="PNG", save_all=True, append_images=[Image.new("RGB", (3, 2), "blue")],
        duration=[80, 120], loop=2,
    )
    output = BytesIO()
    assert images.reencode_image(source.getvalue(), output) == "png"
    with Image.open(output) as decoded:
        assert decoded.n_frames == 2 and decoded.info["loop"] == 2
        for frame, color, duration in [(0, (255, 0, 0), 80), (1, (0, 0, 255), 120)]:
            decoded.seek(frame)
            assert decoded.convert("RGB").getpixel((0, 0)) == color
            assert decoded.info["duration"] == duration

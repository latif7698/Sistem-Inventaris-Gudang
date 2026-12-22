from io import BytesIO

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
        response = upload(data)
        assert response.status_code == 200
        url = response.json()["image_url"]
        assert url.endswith("." + extension)
        assert client.get(url, headers=headers).content == data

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

    def fail_history(*args):
        raise HTTPException(503, "Simulated commit path failure")

    monkeypatch.setattr(images, "log_transaction", fail_history)
    assert upload(picture("PNG")).status_code == 503
    assert set(directory.iterdir()) == files
    assert client.get(f"/inventory/{item}", headers=headers).json()["image_url"] == original

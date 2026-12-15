'''
Uploaded images (core/images.py): type sniffing, dimensions, ownership, dedup, deletion
'''
import pytest
from ook.core import images, spaces
from ook.core.exceptions import ResourceNotFoundException, ValidationException


def gif_bytes(width, height):
    return b"GIF89a" + width.to_bytes(2, "little") + height.to_bytes(2, "little") + b"\x00" * 20


def webp_vp8x(width, height):
    body = b"VP8X" + b"\x0a\x00\x00\x00" + b"\x00" * 4 + (width - 1).to_bytes(3, "little") + (height - 1).to_bytes(3, "little")
    return b"RIFF" + (len(body) + 4).to_bytes(4, "little") + b"WEBP" + body


def jpeg_bytes(width, height):
    sof = b"\xff\xc0\x00\x11\x08" + height.to_bytes(2, "big") + width.to_bytes(2, "big") + b"\x03" + b"\x00" * 9
    return b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00" + sof + b"\xff\xd9"


@pytest.mark.parametrize("data,mime,size", [
    (gif_bytes(64, 48), "image/gif", (64, 48)),
    (webp_vp8x(300, 200), "image/webp", (300, 200)),
    (jpeg_bytes(640, 480), "image/jpeg", (640, 480)),
    (b'<svg xmlns="http://www.w3.org/2000/svg" width="120px" height="80"></svg>', "image/svg+xml", (120, 80)),
    (b'\xef\xbb\xbf  <svg viewBox="0 0 10.5 20"/>', "image/svg+xml", (10, 20)),
    (b'<svg xmlns="http://www.w3.org/2000/svg"></svg>', "image/svg+xml", (None, None)),
])
def test_sniff_and_dimensions(data, mime, size):
    assert images.sniff_type(data) == mime
    assert images.dimensions(data, mime) == size


def test_png(png):
    data = png(7, 5)
    assert images.sniff_type(data) == "image/png"
    assert images.dimensions(data, "image/png") == (7, 5)


@pytest.mark.parametrize("data", [b"%PDF-1.4", b"<html><script>x</script>", b"", b"GIF8"])
def test_non_images_rejected(data):
    assert images.sniff_type(data) is None


def test_truncated_header_has_no_size():
    assert images.dimensions(b"\x89PNG\r\n\x1a\n", "image/png") == (None, None)


@pytest.fixture
def user(make_user):
    return make_user("alice@test")


def test_add_image(G, user, png):
    image, created = images.add_image(G, user, "photos/Holiday.png", png(4, 3))
    assert created
    assert {k: image[k] for k in ("name", "mime_type", "ext", "width", "height")} == {
        "name": "Holiday", "mime_type": "image/png", "ext": ".png", "width": 4, "height": 3}
    assert G.filepath(image).read_bytes() == png(4, 3)
    assert [i["uid"] for i in images.user_images(user)] == [image["uid"]]


def test_add_image_dedups_per_user(G, user, make_user, png):
    first, _ = images.add_image(G, user, "a.png", png())
    again, created = images.add_image(G, user, "b.png", png())
    assert not created and again["uid"] == first["uid"]
    other, created = images.add_image(G, make_user("bob@test"), "a.png", png())
    assert created and other["uid"] != first["uid"]


def test_add_image_validation(G, user, monkeypatch, png):
    with pytest.raises(ValidationException, match="Not a PNG"):
        images.add_image(G, user, "x.png", b"<html>")
    monkeypatch.setattr(images, "MAX_BYTES", 10)
    with pytest.raises(ValidationException, match="at most"):
        images.add_image(G, user, "x.png", png())
    assert images.user_images(user) == []


def test_owned_image(G, user, make_user, png):
    image, _ = images.add_image(G, user, "a.png", png())
    assert images.owned_image(G, user, image["uid"])["uid"] == image["uid"]
    for who, uid in ((make_user("bob@test"), image["uid"]), (user, user["uid"]), (user, "NOPE")):
        with pytest.raises(ResourceNotFoundException):
            images.owned_image(G, who, uid)


def test_rename_image(G, user, png):
    image, _ = images.add_image(G, user, "a.png", png())
    images.rename_image(image, "  Floor plan ")
    assert G.getuid(image["uid"])["name"] == "Floor plan"
    with pytest.raises(ValidationException):
        images.rename_image(image, " ")


def test_delete_image_clears_backgrounds(G, user, png):
    image, _ = images.add_image(G, user, "a.png", png())
    scratch = spaces.scratch_space(user)
    named = spaces.create_space(G, user, "Plans")
    other = spaces.create_space(G, user, "Other")
    for space in (scratch, named):
        spaces.set_background(space, image=image["uid"], scale=2.0)
    spaces.set_background(other, url="https://example.org/x.png")
    assert {s["uid"] for s in images.spaces_using(user, image)} == {scratch["uid"], named["uid"]}

    folder = G.filepath(image).parent
    assert images.delete_image(G, user, image) == 2
    assert G.getuid(image["uid"]) is None
    assert not folder.exists() and (G.trashpath/folder.name).exists()
    for space in (scratch, named):
        assert "bgimage" not in G.getuid(space["uid"])
    assert G.getuid(other["uid"])["bgurl"] == "https://example.org/x.png"

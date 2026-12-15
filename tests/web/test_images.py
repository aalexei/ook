'''
My images dialog, uploads, serving (headers, ownership), rename and delete
'''
import re
from ook.core import images, spaces


def upload(client, *files, view="manage"):
    return client.post("/x/images", data={"view": view},
                       files=[("files", (name, data, "application/octet-stream")) for name, data in files])


def test_dialog_and_menu(client):
    r = client.get("/x/images")
    assert "My images" in r.text and "No images yet" in r.text
    assert "openModal('/x/images')" in client.get("/").text


def test_upload_lists_and_rejects(G, client, alice, png, svg):
    r = upload(client, ("Red map.png", png()), ("logo.svg", svg), ("evil.png", b"<html>"))
    assert r.status_code == 200
    assert r.text.count('hx-delete="/x/images/') == 2
    assert "evil.png: Not a PNG" in r.text
    assert sorted(i["name"] for i in images.user_images(alice)) == ["Red map", "logo"]


def test_upload_into_picker_selects_new_image(G, client, alice, png):
    r = upload(client, ("a.png", png()), view="picker")
    image = images.user_images(alice)[0]
    assert re.search(rf'value="image:{image["uid"]}"[^>]*\s+checked', r.text)


def test_serving(G, client, bob_client, alice, svg):
    image, _ = images.add_image(G, alice, "logo.svg", svg)
    r = client.get(f"/x/images/{image['uid']}")
    assert r.status_code == 200 and r.content == svg
    assert r.headers["content-type"].startswith("image/svg+xml")
    assert "sandbox" in r.headers["content-security-policy"]
    assert "default-src 'none'" in r.headers["content-security-policy"]
    assert r.headers["x-content-type-options"] == "nosniff"
    assert bob_client.get(f"/x/images/{image['uid']}").status_code == 404
    assert client.get(f"/x/images/{alice['uid']}").status_code == 404


def test_rename(G, client, bob_client, alice, png):
    image, _ = images.add_image(G, alice, "a.png", png())
    r = client.post(f"/x/images/{image['uid']}/name", data={"name": "Floor plan"})
    assert "Floor plan" in r.text and G.getuid(image["uid"])["name"] == "Floor plan"
    assert "must not be empty" in client.post(f"/x/images/{image['uid']}/name", data={"name": " "}).text
    assert bob_client.post(f"/x/images/{image['uid']}/name", data={"name": "x"}).status_code == 404


def test_delete(G, client, bob_client, alice, png):
    image, _ = images.add_image(G, alice, "a.png", png())
    scratch = spaces.scratch_space(alice)
    spaces.set_background(scratch, image=image["uid"])
    assert "background of Scratch" in client.get("/x/images").text
    assert bob_client.delete(f"/x/images/{image['uid']}").status_code == 404
    r = client.delete(f"/x/images/{image['uid']}")
    assert "No images yet" in r.text
    assert G.getuid(image["uid"]) is None and "bgimage" not in G.getuid(scratch["uid"])

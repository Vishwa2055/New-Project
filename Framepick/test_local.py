import tempfile, sys, hashlib
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter
import app


def fixtures(folder):
    folder.mkdir()
    for j in range(6):
        img=Image.new("RGB",(900,600))
        d=ImageDraw.Draw(img)
        for y in range(600):
            d.line((0,y,900,y),fill=(50+y//4,65+y//6,112+j*12))
        d.ellipse((550-70*j,100,695-70*j,245),fill="#fed9a4")
        for k in range(11):
            x=k*100-90
            d.polygon([(x-150,600),(x+40,180+(k*77+40*j)%230),(x+280,600)],fill=(22+k*3,37+k*3,58+k*4))
        for k in range(27):
            x=k*35
            d.polygon([(x-20,595),(x,410+k%3*37),(x+20,595)],fill="#101d27")
        img.save(folder/f"Peak {j}.png")
        img.filter(ImageFilter.GaussianBlur(6)).save(folder/f"Soft {j}.jpg")
    img.save(folder/"Twin.png")
    Image.new("RGB",(240,240)).save(folder/"Dark.tiff")
    (folder/"Broken.NEF").write_bytes(b"synthetic")


def test(root):
    source=root/"input"
    dest=root/"copies"
    dest.mkdir()
    app.vision=app.Vision()
    empty=app.Batch(dest)
    empty.scan()
    assert not empty.rows and empty.status=="No supported photos"
    fixtures(source)
    def hashes():
        return {p.name:hashlib.sha256(p.read_bytes()).digest() for p in source.iterdir()}
    before=hashes()
    import numpy as np
    noise=np.random.default_rng(12).normal(128,18,(384,384)).clip(0,255).astype("uint8")
    assert app.measure(Image.fromarray(noise))[0][2] < 40
    assert app.measure(Image.new("L",(384,384),128))[0][2] > 90
    b=app.Batch(source)
    b.scan()
    rows={r["name"]:r for r in b.rows}
    print(app.vision.device,b.status,len(rows),rows["Peak 5.png"])
    assert len(rows)==15 and rows["Broken.NEF"]["bucket"]=="Unreadable"
    assert rows["Dark.tiff"]["bucket"]=="Weaker"
    a=rows["Peak 5.png"]
    assert a["cues"][0]>rows["Soft 5.jpg"]["cues"][0]
    assert a["group"]==rows["Twin.png"]["group"]
    from unittest.mock import patch
    with patch.object(app, "decode", wraps=app.decode) as decode:
        first=b.preview(a["id"])
        assert first == b.preview(a["id"]) and decode.call_count == 1
        for r in b.rows:
            if "cues" in r:
                b.preview(r["id"])
        assert len(b.previews)==8
    for invalid in (-1, True, len(b.rows), rows["Broken.NEF"]["id"]):
        try:
            b.checked_id(invalid)
            raise AssertionError("Invalid selection accepted")
        except ValueError:
            pass
    a["decision"]="Picks"
    app.rank(b.rows,b.vectors,b.weights)
    assert rows["Twin.png"]["delta"]>0
    assert "Copied 1" in b.export(dest)
    assert "Copied 0" in b.export(dest)
    assert (dest/a["name"]).read_bytes()==(source/a["name"]).read_bytes()
    assert hashes()==before
    try:
        b.export(source)
        raise AssertionError()
    except ValueError:
        pass
    print("Passed")


if __name__=="__main__":
    if "--demo" in sys.argv:
        fixtures(Path(__file__).resolve().parent.parent/"work"/"demo")
    else:
        with tempfile.TemporaryDirectory() as tmp:
            test(Path(tmp))


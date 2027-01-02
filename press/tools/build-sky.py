"""Builds assets/sky.json and assets/milky-way.webp from the data folder of d3-celestial.

Usage: npm pack d3-celestial, unpack it, then: python press/tools/build-sky.py <package>/data
Needs Pillow. The licence of the source goes in assets/sky.LICENSE.txt.
"""
import json
import sys
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter

SOURCE, ASSETS = Path(sys.argv[1]), Path(__file__).resolve().parent.parent / "assets"
NAMES = dict(pair.split(":") for pair in (
    "And:Andrômeda,Ant:Máquina Pneumática,Aps:Ave do Paraíso,Aqr:Aquário,Aql:Águia,Ara:Altar,Ari:Áries,Aur:Cocheiro,Boo:Boieiro,Cae:Buril,Cam:Girafa,Cnc:Câncer,"
    "CVn:Cães de Caça,CMa:Cão Maior,CMi:Cão Menor,Cap:Capricórnio,Car:Carina,Cas:Cassiopeia,Cen:Centauro,Cep:Cefeu,Cet:Baleia,Cha:Camaleão,Cir:Compasso,Col:Pomba,"
    "Com:Cabeleira de Berenice,CrA:Coroa Austral,CrB:Coroa Boreal,Crv:Corvo,Crt:Taça,Cru:Cruzeiro do Sul,Cyg:Cisne,Del:Golfinho,Dor:Dourado,Dra:Dragão,Equ:Cavalo Menor,Eri:Erídano,"
    "For:Forno,Gem:Gêmeos,Gru:Grou,Her:Hércules,Hor:Relógio,Hya:Hidra,Hyi:Hidra Macho,Ind:Índio,Lac:Lagarto,Leo:Leão,LMi:Leão Menor,Lep:Lebre,Lib:Libra,Lup:Lobo,Lyn:Lince,Lyr:Lira,"
    "Men:Mesa,Mic:Microscópio,Mon:Unicórnio,Mus:Mosca,Nor:Régua,Oct:Oitante,Oph:Ofiúco,Ori:Órion,Pav:Pavão,Peg:Pégaso,Per:Perseu,Phe:Fênix,Pic:Pintor,Psc:Peixes,PsA:Peixe Austral,"
    "Pup:Popa,Pyx:Bússola,Ret:Retículo,Sge:Flecha,Sgr:Sagitário,Sco:Escorpião,Scl:Escultor,Sct:Escudo,Ser:Serpente,Sex:Sextante,Tau:Touro,Tel:Telescópio,Tri:Triângulo,"
    "TrA:Triângulo Austral,Tuc:Tucano,UMa:Ursa Maior,UMi:Ursa Menor,Vel:Vela,Vir:Virgem,Vol:Peixe Voador,Vul:Raposa").split(","))
STARS = {"Sirius": "Sírius", "Canopus": "Canopo", "Arcturus": "Arcturo", "Capella": "Capela", "Procyon": "Prócion", "Aldebaran": "Aldebarã", "Spica": "Espiga", "Rigil Kentaurus": "Alfa Centauri", "Pollux": "Pólux", "Regulus": "Régulo"}
SOUTH = "Cru"  # Who reads this looks for it first, so its name never gives way to another.
NAMED = 1.3  # Stars brighter than this carry their name.


def read(name):
    return json.loads((SOURCE / name).read_text("utf-8"))


names, stars, named = read("starnames.json"), [], {}
for star in sorted(read("stars.6.json")["features"], key=lambda s: s["properties"]["mag"]):
    (ra, dec), mag = star["geometry"]["coordinates"], star["properties"]["mag"]
    name = names.get(str(star["id"]), {}).get("name")
    if name and mag < NAMED:
        named[len(stars) // 4] = STARS.get(name, name)
    stars += [round(ra * 100), round(dec * 100), round(mag * 100), round(float(star["properties"]["bv"] or 0) * 100)]

lines = {f["id"]: f["geometry"]["coordinates"] for f in read("constellations.lines.json")["features"]}
figures = []
for f in read("constellations.json")["features"]:
    if any(known["id"] == f["id"] for known in figures):  # The Serpent comes in two halves.
        continue
    figures.append({
        "id": f["id"], "name": NAMES[f["id"]], "rank": 1 if f["id"] == SOUTH else int(f["properties"]["rank"]), "at": [round(v, 1) for v in f["geometry"]["coordinates"]],
        "lines": [[[round(a, 2), round(b, 2)] for a, b in line] for line in lines.get(f["id"], [])],
    })
assert len(figures) == 88, len(figures)
(ASSETS / "sky.json").write_text(json.dumps({"stars": stars, "named": named, "figures": figures}, ensure_ascii=False, separators=(",", ":")), "utf-8")

# The Milky Way: nested outlines become a soft map, 0h at the left edge and the north on top.
W, H = 1440, 720
total = Image.new("L", (W, H))
for level in read("mw.json")["features"]:
    mask = Image.new("1", (W, H))
    for polygon in level["geometry"]["coordinates"]:
        for ring in polygon:
            points, turn = [], 0.0
            for i, (ra, dec) in enumerate(ring):
                if i:
                    step = ra - ring[i - 1][0]
                    turn += -360 if step > 180 else 360 if step < -180 else 0
                points.append((ra + turn, dec))
            if abs(points[-1][0] - points[0][0]) > 180:  # It goes around the sky: close it over the pole.
                points += [(points[-1][0], 90), (points[0][0], 90)]
            for shift in (-720, -360, 0, 360, 720):
                layer = Image.new("1", (W, H))
                ImageDraw.Draw(layer).polygon([((ra + shift) * W / 360, (90 - dec) * H / 180) for ra, dec in points], fill=1)
                mask = ImageChops.logical_xor(mask, layer)
    total = ImageChops.add(total, mask.convert("L").point(lambda v: 51 if v else 0))
wide = Image.new("L", (W * 3, H))
for i in range(3):
    wide.paste(total, (i * W, 0))
wide.filter(ImageFilter.GaussianBlur(9)).crop((W, 0, 2 * W, H)).resize((720, 360), Image.LANCZOS).save(ASSETS / "milky-way.webp", quality=86)

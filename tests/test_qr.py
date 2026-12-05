"""El codificador QR propio (companion/qr.py), con el que se escanea el enlace de Modo En Casa.

Tres capas, de menos a más independientes:
- valores que da la norma (capacidades, posiciones, bits de formato y de versión, un bloque de Reed-Solomon);
- leer de vuelta el propio código (formato, máscara, bloques con su corrección y los datos);
- donde está `zbarimg` (la CI de Linux lo instala), leerlo con un lector de verdad, con cada una de las 8 máscaras.
"""
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from tests import ROOT  # noqa: F401  (fija el entorno de prueba)
from companion import qr

URL = "https://192.168.1.10:8200/?pair=" + "t" * 43        # como el enlace de En Casa
URL_FP = URL + "#fp=" + "AB12" * 16                         # con la huella del certificado (28 nov 2026)


def read_back(m):
    """Lee un código como lo haría un lector, sin cámara: formato, máscara, bloques y datos. Devuelve el texto."""
    n = len(m)
    ver = (n - 17) // 4
    bits = 0
    for i, (x, y) in enumerate([(8, i) for i in range(6)] + [(8, 7), (8, 8), (7, 8)] + [(14 - i, 8) for i in range(9, 15)]):
        bits |= m[y][x] << i
    second = 0
    for i, (x, y) in enumerate([(n - 1 - i, 8) for i in range(8)] + [(8, n - 15 + i) for i in range(8, 15)]):
        second |= m[y][x] << i
    assert bits == second, "las dos copias del formato no coinciden"
    level, mask = next((lv, mk) for lv in qr.LEVELS for mk in range(8) if qr.format_bits(lv, mk) == bits)
    g = qr._Grid(ver)
    qr._draw_patterns(g, ver, level)
    f = qr._MASKS[mask]
    out, cur, nbits = [], 0, 0
    right = n - 1
    while right >= 1:
        if right == 6:
            right = 5
        upward = (right + 1) & 2 == 0
        for vert in range(n):
            y = n - 1 - vert if upward else vert
            for x in (right, right - 1):
                if not g.fixed[y][x]:
                    cur = cur << 1 | (m[y][x] ^ f(x, y))
                    nbits += 1
                    if nbits == 8:
                        out.append(cur)
                        cur = nbits = 0
        right -= 2
    lv = qr.LEVELS[level][0]
    nblocks, ecc = qr._BLOCKS[lv][ver - 1], qr._ECC_PER_BLOCK[lv][ver - 1]
    raw = qr.raw_modules(ver) // 8
    assert len(out) == raw
    short = nblocks - raw % nblocks
    sizes = [raw // nblocks - ecc + (0 if i < short else 1) for i in range(nblocks)]
    blocks = [[] for _ in range(nblocks)]
    k = 0
    for i in range(max(sizes)):
        for b in range(nblocks):
            if i < sizes[b]:
                blocks[b].append(out[k])
                k += 1
    eccs = [[] for _ in range(nblocks)]
    for _ in range(ecc):
        for b in range(nblocks):
            eccs[b].append(out[k])
            k += 1
    for d, e in zip(blocks, eccs):
        assert qr.reed_solomon(d, ecc) == e, "la corrección de un bloque no cuadra"
    data = [b for d in blocks for b in d]
    stream = "".join(f"{b:08b}" for b in data)
    assert stream[:4] == "0100", "no está en modo byte"
    count_bits = 8 if ver < 10 else 16
    length = int(stream[4:4 + count_bits], 2)
    start = 4 + count_bits
    return bytes(int(stream[start + 8 * i:start + 8 * i + 8], 2) for i in range(length)).decode("utf-8")


class Norma(unittest.TestCase):
    def test_reed_solomon_del_ejemplo_clasico(self):
        # «HELLO WORLD» en la versión 1-M: los 16 bytes de datos y sus 10 de corrección.
        data = [32, 91, 11, 120, 209, 114, 220, 77, 67, 64, 236, 17, 236, 17, 236, 17]
        self.assertEqual(qr.reed_solomon(data, 10), [196, 35, 39, 119, 235, 215, 231, 226, 93, 23])

    def test_bits_de_formato(self):
        self.assertEqual(f"{qr.format_bits('L', 0):015b}", "111011111000100")
        self.assertEqual(f"{qr.format_bits('M', 0):015b}", "101010000010010")
        self.assertEqual(f"{qr.format_bits('Q', 0):015b}", "011010101011111")
        self.assertEqual(f"{qr.format_bits('H', 0):015b}", "001011010001001")

    def test_bits_de_version(self):
        self.assertEqual(qr.version_bits(7), 0x07C94)
        self.assertEqual(qr.version_bits(40), 0x28C69)

    def test_patrones_de_alineacion(self):
        self.assertEqual(qr.alignment_positions(1), [])
        self.assertEqual(qr.alignment_positions(2), [6, 18])
        self.assertEqual(qr.alignment_positions(7), [6, 22, 38])
        self.assertEqual(qr.alignment_positions(14), [6, 26, 46, 66])
        self.assertEqual(qr.alignment_positions(32), [6, 34, 60, 86, 112, 138])
        self.assertEqual(qr.alignment_positions(40), [6, 30, 58, 86, 114, 142, 170])

    def test_capacidades_en_bytes(self):
        def capacity(ver, level):
            count = 8 if ver < 10 else 16
            return (qr.data_codewords(ver, level) * 8 - 4 - count) // 8
        self.assertEqual(capacity(1, "M"), 14)
        self.assertEqual(capacity(2, "M"), 26)
        self.assertEqual(capacity(5, "M"), 84)
        self.assertEqual(capacity(7, "M"), 122)
        self.assertEqual(capacity(10, "M"), 213)
        self.assertEqual(capacity(40, "L"), 2953)
        self.assertEqual(capacity(40, "H"), 1273)
        self.assertEqual(qr.choose_version(b"x" * 14), 1)
        self.assertEqual(qr.choose_version(b"x" * 15), 2)
        self.assertEqual(qr.choose_version(URL.encode()), 5)
        self.assertEqual(qr.choose_version(URL_FP.encode()), 8)

    def test_patrones_fijos(self):
        m = qr.encode(URL)
        n = len(m)
        self.assertEqual(n, 37)
        for cx, cy in ((3, 3), (n - 4, 3), (3, n - 4)):
            self.assertTrue(all(m[cy + d][cx + e] for d in (-1, 0, 1) for e in (-1, 0, 1)))   # centro 3×3
            self.assertFalse(any(m[cy + d][cx + 2] for d in range(-2, 3)))                   # anillo claro
        self.assertEqual([m[6][x] for x in range(8, n - 8)], [x % 2 == 0 for x in range(8, n - 8)])
        self.assertTrue(m[n - 8][8])


class LeerDeVuelta(unittest.TestCase):
    def test_textos_de_varias_versiones_y_las_ocho_mascaras(self):
        textos = ["A", URL, URL_FP, "https://100.101.102.103:8200/?pair=" + "Z" * 43, "ñandú y café ☕", "x" * 250,
                  "y" * 600]
        for text in textos:
            for mask in range(8):
                with self.subTest(len=len(text), mask=mask):
                    self.assertEqual(read_back(qr.encode(text, mask=mask)), text)
        self.assertEqual(read_back(qr.encode("z" * 1200, "L")), "z" * 1200)          # versión 27 o así

    def test_svg(self):
        doc = qr.svg(URL)
        self.assertTrue(doc.startswith("<svg") and doc.endswith("</svg>"))
        self.assertIn('viewBox="0 0 45 45"', doc)                                        # 37 módulos + 4 de margen
        self.assertIn('fill="#fff"', doc)

    def test_demasiado_texto(self):
        with self.assertRaises(ValueError):
            qr.encode("x" * 3000)


@unittest.skipUnless(shutil.which("zbarimg"), "sin zbarimg (la CI de Linux lo instala)")
class LectorDeVerdad(unittest.TestCase):
    def leer(self, m, scale=6, border=4) -> str:
        n = len(m)
        side = (n + 2 * border) * scale
        pixels = bytearray([255]) * (side * side)
        for y, row in enumerate(m):
            for x, dark in enumerate(row):
                if dark:
                    for dy in range(scale):
                        start = ((y + border) * scale + dy) * side + (x + border) * scale
                        pixels[start:start + scale] = bytes(scale)
        with tempfile.TemporaryDirectory() as tmp:
            pgm = Path(tmp) / "qr.pgm"
            pgm.write_bytes(f"P5 {side} {side} 255\n".encode() + bytes(pixels))
            out = subprocess.run(["zbarimg", "--raw", "-q", str(pgm)], capture_output=True, timeout=60)
        return out.stdout.decode("utf-8").rstrip("\n")

    def test_lo_lee_zbar(self):
        for text in ("A", URL, URL_FP, "https://100.101.102.103:8200/?pair=" + "Z" * 43, "x" * 250):
            for mask in range(8):
                with self.subTest(len=len(text), mask=mask):
                    self.assertEqual(self.leer(qr.encode(text, mask=mask)), text)
        self.assertEqual(self.leer(qr.encode("y" * 600)), "y" * 600)


if __name__ == "__main__":
    unittest.main()

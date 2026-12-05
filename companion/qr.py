"""Códigos QR sin dependencias (28 nov 2026): el enlace de Modo En Casa se escanea con la cámara del teléfono.

Sigue la norma ISO/IEC 18004: modo byte (UTF-8), la versión más pequeña en la que cabe (1 a 40), corrección de
errores M por defecto, Reed-Solomon en GF(256), patrones de posición, sincronismo y alineación, información de formato
y de versión, y la máscara con menos penalización. `svg` lo dibuja con su margen blanco.

Pruebas: tests/test_qr.py (valores de la norma, lectura de vuelta del propio código y, donde haya `zbarimg`, como en
la CI de Linux, lectura con un lector de verdad).
"""

# Nivel de corrección: (índice en las tablas, bits del formato). L=01, M=00, Q=11, H=10.
LEVELS = {"L": (0, 1), "M": (1, 0), "Q": (2, 3), "H": (3, 2)}

# Por nivel (L, M, Q, H) y versión (1 a 40): bytes de corrección por bloque y número de bloques (tablas de la norma).
_ECC_PER_BLOCK = (
    (7, 10, 15, 20, 26, 18, 20, 24, 30, 18, 20, 24, 26, 30, 22, 24, 28, 30, 28, 28,
     28, 28, 30, 30, 26, 28, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30),
    (10, 16, 26, 18, 24, 16, 18, 22, 22, 26, 30, 22, 22, 24, 24, 28, 28, 26, 26, 26,
     26, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28),
    (13, 22, 18, 26, 18, 24, 18, 22, 20, 24, 28, 26, 24, 20, 30, 24, 28, 28, 26, 30,
     28, 30, 30, 30, 30, 28, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30),
    (17, 28, 22, 16, 22, 28, 26, 26, 24, 28, 24, 28, 22, 24, 24, 30, 28, 28, 26, 28,
     30, 24, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30),
)
_BLOCKS = (
    (1, 1, 1, 1, 1, 2, 2, 2, 2, 4, 4, 4, 4, 4, 6, 6, 6, 6, 7, 8,
     8, 9, 9, 10, 12, 12, 12, 13, 14, 15, 16, 17, 18, 19, 19, 20, 21, 22, 24, 25),
    (1, 1, 1, 2, 2, 4, 4, 4, 5, 5, 5, 8, 9, 9, 10, 10, 11, 13, 14, 16,
     17, 17, 18, 20, 21, 23, 25, 26, 28, 29, 31, 33, 35, 37, 38, 40, 43, 45, 47, 49),
    (1, 1, 2, 2, 4, 4, 6, 6, 8, 8, 8, 10, 12, 16, 12, 17, 16, 18, 21, 20,
     23, 23, 25, 27, 29, 34, 34, 35, 38, 40, 43, 45, 48, 51, 53, 56, 59, 62, 65, 68),
    (1, 1, 2, 4, 4, 4, 5, 6, 8, 8, 11, 11, 16, 16, 18, 16, 19, 21, 25, 25,
     25, 34, 30, 32, 35, 37, 40, 42, 45, 48, 51, 54, 57, 60, 63, 66, 70, 74, 77, 81),
)

# GF(256) con el polinomio de la norma (x^8 + x^4 + x^3 + x^2 + 1): tablas de potencias y logaritmos de 2.
_EXP = [0] * 512
_LOG = [0] * 256
_v = 1
for _i in range(255):
    _EXP[_i], _LOG[_v] = _v, _i
    _v <<= 1
    if _v & 0x100:
        _v ^= 0x11D
for _i in range(255, 512):
    _EXP[_i] = _EXP[_i - 255]


def _mul(a: int, b: int) -> int:
    return _EXP[_LOG[a] + _LOG[b]] if a and b else 0


def _generator(n: int) -> list[int]:
    """(x + 2^0)(x + 2^1)…(x + 2^(n-1)), de mayor a menor grado."""
    g = [1]
    for i in range(n):
        nxt = [0] * (len(g) + 1)
        for j, c in enumerate(g):
            nxt[j] ^= c
            nxt[j + 1] ^= _mul(c, _EXP[i])
        g = nxt
    return g


def reed_solomon(data: list[int], n: int) -> list[int]:
    """Los `n` bytes de corrección de un bloque: el resto de data·x^n entre el generador."""
    gen = _generator(n)
    rem = [0] * n
    for b in data:
        f = b ^ rem[0]
        rem = rem[1:] + [0]
        if f:
            for i in range(n):
                rem[i] ^= _mul(gen[i + 1], f)
    return rem


def raw_modules(ver: int) -> int:
    """Módulos que quedan para datos y corrección en una versión (todo menos los patrones fijos)."""
    n = (16 * ver + 128) * ver + 64
    if ver >= 2:
        k = ver // 7 + 2
        n -= (25 * k - 10) * k - 55
        if ver >= 7:
            n -= 36
    return n


def data_codewords(ver: int, level: str = "M") -> int:
    lv = LEVELS[level][0]
    return raw_modules(ver) // 8 - _ECC_PER_BLOCK[lv][ver - 1] * _BLOCKS[lv][ver - 1]


def alignment_positions(ver: int) -> list[int]:
    if ver == 1:
        return []
    k = ver // 7 + 2
    step = 26 if ver == 32 else (ver * 4 + k * 2 + 1) // (k * 2 - 2) * 2
    size = ver * 4 + 17
    return [6] + sorted(size - 7 - i * step for i in range(k - 1))


def format_bits(level: str, mask: int) -> int:
    """Los 15 bits de formato: nivel y máscara, con su BCH(15,5) y la máscara fija 0x5412."""
    data = LEVELS[level][1] << 3 | mask
    rem = data
    for _ in range(10):
        rem = (rem << 1) ^ ((rem >> 9) * 0x537)
    return (data << 10 | rem) ^ 0x5412


def version_bits(ver: int) -> int:
    """Los 18 bits de versión (desde la 7): la versión con su BCH(18,6)."""
    rem = ver
    for _ in range(12):
        rem = (rem << 1) ^ ((rem >> 11) * 0x1F25)
    return ver << 12 | rem


def _bytes(data: bytes, ver: int, level: str) -> list[int]:
    """Modo byte, cuántos son, los datos, el terminador y el relleno (0xEC, 0x11) hasta llenar la versión."""
    bits: list[int] = []

    def put(value: int, n: int):
        bits.extend((value >> i) & 1 for i in reversed(range(n)))

    put(0b0100, 4)
    put(len(data), 8 if ver < 10 else 16)
    for b in data:
        put(b, 8)
    cap = data_codewords(ver, level) * 8
    put(0, min(4, cap - len(bits)))
    put(0, -len(bits) % 8)
    out = [int("".join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits), 8)]
    pad = 0xEC
    while len(out) < cap // 8:
        out.append(pad)
        pad ^= 0xEC ^ 0x11
    return out


def _interleave(data: list[int], ver: int, level: str) -> list[int]:
    """Parte los datos en bloques (los primeros, un byte más cortos), añade su corrección y los entrelaza."""
    lv = LEVELS[level][0]
    nblocks, ecc = _BLOCKS[lv][ver - 1], _ECC_PER_BLOCK[lv][ver - 1]
    raw = raw_modules(ver) // 8
    short = nblocks - raw % nblocks
    blocks, k = [], 0
    for i in range(nblocks):
        size = raw // nblocks - ecc + (0 if i < short else 1)
        block = data[k:k + size]
        k += size
        blocks.append((block, reed_solomon(block, ecc)))
    out = [d[i] for i in range(max(len(d) for d, _ in blocks)) for d, _ in blocks if i < len(d)]
    return out + [e[i] for i in range(ecc) for _, e in blocks]


class _Grid:
    def __init__(self, ver: int):
        self.size = n = ver * 4 + 17
        self.dark = [[False] * n for _ in range(n)]
        self.fixed = [[False] * n for _ in range(n)]

    def put(self, x: int, y: int, dark: bool):
        self.dark[y][x] = dark
        self.fixed[y][x] = True


_MASKS = (
    lambda x, y: (x + y) % 2 == 0,
    lambda x, y: y % 2 == 0,
    lambda x, y: x % 3 == 0,
    lambda x, y: (x + y) % 3 == 0,
    lambda x, y: (x // 3 + y // 2) % 2 == 0,
    lambda x, y: x * y % 2 + x * y % 3 == 0,
    lambda x, y: (x * y % 2 + x * y % 3) % 2 == 0,
    lambda x, y: ((x + y) % 2 + x * y % 3) % 2 == 0,
)


def _draw_format(g: _Grid, level: str, mask: int):
    bits = format_bits(level, mask)
    n = g.size

    def bit(i):
        return (bits >> i) & 1 == 1

    for i in range(6):
        g.put(8, i, bit(i))
    g.put(8, 7, bit(6))
    g.put(8, 8, bit(7))
    g.put(7, 8, bit(8))
    for i in range(9, 15):
        g.put(14 - i, 8, bit(i))
    for i in range(8):
        g.put(n - 1 - i, 8, bit(i))
    for i in range(8, 15):
        g.put(8, n - 15 + i, bit(i))
    g.put(8, n - 8, True)                  # el módulo que siempre es oscuro


def _draw_patterns(g: _Grid, ver: int, level: str):
    n = g.size
    for i in range(n):                     # sincronismo
        g.put(6, i, i % 2 == 0)
        g.put(i, 6, i % 2 == 0)
    for cx, cy in ((3, 3), (n - 4, 3), (3, n - 4)):    # los tres de posición, con su borde claro
        for dy in range(-4, 5):
            for dx in range(-4, 5):
                if 0 <= cx + dx < n and 0 <= cy + dy < n:
                    g.put(cx + dx, cy + dy, max(abs(dx), abs(dy)) not in (2, 4))
    pos = alignment_positions(ver)
    last = len(pos) - 1
    for i, ax in enumerate(pos):
        for j, ay in enumerate(pos):
            if (i, j) in ((0, 0), (0, last), (last, 0)):
                continue                   # ahí están los de posición
            for dy in range(-2, 3):
                for dx in range(-2, 3):
                    g.put(ax + dx, ay + dy, max(abs(dx), abs(dy)) != 1)
    _draw_format(g, level, 0)              # reserva su sitio; se escribe de verdad con la máscara elegida
    if ver >= 7:
        bits = version_bits(ver)
        for i in range(18):
            dark = (bits >> i) & 1 == 1
            a, b = n - 11 + i % 3, i // 3
            g.put(a, b, dark)
            g.put(b, a, dark)


def _draw_data(g: _Grid, words: list[int]):
    """En zigzag de dos columnas, de abajo a la derecha hacia arriba y vuelta, saltando la columna 6."""
    n, i, total = g.size, 0, len(words) * 8
    right = n - 1
    while right >= 1:
        if right == 6:
            right = 5
        upward = (right + 1) & 2 == 0
        for vert in range(n):
            y = n - 1 - vert if upward else vert
            for x in (right, right - 1):
                if not g.fixed[y][x] and i < total:
                    g.dark[y][x] = (words[i >> 3] >> (7 - (i & 7))) & 1 == 1
                    i += 1
        right -= 2


def _apply_mask(g: _Grid, mask: int):
    f = _MASKS[mask]
    for y in range(g.size):
        row, fixed = g.dark[y], g.fixed[y]
        for x in range(g.size):
            if not fixed[x] and f(x, y):
                row[x] = not row[x]


_FINDER_LIKE = ((True, False, True, True, True, False, True, False, False, False, False),
                (False, False, False, False, True, False, True, True, True, False, True))


def _penalty(m: list[list[bool]]) -> int:
    """Las cuatro reglas de la norma: tiras de 5 o más, cuadrados de 2×2, falsos patrones de posición y equilibrio."""
    n = len(m)
    score = 0
    for line in [*m, *([m[y][x] for y in range(n)] for x in range(n))]:
        run = 1
        for i in range(1, n):
            if line[i] == line[i - 1]:
                run += 1
            else:
                score += run - 2 if run >= 5 else 0
                run = 1
        score += run - 2 if run >= 5 else 0
        score += 40 * sum(1 for i in range(n - 10) if tuple(line[i:i + 11]) in _FINDER_LIKE)
    for y in range(n - 1):
        for x in range(n - 1):
            if m[y][x] == m[y][x + 1] == m[y + 1][x] == m[y + 1][x + 1]:
                score += 3
    dark, total = sum(map(sum, m)), n * n
    return score + 10 * ((abs(dark * 20 - total * 10) + total - 1) // total - 1)


def choose_version(data: bytes, level: str = "M") -> int:
    for ver in range(1, 41):
        if 4 + (8 if ver < 10 else 16) + 8 * len(data) <= data_codewords(ver, level) * 8:
            return ver
    raise ValueError("Demasiado texto para un código QR.")


def encode(text: str, level: str = "M", *, mask: int | None = None) -> list[list[bool]]:
    """La matriz del código (True = oscuro). Sin `mask`, la de menor penalización."""
    data = text.encode("utf-8")
    ver = choose_version(data, level)
    g = _Grid(ver)
    _draw_patterns(g, ver, level)
    _draw_data(g, _interleave(_bytes(data, ver, level), ver, level))
    if mask is None:
        scores = []
        for m in range(8):
            _apply_mask(g, m)
            _draw_format(g, level, m)
            scores.append(_penalty(g.dark))
            _apply_mask(g, m)              # otra vez la misma: se deshace
        mask = scores.index(min(scores))
    _apply_mask(g, mask)
    _draw_format(g, level, mask)
    return g.dark


def svg(text: str, level: str = "M", *, border: int = 4) -> str:
    """El código en SVG, con fondo blanco y su margen (4 módulos, como pide la norma)."""
    m = encode(text, level)
    n = len(m)
    parts = []
    for y, row in enumerate(m):
        x = 0
        while x < n:
            if row[x]:
                start = x
                while x < n and row[x]:
                    x += 1
                parts.append(f"M{start + border} {y + border}h{x - start}v1h-{x - start}z")
            else:
                x += 1
    side = n + 2 * border
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {side} {side}" shape-rendering="crispEdges">'
            f'<rect width="{side}" height="{side}" fill="#fff"/><path fill="#000" d="{"".join(parts)}"/></svg>')

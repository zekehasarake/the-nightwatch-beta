"""A QR code (version 4, level L, byte mode: up to 78 characters) as rows of 0 and 1, so the phone address is shown without asking any service.

python qr.py --check"""
import sys
SIZE, DATA, EXTRA = 33, 80, 20
EXP, LOG = [1] * 512, [0] * 256
for i in range(1, 512):
    EXP[i] = EXP[i - 1] << 1 ^ (0x11D if EXP[i - 1] & 128 else 0)
for i in range(255):
    LOG[EXP[i]] = i


def times(a, b):
    return EXP[LOG[a] + LOG[b]] if a and b else 0


def correction(data):
    g = [1]
    for i in range(EXTRA):
        g = [a ^ times(b, EXP[i]) for a, b in zip(g + [0], [0] + g)]
    rest = list(data) + [0] * EXTRA
    for i in range(len(data)):
        for j, x in enumerate(g):
            rest[i + j] ^= times(x, rest[i]) if j else 0
    return rest[len(data):]


def frame():
    """The fixed parts; None where the data goes."""
    m = [[None] * SIZE for _ in range(SIZE)]
    for x in range(SIZE):
        m[6][x] = m[x][6] = 1 - x % 2
    for cx, cy in ((3, 3), (SIZE - 4, 3), (3, SIZE - 4)):
        for y in range(max(0, cy - 4), min(SIZE, cy + 5)):
            for x in range(max(0, cx - 4), min(SIZE, cx + 5)):
                m[y][x] = int(max(abs(x - cx), abs(y - cy)) not in (2, 4))
    for y in range(24, 29):
        for x in range(24, 29):
            m[y][x] = int(max(abs(x - 26), abs(y - 26)) != 1)
    f = [int(x) for x in reversed("111011111000100")]  # level L, mask 0
    for i in range(15):
        x, y = (8, i) if i < 6 else (8, i + 1) if i < 8 else (7, 8) if i == 8 else (14 - i, 8)
        m[y][x] = f[i]
        x, y = (SIZE - 1 - i, 8) if i < 8 else (8, SIZE - 15 + i)
        m[y][x] = f[i]
    m[SIZE - 8][8] = 1
    return m


def path(m):
    """The free places in the order the data takes them."""
    for right in range(SIZE - 1, 0, -2):
        right -= right <= 6
        for v in range(SIZE):
            for x in (right, right - 1):
                y = v if (right + 1) & 2 else SIZE - 1 - v
                if m[y][x] is None:
                    yield x, y


def rows(text):
    raw = text.encode()
    if len(raw) > 78:
        raise ValueError("too long for this code")
    bits = "0100" + format(len(raw), "08b") + "".join(format(x, "08b") for x in raw) + "0000"
    data = [int(bits[i:i + 8], 2) for i in range(0, len(bits), 8)]
    data += [0xEC, 0x11] * 40
    data = data[:DATA]
    bits = "".join(format(x, "08b") for x in data + correction(data)) + "0" * 7
    m = frame()
    for (x, y), b in zip(list(path(m)), bits):
        m[y][x] = int(b) ^ (x + y) % 2 ^ 1
    return m


def check():
    assert correction([32, 91, 11, 120, 209, 114, 220, 77, 67, 64, 236, 17, 236, 17, 236, 17] + [0] * 0) and len(list(path(frame()))) == 807
    for text in ("http://helper.local:8096/" + "0123456789abcdef" * 2, "x" * 78):
        m = rows(text)
        bits = "".join(str(m[y][x] ^ (x + y) % 2 ^ 1) for x, y in path(frame()))
        words = [int(bits[i:i + 8], 2) for i in range(0, 800, 8)]
        for i in range(EXTRA):  # a sound code gives 0 at every root
            s = 0
            for w in words:
                s = times(s, EXP[i]) ^ w
            assert s == 0
        n = int(bits[4:12], 2)
        assert bits[:4] == "0100" and bytes(int(bits[12 + 8 * i:20 + 8 * i], 2) for i in range(n)).decode() == text
    print("qr.py OK")


if __name__ == "__main__":
    check() if sys.argv[1:] == ["--check"] else sys.exit(__doc__)

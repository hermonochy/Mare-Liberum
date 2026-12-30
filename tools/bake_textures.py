"""Generate the tileable textures and sprites in assets/textures.

The game only needs the images this writes. Run it again after changing a recipe:
    pip install numpy
    python tools/bake_textures.py
"""
import os
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import numpy as np  # noqa: E402
import pygame  # noqa: E402

OUTPUT = Path(__file__).resolve().parent.parent / "assets" / "textures"
TILE = 512


def fractal_noise(size, base_cells, octaves, seed, persistence=0.5, stretch=(1, 1)):
    """Tileable value noise in 0..1."""
    rng = np.random.default_rng(seed)
    total = np.zeros((size, size))
    amplitude, amplitude_sum = 1.0, 0.0
    for octave in range(octaves):
        cells_x = max(1, base_cells * stretch[0]) * 2 ** octave
        cells_y = max(1, base_cells * stretch[1]) * 2 ** octave
        grid = rng.random((cells_x, cells_y))
        x = np.arange(size) * cells_x / size
        y = np.arange(size) * cells_y / size
        x0, y0 = x.astype(int), y.astype(int)
        fx, fy = x - x0, y - y0
        fx, fy = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy)
        x1, y1 = (x0 + 1) % cells_x, (y0 + 1) % cells_y
        x0, y0 = x0 % cells_x, y0 % cells_y
        top = grid[np.ix_(x0, y0)] * (1 - fx)[:, None] + grid[np.ix_(x1, y0)] * fx[:, None]
        bottom = grid[np.ix_(x0, y1)] * (1 - fx)[:, None] + grid[np.ix_(x1, y1)] * fx[:, None]
        total += amplitude * (top * (1 - fy)[None, :] + bottom * fy[None, :])
        amplitude_sum += amplitude
        amplitude *= persistence
    total /= amplitude_sum
    return (total - total.min()) / (total.max() - total.min())


def cellular_noise(size, points, seed):
    """Tileable distances to the nearest and second-nearest random point."""
    rng = np.random.default_rng(seed)
    centres = rng.random((points, 2)) * size
    ax = np.arange(size, dtype=np.float32)
    nearest = np.full((size, size), 1e9, dtype=np.float32)
    second = np.full((size, size), 1e9, dtype=np.float32)
    owner = np.zeros((size, size), dtype=np.int32)
    for index, (cx, cy) in enumerate(centres):
        dx = np.abs(ax - cx)
        dy = np.abs(ax - cy)
        dx = np.minimum(dx, size - dx)[:, None]
        dy = np.minimum(dy, size - dy)[None, :]
        distance = np.sqrt(dx * dx + dy * dy)
        closer = distance < nearest
        second = np.where(closer, nearest, np.minimum(second, distance))
        owner = np.where(closer, index, owner)
        nearest = np.where(closer, distance, nearest)
    return nearest, second, owner


def relief(height, strength, light=(-0.6, -0.65, 0.48)):
    """Light a tileable height map from the north-west."""
    dx = (np.roll(height, -1, 0) - np.roll(height, 1, 0)) * strength
    dy = (np.roll(height, -1, 1) - np.roll(height, 1, 1)) * strength
    normal = np.stack([-dx, -dy, np.ones_like(dx)], -1)
    normal /= np.linalg.norm(normal, axis=-1, keepdims=True)
    direction = np.array(light) / np.linalg.norm(light)
    return np.clip(normal @ direction, 0.0, 1.0)


def wind_waves(size, seed, wind=(0.86, 0.5), longest=0.017, roughness=5.6, spread=1.6):
    """A tileable sea surface: random waves, mostly running with the wind."""
    rng = np.random.default_rng(seed)
    frequency = np.fft.fftfreq(size)
    kx, ky = np.meshgrid(frequency, frequency, indexing="ij")
    k = np.hypot(kx, ky)
    k[0, 0] = 1.0
    along = np.abs(kx * wind[0] + ky * wind[1]) / k
    spectrum = np.exp(-(longest / k) ** 2) / k ** roughness * along ** spread
    spectrum[0, 0] = 0.0
    waves = np.fft.ifft2(np.fft.fft2(rng.standard_normal((size, size))) * np.sqrt(spectrum)).real
    return (waves - waves.mean()) / waves.std()


def ridges(noise, sharpness):
    return (1 - np.abs(noise * 2 - 1)) ** sharpness


def cover_mask(noise, low, high):
    """Patches of cover: 0 where the noise is below low, 1 where it is above high."""
    amount = np.clip((noise - low) / (high - low), 0, 1)
    return amount * amount * (3 - 2 * amount)


def mix(low, high, amount):
    amount = np.clip(amount, 0, 1)[..., None]
    return np.asarray(low, float) * (1 - amount) + np.asarray(high, float) * amount


def save(name, rgb, alpha=None):
    size = rgb.shape[:2]
    surface = pygame.Surface(size, pygame.SRCALPHA if alpha is not None else 0, 32 if alpha is not None else 24)
    pygame.surfarray.pixels3d(surface)[:] = np.clip(rgb, 0, 255).astype(np.uint8)
    if alpha is not None:
        pygame.surfarray.pixels_alpha(surface)[:] = np.clip(alpha, 0, 255).astype(np.uint8)
    OUTPUT.mkdir(parents=True, exist_ok=True)
    pygame.image.save(surface, str(OUTPUT / name))
    print(name, size)


def bake_water():
    sea = wind_waves(TILE, 11)
    crests = sea - 0.32 * np.roll(np.abs(sea), 2, 0)
    light = relief(crests, 1.5)
    light = (light - light.mean()) / light.std()
    save("water.png", np.repeat((126 + np.clip(light, -2.4, 3.0) * 17)[..., None], 3, -1))

    crossing = np.clip(light[::-1], -2.4, 3.0)
    chop = wind_waves(TILE, 21, (0.7, 0.72), 0.04, 5.0, 2.4)
    facing = relief(chop, 1.3, (-0.45, -0.75, 0.5))
    facing = (facing - facing.mean()) / facing.std()
    patches = np.clip(fractal_noise(TILE, 4, 4, 22) * 2.4 - 0.9, 0, 1)
    glints = np.clip(facing - 1.25, 0, 1) * (0.25 + 0.75 * patches) * 0.92
    shading = np.abs(crossing) * np.where(crossing > 0, 0.030, 0.065)
    crests = np.where((crossing > 0)[..., None], (150, 200, 208), (2, 14, 26)) * ((1 - glints) * shading)[..., None]
    cover = glints + (1 - glints) * shading
    save("crests.png", (crests + np.array((232, 246, 240)) * glints[..., None]) / np.maximum(cover, 1e-6)[..., None], cover * 255)

    warp = fractal_noise(TILE, 6, 4, 23)
    caustics = ridges(np.roll(fractal_noise(TILE, 9, 3, 24, 0.45), 5, 1) * 0.72 + warp * 0.28, 15)
    save("caustics.png", np.full((TILE, TILE, 3), (214, 255, 240), float), caustics * 120)

    patches = fractal_noise(TILE, 3, 5, 31, 0.55)
    save("depths.png", np.repeat((172 + patches * 83)[..., None], 3, -1))

    save("currents.png", np.full((256, 256, 3), 255.0), cover_mask(fractal_noise(256, 3, 5, 32, 0.5), 0.36, 0.72) * 255)

    lace = ridges(fractal_noise(TILE, 14, 4, 41, 0.6), 9)
    body = np.clip(fractal_noise(TILE, 10, 5, 42, 0.6) * 1.9 - 0.62, 0, 1)
    save("foam.png", np.full((TILE, TILE, 3), (240, 249, 246), float), np.clip(lace * 0.8 + body * 0.75, 0, 1) * 255)
    bake_lather()


def bake_lather():
    """How soon froth disperses: subtracted from a wake's alpha, it leaves foam, then lace, then open water."""
    x, y = np.meshgrid(np.arange(TILE), np.arange(TILE), indexing="ij")
    bend_x = ((fractal_noise(TILE, 9, 4, 55, 0.6) - 0.5) * 74).astype(int)
    bend_y = ((fractal_noise(TILE, 9, 4, 56, 0.6) - 0.5) * 74).astype(int)
    web = np.zeros((TILE, TILE))
    for points, seed, weight, thickness in ((150, 51, 1.0, 8.0), (620, 52, 0.85, 4.6)):
        nearest, second, _ = cellular_noise(TILE, points, seed)
        lace = np.exp(-((second - nearest) / thickness) ** 2) * weight
        web = np.maximum(web, lace[(x + bend_x) % TILE, (y + bend_y) % TILE])
    grain = fractal_noise(TILE, 48, 3, 57, 0.6)
    clots = np.clip(fractal_noise(TILE, 10, 5, 54, 0.62) * 2.0 - 0.62, 0, 1)
    lasting = np.clip(web * 0.52 + clots * 0.62, 0, 1) * (0.62 + 0.38 * grain) + grain * 0.10
    save("lather.png", np.zeros((TILE, TILE, 3)), (1 - np.clip(lasting, 0, 1)) * 215)


def bake_ground():
    dunes = fractal_noise(TILE, 7, 5, 51, 0.55)
    grain = np.random.default_rng(52).random((TILE, TILE))
    ripple = relief(fractal_noise(TILE, 10, 3, 53, 0.5, (1, 4)), 7.0)
    sand = mix((196, 166, 112), (236, 214, 164), dunes) * (0.86 + 0.2 * ripple)[..., None] + (grain[..., None] - 0.5) * 16
    save("sand.png", sand)

    tufts = fractal_noise(TILE, 26, 4, 61, 0.62)
    meadow = fractal_noise(TILE, 5, 4, 62)
    grass = mix((74, 92, 44), (138, 144, 72), meadow) * (0.72 + 0.42 * relief(tufts, 6.5))[..., None]
    dry = np.clip(meadow * 3.2 - 2.1, 0, 1)
    save("grass.png", grass * (1 - 0.55 * dry[..., None]) + np.array((178, 156, 98)) * 0.55 * dry[..., None])

    near, _, owner = cellular_noise(TILE, 620, 71)
    crown = np.sqrt(np.clip(1 - (near / 15.0) ** 2, 0, 1))
    leaf = fractal_noise(TILE, 48, 3, 72, 0.65)
    light = relief(crown * 1.0 + leaf * 0.30, 5.0)
    tint = np.random.default_rng(73).random(620)[owner]
    canopy = mix((28, 62, 34), (74, 110, 46), tint) * (0.34 + 0.98 * light)[..., None] * (0.55 + 0.5 * crown)[..., None]
    save("jungle.png", canopy * 1.28)

    crag = fractal_noise(TILE, 6, 6, 81, 0.62)
    strata = relief(crag, 22.0)
    save("rock.png", mix((116, 108, 90), (182, 170, 144), crag) * (0.50 + 0.72 * strata)[..., None])

    light = relief(fractal_noise(TILE, 4, 4, 91, 0.45), 20.0)
    save("glades.png", np.full((TILE, TILE, 3), 255.0), cover_mask(fractal_noise(TILE, 5, 5, 61), 0.42, 0.53) * 255)
    save("crags.png", np.full((TILE, TILE, 3), 255.0), cover_mask(ridges(fractal_noise(TILE, 3, 5, 67), 1.6), 0.50, 0.78) * 255)
    save("hills.png", np.repeat(np.clip(204 + (light - light.mean()) * 170, 84, 255)[..., None], 3, -1))


def bake_sky():
    cover = np.clip(fractal_noise(TILE, 3, 6, 101, 0.52) * 2.4 - 1.12, 0, 1)
    save("cloud_shadows.png", np.zeros((TILE, TILE, 3)), cover * 96)
    mist = np.clip(fractal_noise(TILE, 3, 5, 111, 0.5) * 1.5 - 0.25, 0, 1)
    save("mist.png", np.full((TILE, TILE, 3), (203, 214, 214), float), mist * 190)


def bake_wood_and_paper():
    height, planks = 384, 6
    plank_height = height // planks
    rng = np.random.default_rng(121)
    y = np.arange(height)
    plank = y // plank_height
    within = (y % plank_height) / plank_height
    grain = fractal_noise(TILE, 4, 5, 122, 0.6, (1, 16))[:, :height]
    streaks = fractal_noise(TILE, 2, 4, 123, 0.62, (1, 48))[:, :height]
    shade = rng.uniform(0.84, 1.12, planks)[plank]
    seam = np.clip(np.minimum(within, 1 - within) * plank_height / 2.4, 0, 1)
    bevel = 1 + 0.16 * np.exp(-within * plank_height / 3.5)
    wood = mix((58, 36, 22), (116, 77, 46), grain * 0.55 + streaks * 0.55)
    wood = wood * (shade * bevel)[None, :, None] * (0.28 + 0.72 * seam)[None, :, None]
    ax = np.arange(TILE)
    for index in range(planks):
        joint = int(rng.integers(0, TILE))
        rows = plank == index
        gap = np.clip(np.abs((ax - joint + TILE // 2) % TILE - TILE // 2) / 1.8, 0, 1)
        wood[:, rows] *= (0.3 + 0.7 * gap)[:, None, None]
        for nail_x in (joint - 11, joint + 11):
            for nail_y in (0.24, 0.76):
                cy = (index + nail_y) * plank_height
                distance = np.hypot((ax - nail_x + TILE // 2) % TILE - TILE // 2, 0)[:, None]
                spot = np.hypot(distance, (y - cy)[None, :])
                wood = np.where((spot < 2.6)[..., None], np.array((34, 26, 22)), wood)
    save("wood.png", wood)

    fibre = fractal_noise(TILE, 40, 3, 131, 0.6)
    stain = fractal_noise(TILE, 3, 5, 132, 0.55)
    blotch = np.clip(fractal_noise(TILE, 6, 4, 133) * 2.6 - 1.75, 0, 1)
    paper = mix((214, 189, 140), (240, 222, 180), stain) + (fibre[..., None] - 0.5) * 13
    save("parchment.png", paper * (1 - 0.13 * blotch[..., None]))


def bake_puff(name, seed, colour):
    size = 96
    ax = (np.arange(size) - size / 2 + 0.5) / (size / 2)
    radius = np.hypot(ax[:, None], ax[None, :])
    noise = fractal_noise(size, 4, 4, seed, 0.6)
    body = np.clip(1.18 - radius * (0.78 + noise * 0.75), 0, 1) ** 1.35
    shade = relief(noise + (1 - radius) * 0.8, 3.2)
    save(name, np.asarray(colour, float)[None, None, :] * (0.72 + 0.42 * shade)[..., None], body * 255 * np.clip((1 - radius) * 6, 0, 1))


def bake_trees():
    columns, cell = 8, 96
    sheet = pygame.Surface((columns * cell, cell * 2), pygame.SRCALPHA)
    rng = np.random.default_rng(151)
    for index in range(columns):
        sheet.blit(draw_palm(cell, rng), (index * cell, 0))
        sheet.blit(draw_broadleaf(cell, rng), (index * cell, cell))
    pygame.image.save(sheet, str(OUTPUT / "trees.png"))
    print("trees.png", sheet.get_size())


def draw_palm(cell, rng):
    scale = 4
    big = pygame.Surface((cell * scale, cell * scale), pygame.SRCALPHA)
    centre = np.array((cell * scale / 2, cell * scale / 2))
    fronds = int(rng.integers(9, 13))
    turn = rng.uniform(0, np.pi * 2)
    for layer, (reach, tone) in enumerate(((0.47, 0.62), (0.40, 0.95))):
        for index in range(fronds):
            angle = turn + layer * 0.3 + index * 2 * np.pi / fronds + rng.uniform(-0.16, 0.16)
            length = cell * scale * reach * rng.uniform(0.82, 1.0)
            bend = rng.uniform(-0.5, 0.5)
            lit = tone * (1.0 + 0.32 * np.cos(angle + 2.3))
            colour = tuple(int(min(255, value * lit)) for value in (92, 138, 58))
            for step in np.linspace(0.08, 1, 30):
                spine = centre + length * step * np.array((np.cos(angle + bend * step), np.sin(angle + bend * step)))
                leaflet = length * 0.23 * np.sin(np.pi * min(1, step * 0.86 + 0.12))
                for side in (-1, 1):
                    tip_angle = angle + bend * step + side * 0.95
                    tip = spine + leaflet * np.array((np.cos(tip_angle), np.sin(tip_angle)))
                    pygame.draw.line(big, colour, spine, tip, scale)
    pygame.draw.circle(big, (110, 82, 46), centre, 3 * scale)
    return pygame.transform.smoothscale(big, (cell, cell))


def draw_broadleaf(cell, rng):
    scale = 4
    big = pygame.Surface((cell * scale, cell * scale), pygame.SRCALPHA)
    base = np.array(((44, 86, 40), (62, 102, 44), (84, 116, 50), (38, 76, 46))[int(rng.integers(0, 4))], float)
    middle = cell * scale / 2
    clumps = []
    for _ in range(64):
        angle, distance = rng.uniform(0, 2 * np.pi), cell * scale * 0.33 * np.sqrt(rng.random())
        clumps.append((middle + np.cos(angle) * distance, middle + np.sin(angle) * distance, rng.uniform(0.07, 0.13) * cell * scale))
    for x, y, radius in clumps:
        pygame.draw.circle(big, tuple((base * 0.45).astype(int)), (x + radius * 0.25, y + radius * 0.3), radius * 1.08)
    clumps.sort(key=lambda clump: -(clump[0] + clump[1]))
    for x, y, radius in clumps:
        light = 1.22 - 0.62 * ((x + y) / (cell * scale * 2))
        for shrink, lift in ((1.0, 0.78), (0.72, 0.98), (0.42, 1.18)):
            colour = tuple(int(min(255, value * light * lift)) for value in base)
            pygame.draw.circle(big, colour, (x - radius * (1 - shrink) * 0.5, y - radius * (1 - shrink) * 0.5), radius * shrink)
    return pygame.transform.smoothscale(big, (cell, cell))


def main():
    pygame.display.init()
    pygame.display.set_mode((1, 1))
    bake_water()
    bake_ground()
    bake_sky()
    bake_wood_and_paper()
    for index in range(4):
        bake_puff(f"spray_{index}.png", 141 + index, (243, 250, 248))
        bake_puff(f"smoke_{index}.png", 161 + index, (222, 214, 200))
    bake_trees()


if __name__ == "__main__":
    main()

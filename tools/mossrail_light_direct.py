"""Deterministic Lambert lights and actual scene-ray shadow samples."""
import math

from mossrail_document import fail

EPS = 1e-6


def dot(a, b):
    return sum(x*y for x, y in zip(a, b))


def plus(a, b):
    return [x+y for x, y in zip(a, b)]


def minus(a, b):
    return [x-y for x, y in zip(a, b)]


def scale(a, factor):
    return [x*factor for x in a]


def unit(a):
    length = math.hypot(*a)
    if not length or not math.isfinite(length):
        fail("MR_LIGHT_DIRECT", "Expected a nonzero finite light or surface direction.")
    return scale(a, 1 / length)


def cross(a, b):
    x, y, z = a
    u, v, w = b
    return [y*w-z*v, z*u-x*w, x*v-y*u]


def emitters(light, position, forward):
    if light["kind"] != "area" or light["size"] == 0:
        return [position]
    # The least parallel reference axis yields a stable orthonormal square.
    axis = min(range(3), key=lambda i: abs(forward[i]))
    ref = [int(i == axis) for i in range(3)]
    right = unit(cross(ref, forward))
    up = unit(cross(forward, right))
    width = light["size"]
    height = width
    return [plus(plus(position, scale(right, x * width / 3)), scale(up, y * height / 3))
            for y in (-1, 0, 1) for x in (-1, 0, 1)]


def cone(cosine, outer, inner):
    if cosine < outer:
        return 0.
    if cosine >= inner:
        return 1.
    t = (cosine-outer) / (inner-outer)
    return t*t*(3.-2.*t)


def direct(sample, lights, boxes, tick):
    """Return direct diffuse contribution and counted shadow-ray estimates."""
    from mossrail_light_geometry import cast

    p, n = sample["pos"], unit(sample["normal"])
    origin = plus(p, scale(n, EPS))
    rgb, rows, total_rays = [0., 0., 0.], {}, 0
    for light in sorted(lights, key=lambda item: item["id"]):
        kind = light["kind"]
        forward = unit(light["dir"]) if kind != "point" else None
        position = plus(light["pos"], scale(light["velocity"], tick)) if kind != "directional" else None
        locations = [None] if kind == "directional" else emitters(light, position, forward)
        potential, actual, rays, blocked = 0., 0., 0, 0
        for at in locations:
            spread = 1.
            if at is None:
                toward = scale(forward, -1)
                ray_direction, ray_limit = toward, light["range"]
            else:
                offset = minus(at, p)
                distance = math.hypot(*offset)
                if distance < EPS or distance >= light["range"]:
                    continue
                toward = scale(offset, 1/distance)
                spread = (1.-distance/light["range"]) ** 2
                if kind == "spot":
                    spread *= cone(-dot(toward, forward), light["outer"], light["inner"])
                elif kind == "area":
                    spread *= max(0., -dot(toward, forward))
                segment = minus(at, origin)
                ray_length = math.hypot(*segment)
                if ray_length <= EPS:
                    continue
                ray_direction, ray_limit = scale(segment, 1/ray_length), ray_length-EPS
            power = light["power"] * spread * max(0., dot(toward, n)) / len(locations)
            if power <= 0.:
                continue
            potential += power
            rays += 1
            if cast(origin, ray_direction, ray_limit, boxes, ignore=sample["id"]) is None:
                actual += power
            else:
                blocked += 1
        color = [x*y for x, y in zip(sample["albedo"], light["color"])]
        after = scale(color, actual)
        rows[light["id"]] = {"visibility": (rays-blocked)/rays if rays else 0.,
                             "unshadowed": scale(color, potential), "rgb": after,
                             "rays": rays, "blocked_rays": blocked}
        rgb = plus(rgb, after)
        total_rays += rays
    return {"rgb": rgb, "lights": rows, "shadow_rays": total_rays}

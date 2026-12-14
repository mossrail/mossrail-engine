"""Seeded scalar fields: square Perlin gradients, 2D simplex and Voronoi F1."""
import math

from mossrail_document import Fault

MASK = 0xFFFFFFFF
F2 = (math.sqrt(3.0) - 1.0) / 2.0
G2 = (3.0 - math.sqrt(3.0)) / 6.0
DIAGONAL = math.sqrt(0.5)
GRADIENTS = ((1.0, 0.0), (-1.0, 0.0), (0.0, 1.0), (0.0, -1.0),
             (DIAGONAL, DIAGONAL), (-DIAGONAL, DIAGONAL),
             (DIAGONAL, -DIAGONAL), (-DIAGONAL, -DIAGONAL))


def need(condition, message):
    if not condition:
        raise Fault("MR_PROC_SCHEMA", message)


def bounded(value, low, high):
    return type(value) is int and low <= value <= high


def mix32(value):
    """Avalanche a 32-bit counter or lattice key modulo 2**32."""
    value &= MASK
    value = ((value ^ (value >> 16)) * 0x7FEB352D) & MASK
    value = ((value ^ (value >> 15)) * 0x846CA68B) & MASK
    return value ^ (value >> 16)


def dot(seed, i, j, x, y):
    gx, gy = GRADIENTS[mix32(seed ^ mix32(i * 0x9E3779B9) ^ mix32(j * 0x85EBCA77)) & 7]
    return gx * x + gy * y


def quintic(t):
    return t*t*t * (t * (t*6.0 - 15.0) + 10.0)


def lerp(a, b, t):
    return a + (b-a)*t


def perlin(seed, x, y):
    # Four lattice corner gradients plus the improved quintic fade.
    i, j = math.floor(x), math.floor(y)
    u, v = x-i, y-j
    fx, fy = quintic(u), quintic(v)
    north = lerp(dot(seed, i, j, u, v), dot(seed, i+1, j, u-1.0, v), fx)
    south = lerp(dot(seed, i, j+1, u, v-1.0), dot(seed, i+1, j+1, u-1.0, v-1.0), fx)
    return lerp(north, south, fy) * math.sqrt(2.0)


def simplex(seed, x, y):
    # Skew the sample into the triangular lattice, then unskew its three vertices.
    skew = (x+y)*F2
    i, j = math.floor(x+skew), math.floor(y+skew)
    unskew = (i+j)*G2
    u, v = x-i+unskew, y-j+unskew
    p, q = (1, 0) if u > v else (0, 1)

    def corner(i, j, dx, dy):
        weight = 0.5 - dx*dx - dy*dy
        return weight**4 * dot(seed, i, j, dx, dy) if weight > 0.0 else 0.0

    return 70.0 * (corner(i, j, u, v) +
                   corner(i+p, j+q, u-p+G2, v-q+G2) +
                   corner(i+1, j+1, u-1.0+2.0*G2, v-1.0+2.0*G2))


def voronoi(width, height, seed, count):
    # Counter-based generator: odd increment visits all 32-bit states;
    # points are distributed in the continuous extent of the requested grid.
    def unit(counter):
        return (mix32(seed + counter*0x9E3779B9) + 0.5) / (MASK + 1)

    sites = [(unit(2*i+1)*width, unit(2*i+2)*height) for i in range(count)]
    diagonal = math.sqrt(width*width + height*height)
    return [[quantize(math.sqrt(min((x+0.5-sx)**2 + (y+0.5-sy)**2 for sx, sy in sites)) / diagonal)
             for x in range(width)] for y in range(height)]


def quantize(unit):
    return max(0, min(1000, math.floor(unit*1000.0 + 0.5)))


def generate(algorithm, width, height, seed, options):
    """Sample native scalar data (0–1000), not an image or an authored surface.

    Perlin/simplex use absolute cell centers divided by scale and thus share
    the same prefix across extents. Voronoi sites and F1 distance normalization
    are relative to the requested extent.
    """
    need(type(algorithm) is str and algorithm in ("perlin", "simplex", "voronoi"),
         "Expected perlin, simplex or voronoi procedural noise.")
    need(bounded(width, 1, 128) and bounded(height, 1, 128) and bounded(seed, 0, MASK),
         "Noise dimensions or unsigned 32-bit seed are out of bounds.")
    option = "sites" if algorithm == "voronoi" else "scale"
    need(type(options) is dict and options.keys() == {option} and bounded(options[option], 2, 64),
         "Expected exactly one algorithm-specific integer option from 2 to 64.")
    if algorithm == "voronoi":
        return voronoi(width, height, seed, options[option])
    scale = options[option]
    noise = perlin if algorithm == "perlin" else simplex
    return [[quantize(0.5 + 0.5*noise(seed, (x+0.5)/scale, (y+0.5)/scale))
             for x in range(width)] for y in range(height)]

"""Draw the expected contact placement for the test shapes, as SVGs for the design doc.

Run from this folder: uv run --no-project --with shapely --with matplotlib python draw_expected.py

The contacts are placed by hand from the design doc's rules; they show what we want, not what the
plugin does. The script checks them: every spot of an overhang within the maximum overhang distance
of a hold or a strand is shaded as held, and anything left over is drawn in red and reported.
Sizes match models/stl/support_tests.py. Maximum overhang distance 1 mm, maximum bridge distance 3 mm.
"""
import math
import textwrap
from itertools import combinations
from pathlib import Path

import matplotlib
matplotlib.use('svg')
import matplotlib.pyplot as plt
from matplotlib.patches import PathPatch
from matplotlib.path import Path as MplPath
import shapely
from shapely.geometry import LineString, Point, Polygon, box
from shapely.geometry.polygon import orient
from shapely.ops import nearest_points

REACH, SPAN = 1.0, 3.0
TIP = 0.4
IN = TIP / 2  # a contact on an edge moves in by half a tip, along its own layer, so the whole tip is under the part
HOLD = math.hypot(REACH, IN)  # it still holds what it held from the edge
HERE = Path(__file__).parent
MODEL, OVERHANG, HELD, LOOSE, CONTACT, STRAND = '#a7b0b3', '#f4d6a6', '#9fd8ae', '#e0453a', '#1f4e79', '#1f4e79'


def disc(radius, x=0.0, y=0.0):
    return Point(x, y).buffer(radius, quad_segs=32)


def ring(radius, count, offset=0.0, x=0.0, y=0.0):
    return [(x + radius * math.cos(math.radians(offset + i * 360 / count)),
             y + radius * math.sin(math.radians(offset + i * 360 / count))) for i in range(count)]


def outline_points(shape, step=0.25):
    return [xy for part in getattr(shape, 'geoms', [shape]) for xy in part.exterior.segmentize(step).coords[:-1]]


def flat(xy):
    return 0.0


def level(a, b, height):
    return abs(height(a) - height(b)) < 1e-6


def strands(footprint, contacts, model, height, base, strip):
    """Every strand: a printed line that runs straight from one hold to the next. That's across a gap between two
    parts of the model, or along the edge of the layer the holds are on, straying no more than TIP from the line
    contacts sit on, half a tip in.
    Both ends on the same layer; the model counts as being at `base`, the underside's lowest point.
    `strip`: the lowest layer is a narrow strip (a round rod or ring), so every line in it follows its edge."""
    whole = footprint if model is None else footprint.union(model)
    beside = whole.boundary.buffer(IN + TIP + 1e-6)

    def straight(line):  # on a slope each layer's edge runs across it, so level rows always follow one
        return strip or height is not flat or beside.covers(line)

    lines = [LineString([a, b]) for a, b in combinations(contacts, 2) if math.dist(a, b) <= SPAN and level(a, b, height)]
    lines = [line for line in lines if straight(line)]
    if model is not None:
        parts = list(getattr(model, 'geoms', [model]))
        for xy in contacts:
            for part in parts:
                if abs(height(xy) - base) > 1e-6:
                    continue
                ways = [LineString([xy, end]) for end in outline_points(part, 0.05) if math.dist(xy, end) <= SPAN]
                ways = [line for line in ways if straight(line)]
                if ways:
                    lines.append(min(ways, key=lambda line: (  # the one that follows the edge best, then the shortest
                        round(abs(whole.boundary.distance(line.centroid) - IN), 1), line.length)))
        for one, other in combinations(parts, 2):  # across a gap, like the posts under a bridge
            for a in outline_points(one):
                for b in outline_points(other):
                    if math.dist(a, b) <= SPAN:
                        lines.append(LineString([a, b]))
    return lines


def at_or_above(footprint, level_z, height):
    """The part of the footprint whose underside is on `level_z` or above: what a hold there can reach."""
    if height is flat:
        return footprint
    left, low, right, high = footprint.bounds
    step = 0.02
    cells = [box(x, y, x + step, y + step)
             for x in [left + i * step for i in range(int((right - left) / step) + 1)]
             for y in [low + j * step for j in range(int((high - low) / step) + 1)]
             if height((x + step / 2, y + step / 2)) >= level_z - 1e-6]
    return footprint.intersection(shapely.union_all(cells)) if cells else Polygon()


def held(footprint, contacts, model, height, strip=False):
    """Held: within the overhang distance of a hold or strand, on its layer or above (a hold only holds
    what prints after it)."""
    base = min(height(xy) for xy in outline_points(footprint, 0.05))
    lines = strands(footprint, contacts, model, height, base, strip)
    reach = [Point(xy).buffer(HOLD).intersection(at_or_above(footprint, height(xy), height)) for xy in contacts]
    reach += [line.buffer(HOLD).intersection(at_or_above(footprint, height(line.coords[0]), height))
              for line in lines]
    if model is not None:
        reach.append(model.buffer(REACH))
    return footprint.intersection(shapely.union_all(reach)), lines


def fill(ax, shape, colour, **style):
    for part in getattr(shape, 'geoms', [shape]):
        if part.is_empty or part.geom_type != 'Polygon':
            continue
        rings = [MplPath(ring.coords, closed=True) for ring in (orient(part).exterior, *orient(part).interiors)]
        ax.add_patch(PathPatch(MplPath.make_compound_path(*rings), color=colour, lw=0, **style))
        ax.update_datalim(part.exterior.coords)
        ax.autoscale_view()


SETTINGS = {  # the settings a diagram depends on, as named in the config dialog
    'bridge': f'Maximum bridge distance {SPAN:g} mm',
    'overhang': f'Maximum overhang distance {REACH:g} mm',
    'threshold': 'Threshold angle 30°',
    'tip': f'Tip diameter {TIP:g} mm',
}


def draw(name, title, note, footprint, contacts, model=None, side=None, uses=('bridge', 'overhang'), height=flat,
         outline=None, strip=False, middle=False):
    """Top view; `side` adds a side view: (outline as [(x, z)], contacts as [(x, z)], label). `strip`: see strands.
    `middle`: a flat area, whose middle no contact can hold: shown in tan instead of red, unless it's more than
    half the bridge distance from any hold.
    `uses`: the settings that decide this placement, shown under the title. `height(xy)`: the underside's
    height there, for slopes (strands need both ends on the same layer)."""
    good, lines = held(footprint, contacts, model, height, strip)
    loose = footprint.difference(good.buffer(1e-6))
    columns = 2 if side else 1
    fig, axes = plt.subplots(1, columns, figsize=(4.2 * columns, 4.2), squeeze=False)
    ax = axes[0][0]
    if model is not None:
        fill(ax, model, MODEL)
    if outline is not None:  # the whole part from above, where only some of it is overhang
        ax.plot(*outline.exterior.xy, color=MODEL, lw=1, ls='--')
    fill(ax, footprint, OVERHANG)
    fill(ax, good, HELD)
    if middle:
        fill(ax, loose, OVERHANG)
        near = [Point(xy) for xy in contacts] + lines + ([model] if model is not None else [])
        loose = loose.difference(shapely.union_all(near).buffer(SPAN / 2 + 0.01))
    fill(ax, loose, LOOSE)
    for line in lines:
        if any(Point(c).distance(Point(line.coords[0])) < 1e-9 for c in contacts) or model is None:
            ax.plot(*line.xy, color=STRAND, lw=0.8, alpha=0.8)
    if contacts:
        ax.scatter(*zip(*contacts), s=28, color=CONTACT, zorder=3)
    ax.set_title('from above', fontsize=9)
    if side:
        outline, tips, label = side
        sx = axes[0][1]
        sx.fill(*zip(*outline), color=MODEL, lw=0)
        if tips:
            sx.scatter(*zip(*tips), s=28, color=CONTACT, zorder=3)
            for x, z in tips:
                sx.plot([x, x], [z - 1.2, z], color=CONTACT, lw=1.5)
        sx.set_title(label, fontsize=9)
    for a in axes[0]:
        a.set_aspect('equal')
        a.tick_params(labelsize=7)
    fig.suptitle(f'{title}: {len(contacts)} contact{"" if len(contacts) == 1 else "s"}', fontsize=11, y=0.98)
    fig.text(0.5, 0.925, '\n'.join(SETTINGS[key] for key in uses), ha='center', va='top', fontsize=8.5,
             color='#333333', weight='bold', linespacing=1.4)
    note = textwrap.fill(note, 62 * columns)
    fig.text(0.5, 0.01, note, ha='center', va='bottom', fontsize=8)
    fig.tight_layout(rect=(0, 0.03 + 0.03 * note.count('\n') + 0.03, 1, 0.92 - 0.05 * len(uses)))
    fig.savefig(HERE / f'{name}.svg')
    plt.close(fig)
    print(f'{name:<14} {len(contacts):3d} contacts, unheld {loose.area:.3f} mm²')


# Bridges: a 1.5 mm wide bar between two 2 mm posts; the overhang is the bar between the posts.
for span, contacts in ((2, []),
                       (4, [(0, 0.75 - IN), (0, IN - 0.75)]),
                       (8, [(x, y) for y in (0.75 - IN, IN - 0.75) for x in (-4 / 3, 4 / 3)])):
    half = span / 2
    posts = shapely.union_all([box(-half - 2, -1, -half, 1), box(half, -1, half + 2, 1)])
    draw(f'bridge_{span}mm', f'Bridge, {span} mm span',
         'Posts (grey) hold the ends. Each edge is a strand from post to contact to post, no longer than 3 mm.',
         box(-half, -0.75, half, 0.75), contacts, posts, uses=('bridge',) if span <= SPAN else ('bridge', 'overhang'))

# Thin fin: 0.4 mm thick, 4 mm wide, reaching 2.5 mm past a column of radius 3.
column = disc(3)
draw('thin_fin', 'Thin edge reaching out 2.5 mm',
     'A contact at each corner, including where the edge leaves the column, so every side is straight between two '
     'contacts. The far side is longer than 3 mm, so it gets one halfway. None in the middle (tan): the loops there '
     'turn in mid-air and would miss it.',
     box(2.5, -2, 5.5, 2).difference(column),
     [(5.5 - IN, y) for y in (2 - IN, 0, IN - 2)] + [(2.9, 2 - IN), (2.9, IN - 2)], column,
     uses=('bridge', 'overhang', 'tip'), middle=True)

# Flat rod: 1 mm wide, 10 mm long, floating.
draw('rod_flat', 'Rod lying flat, floating',
     'Its bottom line is lowest, so contacts run down the middle, up to 3 mm apart, from end to end.',
     box(-5, -0.5, 5, 0.5), [(x, 0) for x in (IN - 5, -2.5, 0, 2.5, 5 - IN)],
     side=([(-5, 0), (5, 0), (5, 1), (-5, 1)], [(x, 0) for x in (IN - 5, -2.5, 0, 2.5, 5 - IN)], 'from the side'),
     uses=('bridge',), strip=True)

# Rod at 30°: its bottom line rises at the threshold angle, so it counts as overhang. Only a strip about
# 0.14 mm wide along the bottom is flatter than the threshold; the rest of the rod is steeper.
run = 10 * math.cos(math.radians(30))
tilt = math.tan(math.radians(30))
along = [i * 0.99 for i in range(9)]  # just under the overhang distance, so the strip's edges are held too
draw('rod_30', 'Rod at 30°, floating',
     'Sloped, so no strands, and each contact only holds the slope above it: a contact about every 1 mm up the middle of its underside, from its low end.',
     box(0, -0.07, run, 0.07), [(x, 0) for x in along],
     side=([(0, 0), (run, run * tilt), (run - 0.5, run * tilt + 0.87), (-0.5, 0.87)],
           [(x, x * tilt) for x in along], 'from the side'),
     uses=('overhang', 'threshold'), height=lambda xy: xy[0] * tilt, outline=box(-0.25, -0.5, run, 0.5))

# Wedge at 20°: sticks out 4 mm from a wall, its underside rising away from the wall.
wall = box(-2, -3, 0, 3)
rise = math.tan(math.radians(20))
tips = [(x, y) for x in (1, 2, 3) for y in (2 - IN, 0, IN - 2)]
draw('wedge_20', 'Wedge, underside rising at 20°',
     'Up the slope (X), the overhang distance applies: the wall holds the first 1 mm, then there is a row every 1 mm, '
     'and the last row holds the far edge. Along a row (Y), the bridge distance applies, because a row is level: '
     'the 4 mm width is more than one 3 mm strand, so each row gets a contact at both ends and one in the middle.',
     box(0, -2, 4, 2), tips, wall,
     side=([(-2, 0), (0, 0), (0, 3), (4, 3 + 4 * rise), (4, 9), (-2, 9)], [(x, 3 + x * rise) for x in (1, 2, 3)],
           'from the side'),
     uses=('overhang', 'bridge', 'threshold'), height=lambda xy: 3 + xy[0] * rise)

# Mushroom: a cap of radius 6 on a stem of radius 1.
stem = disc(1)
draw('mushroom', 'Flat cap (r 6) on a thin stem',
     'A large flat area, so a best effort. The outer loop can bridge between the contacts round the rim. The middle (tan) '
     'also gets contacts, so no gap across it is over 3 mm, but most of its lines still miss them.',
     disc(6).difference(stem), ring(6 - IN, 13) + ring(3.3, 10), stem, uses=('bridge', 'overhang', 'tip'), middle=True)

# Floating disc: radius 5.
DISC_INSIDE = [(x, y) for x, y in ((0, 0), *ring(2.8, 4), *ring(2, 4, 45))]
draw('floating_disc', 'Flat disc (r 5), floating',
     'A large flat area, so a best effort. The outer loop can bridge between the contacts round the rim. The middle (tan) '
     'also gets contacts, so no gap across it is over 3 mm, but most of its lines still miss them.',
     disc(5), DISC_INSIDE + ring(5 - IN, 11), uses=('bridge', 'overhang', 'tip'), middle=True)

# Flat torus: radius 5, tube 1 mm wide, floating.
draw('torus_flat', 'Ring lying flat, floating',
     'Its bottom circle is lowest, so contacts run round it, up to 3 mm apart. Between them it strays about 0.2 mm '
     'from a straight line, less than a tip diameter, so it can bridge.',
     disc(5.5).difference(disc(4.5)), ring(5, 11), uses=('bridge', 'tip'), strip=True)


# Stability: how tall a part may stand over its holds, for how wide they are.
RATIO = 2.0
ENOUGH = 1.0  # less of the part than this left above a new contact isn't worth one
WIDENED, SIDE = '#c2571a', '#7b3fa0'


def upright(spots, z):
    """Contacts under the part, as (x, y, z, radius)."""
    return [(x, y, z, TIP / 2) for x, y in spots]


def base_width(holds):
    """Short side of the smallest rectangle around the holds, seen from above, to the outer edges of the tips.
    A side contact counts to the wall it touches, so its radius is 0."""
    around = shapely.union_all([Point(x, y).buffer(size, 32) if size else Point(x, y) for x, y, _, size in holds])
    corners = list(around.convex_hull.minimum_rotated_rectangle.exterior.coords)
    return min(math.dist(corners[0], corners[1]), math.dist(corners[1], corners[2]))


def steady_to(holds):
    """The height the part is steady up to on these holds."""
    return max(hold[2] for hold in holds) + RATIO * base_width(holds)


def stability_contacts(sag, top, under, walls):
    """Contacts at each height the part gets too tall, until less than ENOUGH of it is left: (under it, on its
    walls). `under(z)`: the spots under its outward-leaning surface there, all used, or none. `walls(z)`: the places for a
    side contact; the one that widens the base most, then the one farthest from the last side contact."""
    below, sides = [], []
    while top - steady_to(sag + below + sides) >= ENOUGH - 1e-6:
        holds = sag + below + sides
        z = steady_to(holds)
        if under(z):
            below += upright(under(z), z)
        else:
            sides.append(max(((x, y, z, 0) for x, y in walls(z)), key=lambda c: (
                round(base_width(holds + [c]), 3), math.dist(c[:2], sides[-1][:2]) if sides else 0)))
    return below, sides


def draw_stability(name, title, note, plan, profile, sag, under=lambda z: [], walls=lambda z: [], across=0, uses=()):
    """Three views: the holds from above, then the part from the side on its sag contacts alone, and with the
    stability contacts. `plan`: the part from above. `profile`: its side view. `under`, `walls`: see
    stability_contacts. `across`: the axis the side views show (0 x, 1 y). `uses`: settings that matter besides
    the stability ones."""
    top = profile.bounds[3]
    widened, sides = stability_contacts(sag, top, under, walls)
    fig, (above, before, after) = plt.subplots(1, 3, figsize=(10.5, 5.2))
    above.plot(*plan.exterior.xy, color=MODEL, lw=1.2)
    fill(above, shapely.union_all([Point(c[:2]).buffer(c[3]) for c in sag + widened]).convex_hull, HELD)
    groups = ((sag, CONTACT, 'o', 'sag contact'), (widened, WIDENED, 's', 'angled, under it'),
              (sides, SIDE, '^', 'angled, on its wall'))
    for contacts, colour, marker, label in groups:
        if contacts:
            above.scatter([c[0] for c in contacts], [c[1] for c in contacts], s=34, color=colour, marker=marker,
                          label=label, zorder=3)
    above.set_title(f'from above: base {base_width(sag + widened):.1f} mm wide', fontsize=9)
    low, high = profile.bounds[0] - 1.8, profile.bounds[2] + 1.8
    for ax, contacts, leaning, label in ((before, sag, [], 'sag contacts only'),
                                         (after, sag + widened, sides, 'with stability contacts')):
        limit = steady_to(contacts + leaning)
        fill(ax, profile.intersection(box(-99, -99, 99, limit)), HELD)
        spare = top - limit  # left alone when it's under ENOUGH
        rest = LOOSE if spare >= ENOUGH else OVERHANG
        fill(ax, profile.intersection(box(-99, limit, 99, 99)), rest)
        verdict = 'steady to the top'
        if spare > 1e-6:
            ax.axhline(limit, color=rest, lw=1, ls='--')
            verdict = (f'too tall above {limit:.1f} mm' if spare >= ENOUGH else
                       f'steady to {limit:.1f} mm, last {spare:.1f} mm left alone')
        for c in contacts:
            colour, marker = (WIDENED, 's') if c in widened else (CONTACT, 'o')
            lean = c[across] / max(math.hypot(c[0], c[1]), 1e-9) * 0.7 if c in widened else 0  # a 1 mm tip at 45°
            ax.plot([c[across], c[across] + lean, c[across] + lean], [c[2], c[2] - abs(lean), -1.5], color=colour, lw=1.5)
            ax.scatter(c[across], c[2], s=28, color=colour, marker=marker, zorder=3)
        for c in leaning:
            out = c[across] / math.hypot(c[0], c[1]) if across == 0 else math.copysign(1, c[1])  # a tip leaning towards or away from us looks upright
            ax.plot([c[across], c[across] + out], [c[2], c[2] - 1], color=SIDE, lw=1.5)
            ax.scatter(c[across], c[2], s=34, color=SIDE, marker='^', zorder=3)
        ax.set_xlim(low, high)
        ax.set_ylim(-1.5, top + 0.8)
        ax.set_title(f'{label}:\n{verdict}', fontsize=9)
    for ax in (above, before, after):
        ax.set_aspect('equal')
        ax.tick_params(labelsize=7)
    fig.suptitle(title, fontsize=11, y=0.98)
    settings = [f'Height to base ratio {RATIO:g}', 'Side contacts on', SETTINGS['tip'], *(SETTINGS[key] for key in uses)]
    fig.text(0.5, 0.925, '\n'.join(settings), ha='center', va='top',
             fontsize=8.5, color='#333333', weight='bold', linespacing=1.4)
    note = textwrap.fill(note, 140)
    fig.text(0.5, 0.01, note, ha='center', va='bottom', fontsize=8)
    foot = 0.05 + 0.03 * note.count('\n')
    fig.legend(*above.get_legend_handles_labels(), loc='lower center', bbox_to_anchor=(0.5, foot), ncols=3,
               fontsize=8, frameon=False)
    fig.tight_layout(rect=(0, foot + 0.06, 1, 0.92 - 0.04 * len(settings)))
    fig.savefig(HERE / f'{name}.svg')
    plt.close(fig)
    print(f'{name:<16} steady to {steady_to(sag):.2f} on sag contacts, from below at '
          f'{sorted({round(c[2], 2) for c in widened})}, from the side at {[round(c[2], 2) for c in sides]}, '
          f'then steady to {steady_to(sag + widened + sides):.2f} of {top:g}')


# Upside-down cone: radius 2.5 at the top, 5 mm tall, its point at the bottom, floating. Its sides are steeper
# than the threshold, so sagging only needs the contact at its tip.
draw_stability('stability_cone', 'Cone, point down, floating',
               'One tip is steady to twice its width. There the cone gets three angled contacts round it, and three more '
               'once it gets too tall for those. That base is wide enough for the rest.',
               disc(2.5), Polygon([(0, 0), (2.5, 5), (-2.5, 5)]), upright([(0, 0)], 0),
               under=lambda z: ring(z / 2, 3, 90))

# Floating column: radius 0.75, 15 mm tall, flat bottom.
draw_stability('stability_column', 'Column, floating, 15 mm tall',
               'Its flat bottom gets three contacts round the edge. Its walls are vertical, so each time it gets too '
               'tall over its last hold, it gets a side contact, where that widens its base most.',
               disc(0.75), box(-0.75, 0, 0.75, 15), upright(ring(0.75 - IN, 3, 90), 0),
               walls=lambda z: ring(0.75, 8), uses=('bridge',))

# Upright blade: 1.2 mm thick, 10 mm long, 12 mm tall, with a flat bottom.
draw_stability('stability_blade', 'Blade standing on its edge, 1.2 mm thick, floating (side views are end-on)',
               'Contacts along both edges of its flat bottom make a base as wide as the blade, and it can never get '
               'wider. So it gets a side contact every 2.4 mm, on alternating sides and towards alternating ends.',
               box(-5, -0.6, 5, 0.6), box(-0.6, 0, 0.6, 12),
               upright([(x, y) for y in (0.6 - IN, IN - 0.6) for x in (-4.8, -2.4, 0, 2.4, 4.8)], 0),
               walls=lambda z: [(-4, 0.6), (4, 0.6), (-4, -0.6), (4, -0.6)], across=1, uses=('bridge',))


# Edges of flat bottoms that start in mid-air: contacts just inside the edge, spaced along it by two limits.
def edge_spots(shape):
    """Spots along the edge: neighbours no more than SPAN apart, with the edge between them straying no more
    than TIP from the straight line. The fewest that fit (at least three), then evened out."""
    points = [Point(xy) for xy in shape.exterior.segmentize(0.02).coords[:-1]]

    def walk(scale):
        picks, last = [0], 0
        for i in range(1, len(points) + 1):
            here = points[i % len(points)]
            chord = LineString([points[last], here])
            if chord.length > SPAN * scale or max((p.distance(chord) for p in points[last + 1:i]), default=0) > TIP * scale:
                last = i - 1
                picks.append(last)
        return picks

    fewest, low, high = max(3, len(walk(1))), 0.05, 1.0
    if len(walk(1)) < 3:
        return [(p.x, p.y) for p in (points[len(points) * k // 3] for k in range(3))]
    for _ in range(14):  # the tightest limits that need no more contacts: the most even spacing
        middle = (low + high) / 2
        low, high = (low, middle) if len(walk(middle)) <= fewest else (middle, high)
    return [(points[i].x, points[i].y) for i in walk(high)]


def draw_edges(name, shapes):
    fig, axes = plt.subplots(2, 2, figsize=(9, 10.4))
    for ax, (title, shape, inside) in zip(axes.flat, shapes):
        spots = edge_spots(shape)
        inner = shape.buffer(-IN).exterior  # half a tip in, so the whole tip is under the part
        contacts = [nearest_points(inner, Point(xy))[0].coords[0] for xy in spots]
        straight = Polygon(spots)
        gaps = [math.dist(a, b) for a, b in zip(contacts, contacts[1:] + contacts[:1])]
        bow = max(Point(xy).distance(straight.exterior) for xy in shape.exterior.segmentize(0.02).coords)
        fill(ax, shape, OVERHANG)
        fill(ax, shape.intersection(straight), LOOSE if inside else HELD, alpha=0.35 if inside else 1)
        if inside:  # the lines filling the middle, 0.2 mm apart
            for offset in range(-60, 61):
                line = LineString([(-9, offset * 0.2), (9, offset * 0.2)]).intersection(shape.buffer(-0.4))
                if not line.is_empty:
                    ax.plot(*line.xy, color=LOOSE, lw=0.5)
        ax.plot(*shape.exterior.xy, color=MODEL, lw=1.5)
        ax.plot(*straight.exterior.xy, color=STRAND, lw=1, ls='--')
        for x, y in contacts + inside:
            fill(ax, disc(TIP / 2, x, y), CONTACT, zorder=3)
        verdict = f'{len(contacts)} round the edge' + (f' + {len(inside)} inside' if inside else '')
        ax.set_title(f'{title}\n{verdict}\nup to {max(gaps):.1f} mm apart, bow {bow:.1f} mm', fontsize=9)
        ax.set_aspect('equal')
        ax.tick_params(labelsize=7)
        print(f'{name}: {title}: {verdict}, gaps {min(gaps):.2f} to {max(gaps):.2f}, bow {bow:.2f}')
    fig.suptitle('Flat bottoms starting in mid-air, from above', fontsize=11, y=0.985)
    fig.text(0.5, 0.955, f'{SETTINGS["bridge"]}\n{SETTINGS["tip"]}', ha='center', va='top', fontsize=8.5,
             color='#333333', weight='bold', linespacing=1.4)
    fig.text(0.5, 0.012, textwrap.fill(
        'Dots are contacts at their real size, half a tip in from the edge. Dashed: straight lines between their spots '
        'on the edge, which the outer loop would pull towards. Tan: the bow, '
        'where the edge strays from that line. Green: small enough to be held from its edge. Red: a large flat area, '
        'where most lines in the middle miss every contact. It gets contacts as a best effort, and a warning.', 125),
        ha='center', va='bottom', fontsize=8)
    fig.subplots_adjust(left=0.06, right=0.97, bottom=0.09, top=0.85, hspace=0.38)
    fig.savefig(HERE / f'{name}.svg')
    plt.close(fig)


draw_edges('flat_bottoms', (
    ('Column, 1.5 mm across', disc(0.75), []),
    ('Column, 3 mm across', disc(1.5), []),
    ('Boot sole, 7 mm long, 2.8 mm wide', shapely.union_all([disc(1.4, 2.1), disc(1.1, -2.4)]).convex_hull, []),
    ('Disc, 10 mm across: large flat area', disc(5), DISC_INSIDE)))

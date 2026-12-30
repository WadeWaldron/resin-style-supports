"""Runs Resin Style Supports' planner on synthetic models, without OrcaSlicer.

    uv run --no-project --with shapely --with numpy python -I test_resin_style_supports.py

Each model is built as layers of shapely polygons. The `orca` module is stubbed: most tests run only the
pure geometry code, and test_orca runs whole slices on a small stand-in for Orca's objects.
"""
import importlib.util
import json
import math
import sys
import types
from itertools import product
from pathlib import Path

import numpy as np
import shapely
from shapely.geometry import LineString, Point, Polygon, box

orca = types.ModuleType('orca')
orca.slicing = types.SimpleNamespace(SlicingPipelineCapabilityBase=object)
orca.base = object
orca.plugin = lambda cls: cls
orca.register_capability = lambda cls: None
sys.modules['orca'] = orca

PLUGIN = Path(__file__).with_name('resin_style_supports.py')
spec = importlib.util.spec_from_file_location('resin_style_supports', PLUGIN)
plugin = importlib.util.module_from_spec(spec)
spec.loader.exec_module(plugin)
LOADED = set(sys.modules)


def disc(radius, x=0.0, y=0.0):
    return Point(x, y).buffer(radius, quad_segs=32)


def flared(z):
    """Pedestal r3, 16° flared underside r3 -> r10, cylinder r10, flat tab."""
    if z < 4:
        shape = disc(3)
    elif z < 6:
        shape = disc(3 + 7 * (z - 4) / 2)
    else:
        shape = disc(10)
    return shapely.union_all([shape, box(9, -2, 14, 2)]) if z > 7 else shape


def ledge(z):
    """Wide flat ledge on a single thin stem."""
    return disc(1) if z < 5 else disc(8)


def spike(z):
    """Downward cone, tip at Z 2, joining a floating plate at Z 8."""
    if z < 2:
        return None
    if z < 8:
        return disc(0.05 + 0.6 * (z - 2) / 6)
    return disc(8)


def arm_over_skirt(z):
    """A column with a skirt at Z 2 and an arm reaching out over it at Z 5."""
    shapes = [disc(2)]
    if 2 <= z < 3:
        shapes.append(disc(6))
    if 5 <= z < 6:
        shapes.append(box(0, -1, 8, 1))
    return shapely.union_all(shapes)


def tiny_bumps(z):
    """A column with 0.5 mm square bumps at several heights."""
    shapes = [disc(3)]
    for height in (2, 3, 4, 5):
        if height <= z < height + 0.5:
            shapes.append(box(2.9, -0.25, 3.4, 0.25))
    return shapely.union_all(shapes)


def crease(z):
    """A column with a small bump that starts 0.03 mm off its side at Z 4: prints off the wall."""
    shapes = [disc(3)]
    if 4 <= z < 4.5:
        shapes.append(box(3.03, -0.3, 3.6, 0.3))
    return shapely.union_all(shapes)


def flat_edge(z):
    """A column with a thin (0.3 mm) edge that sticks out 2 mm, nearly flat, from Z 4: under 1 mm² seen from above."""
    shapes = [disc(3)]
    if 4 <= z < 5:
        shapes.append(box(2.95, -0.15, 3 + 2 * min(1.0, (z - 4) / 0.3), 0.15))
    return shapely.union_all(shapes)


def wall_ledge(z):
    """A ledge at Z 4 sticking out from a column: contacts next to the column wall."""
    return disc(2) if z < 4 else disc(6)


def lifted_boot(z):
    """A column from the bed, and a boot that starts at a point at Z 2 in mid-air.

    The boot widens to 5 × 3 mm by Z 5 with steep (about 50°) sides, so no normal overhang
    contacts, rises as a 2 × 2 mm leg, and joins a body at Z 9.
    """
    if z >= 9:
        return box(-3, -3, 11, 3)
    shapes = [disc(2)]
    if 2 <= z < 5:
        grow = (z - 2) / 3
        shapes.append(box(8 - 0.05 - 2.45 * grow, -0.05 - 1.45 * grow, 8 + 0.05 + 2.45 * grow, 0.05 + 1.45 * grow))
    elif 5 <= z < 6:
        shapes.append(box(5.5, -1.5, 10.5, 1.5))
    elif 6 <= z:
        shapes.append(box(7, -1, 9, 1))
    return shapely.union_all(shapes)


def lifted_hem(z):
    """A lifted figure's hem: starts in mid-air at Z 2 and spreads gently to r 8 by Z 2.8, then a column."""
    if z < 2:
        return None
    if z < 2.8:
        return disc(0.05 + 7.95 * (z - 2) / 0.8)
    return disc(8) if z < 3.5 else disc(4)


def canopy(z):
    """A wide square base, a thin column, and a flat plate 18 mm up: nothing under the plate can reach the bed."""
    if z < 2:
        return box(-15, -15, 15, 15)
    if z < 20:
        return disc(1.5)
    return disc(7) if z < 21 else None


def tucked_island(z):
    """An island starting in mid-air at Z 5 over (0, 0), beside a thin post that rises to Z 4.5.

    The post (r 0.31 at x 0.45) comes within 0.14 mm of the line straight below the island but never
    under it, so a vertical tip or pillar can't keep the xy distance there; a leaned tip can.
    """
    shapes = []
    if z < 4.5:
        shapes.append(disc(0.31, 0.45))
    if 5 <= z < 5.5:
        shapes.append(disc(0.05 + 0.95 * (z - 5) / 0.5))
    elif z >= 5.5:
        shapes.append(disc(1))
    return shapely.union_all(shapes) if shapes else None


def crowded_pair(island):
    """A wide slab, an island at (0, 0) starting at Z 4, and 2 mm away either an island or a ledge at Z 3.

    The slab blocks every route to the bed, so all supports stand on the model (on build plate only off).
    """
    def model(z):
        shapes = [box(-6, -6, 6, 6)] if z < 1 else []
        if 4 <= z < 6:
            shapes.append(disc(min(0.8, 0.05 + 0.75 * (z - 4) / 0.3)))
        if island and 3 <= z < 3.5:
            shapes.append(disc(min(0.8, 0.05 + 0.75 * (z - 3) / 0.3), 2))
        if not island and 1 <= z < 3.5:
            shapes.append(disc(1.4 if z >= 3 else 0.3, 2))  # reaches 1.1 mm past its stem: needs a contact
        return shapely.union_all(shapes) if shapes else None
    return model


def tucked_shelf(z):
    """An island at Z 5 beside a post up to Z 4.8, over a shelf at Z 3: a leaned tip lands less than a landing above it."""
    shapes = []
    if z < 3:
        shapes.append(box(-4, -4, 4, 4))
    elif z < 4.8:
        shapes.append(disc(0.31, 0.45))
    if 5 <= z < 5.5:
        shapes.append(disc(0.05 + 0.95 * (z - 5) / 0.5))
    elif z >= 5.5:
        shapes.append(disc(1))
    return shapely.union_all(shapes) if shapes else None


def split_post(z):
    """A slab that splits at Z 1 into a fat column and a thin post (r 0.4), both rising to Z 12."""
    if z < 1:
        return box(-8, -3, 5, 3)
    return shapely.union_all([disc(3, -4), disc(0.4, 3)])


def hanging_post(z):
    """A thin post (r 0.4) that starts in mid-air at Z 2 and rises to a plate at Z 10, beside a column."""
    shapes = [disc(2.5, -6)]
    if 2 <= z < 10:
        shapes.append(disc(0.4))
    elif z >= 10:
        shapes.append(box(-8, -2, 2, 2))
    return shapely.union_all(shapes)


def split_rejoin(z):
    """A block that splits at Z 3 into a column (r 1.2) and a thin post (r 0.4), which rejoin at Z 9."""
    if z < 3 or z >= 9:
        return box(-3, -3, 3, 3)
    return shapely.union_all([disc(1.2, -1.8), disc(0.4, 2)])


def bridge(span):
    """A 1.5 mm wide bar across two posts, `span` apart, at Z 3."""
    half = span / 2
    posts = shapely.union_all([box(-half - 2, -1, -half, 1), box(half, -1, half + 2, 1)])
    return lambda z: posts if z < 3 else box(-half - 2, -0.75, half + 2, 0.75)


def wedge(z):
    """A wall with a 4 mm wedge sticking out from Z 3, its underside rising at 20°."""
    wall = box(-2, -3, 0, 3)
    return wall if z < 3 else shapely.union_all([wall, box(0, -2, min(4, (z - 3) / math.tan(math.radians(20))), 2)])


def rod(z):
    """A round rod, 1 mm thick and 10 mm long, lying flat in mid-air from Z 3."""
    if not 3 < z < 4:
        return None
    half = math.sqrt(0.25 - (z - 3.5) ** 2)
    return box(-5, -half, 5, half)


def floating(shape, height):
    """A straight-sided part starting in mid-air at Z 3."""
    return lambda z: shape if 3 < z < 3 + height else None


def cone(z):
    """A cone, point down, starting in mid-air at Z 3 and as wide as it is tall (5 mm)."""
    return disc((z - 3) / 2) if 3 < z < 8 else None


MODELS = {
    'lifted boot': (lifted_boot, 11),
    'lifted hem': (lifted_hem, 6),
    'flared': (flared, 8),
    'ledge': (ledge, 6),
    'spike': (spike, 10),
    'arm over skirt': (arm_over_skirt, 6),
    'tiny bumps': (tiny_bumps, 6),
    'crease': (crease, 6),
    'wall ledge': (wall_ledge, 6),
    'flat edge': (flat_edge, 6),
}


def layers_for(model, height, layer):
    layers = []
    z = 0.0
    while z < height - 1e-9:
        shape = model(z + layer / 2)
        layers.append(plugin._Slice(z, z + layer, shape if shape is not None else shapely.Polygon()))
        z += layer
    return layers


BASELINE = {'xy_distance': 0.35, 'vertical_contact_gap_layers': 0, 'max_overhang_distance': 1.0, 'max_tips_per_pillar': 8,
            'height_to_base_ratio': 3.0, 'foot_brim_width': 0, 'side_contacts': False,
            'tip_diameter': 0.8}


merge = plugin._merge


def counted_merge(routes):
    """The plugin's merge step, noting how many bed pillars there were before it."""
    routes.unmerged = sum(pillar.member.foot for pillar in routes.pillars)
    merge(routes)


plugin._merge = counted_merge


def plan(model, height, layer, **overrides):
    settings = plugin._settings('{}')
    settings.update(BASELINE)  # keep counts comparable with earlier results
    settings.update(overrides)
    layers = layers_for(model, height, layer)
    routes = plugin._plan(layers, settings, 30, settings['on_build_plate_only'], lambda: False)
    return layers, routes


failures = []
ran = {}  # (name, layer) -> (layers, routes, sections): every plan the xy distance check looks at


def check(condition, message):
    if not condition:
        failures.append(message)


def keep(name, layer, layers, routes):
    """Record a plan for the xy distance check, and return its sections."""
    sections = routes.sections()
    ran[name, layer] = (layers, routes, sections)
    return sections


def contacts_in(routes, low, high, left, right):
    return [member for member in routes.members if member.contact and low <= member.top < high
            and left <= member.end[0] <= right]


def fin(z):
    """A column (r 3) with a flat edge from Z 3, 4 mm wide and 0.4 mm thick, reaching 2.5 mm past it."""
    return shapely.union_all([disc(3), box(2.5, -2, 5.5, 2)]) if 3 <= z < 3.4 else disc(3)


def along_edge(a, b, radius, stem, tip, rise):
    """True if the line from a to b follows the disc's rim or the stem's: elsewhere a flat disc can't bridge.
    With a `rise` (mm up per mm out), each layer has a rim of its own, so level lines round the slope count too."""
    if rise:
        level = abs(math.hypot(*a) - math.hypot(*b)) * rise <= 0.1 + 0.05
        inmost = LineString([a, b]).distance(Point(0, 0))
        return level and inmost >= min(math.hypot(*a), math.hypot(*b)) - 1.5 * tip - 0.05
    beside = shapely.union_all([disc(r).exterior for r in (radius, stem) if r]).buffer(1.5 * tip + 0.05)
    return beside.covers(LineString([a, b]))


def holds(routes, radius, stem, name, rise=0):
    """A flat disc of `radius` around (0, 0), grown from a stem of radius `stem` (0: an island), is held: every
    spot within the maximum overhang distance of the stem, a contact, or a line along the rim between two contacts
    no longer than the bridge distance. In the middle, half the bridge distance will do. Contacts sit up to half a tip in, and spots are 0.25 mm apart, so allow for both."""
    settings = routes.settings
    ends = [member.end for member in routes.members if member.contact]
    held = [Point(xy) for xy in ends] + ([disc(stem)] if stem else [])
    held += [LineString([a, b]) for i, a in enumerate(ends) for b in ends[:i]
             if math.dist(a, b) <= settings['max_bridge_distance']
             and along_edge(a, b, radius, stem, settings['tip_diameter'], rise)]
    held = shapely.union_all(held)
    spots = [Point(radius * math.cos(a / 100 * math.tau), radius * math.sin(a / 100 * math.tau)) for a in range(100)]
    middle = [Point(x / 4, y / 4) for x in range(-4 * radius, 4 * radius + 1) for y in range(-4 * radius, 4 * radius + 1)
              if math.hypot(x / 4, y / 4) < radius]
    if rise:
        spots, middle = spots + middle, []
    for where, limit in ((spots, settings['max_overhang_distance']), (middle, settings['max_bridge_distance'] / 2)):
        far = max((held.distance(spot) for spot in where), default=0)
        check(far <= limit + 0.3, f'{name}: a spot is {far:.2f} mm from a hold, limit {limit}')


def braces(routes):
    """Slanted members between two pillars (branches carrying a leaned tip end away from any pillar)."""
    pillars = {p.member.start for p in routes.pillars}
    return [m for m in routes.members if not m.contact and m.start != m.end and m.start in pillars and m.end in pillars]


def top_width(routes, sections, member):
    """Width of the piece of a member's top layer that holds its end."""
    top = routes.indices(member)[-1]
    piece = [part for part in plugin._parts(sections.get(top), 'Polygon') if part.distance(Point(member.end)) < 1e-6]
    return max((part.bounds[2] - part.bounds[0] for part in piece), default=0)


def test_models():
    """Every model at three layer heights: contact counts barely change with layer height."""
    print(f"{'model':<16}{'layer':>6}{'routed':>8}{'dropped':>9}{'pillars':>9}")
    for name, (model, height) in MODELS.items():
        for layer in (0.04, 0.08, 0.2):
            layers, routes = plan(model, height, layer)
            keep(name, layer, layers, routes)
            print(f'{name:<16}{layer:>6}{routes.accepted:>8}{routes.rejected:>9}{len(routes.pillars):>9}')
    for name in MODELS:
        counts = [ran[name, layer][1].accepted + ran[name, layer][1].rejected for layer in (0.04, 0.08, 0.2)]
        check(max(counts) <= max(2, 1.5 * min(counts)), f'{name}: contact count changes with layer height {counts}')


def test_sampling():
    """Coverage, spike tips, stacked features, small bumps held by the wall, and thin far edges."""
    reach = BASELINE['max_overhang_distance']
    routes = ran['ledge', 0.04][1]
    check(routes.accepted >= 12, f'ledge: expected the 8 mm ledge to be covered, got {routes.accepted} contacts')
    holds(routes, 8, 1, 'ledge')
    for layer in (0.04, 0.08, 0.2):
        routes = ran['flat edge', layer][1]
        ends = [member.end for member in routes.members if member.contact]
        check(any(xy[0] > 5 - reach for xy in ends), f'flat edge @ {layer}: no contact near the far end {ends}')
    fine = {'tip_diameter': 0.4}
    for layer in (0.04, 0.2):
        for name, model, low, high in (('bridge 2 mm', bridge(2), 0, 0), ('bridge 4 mm', bridge(4), 2, 2),
                                       ('bridge 8 mm', bridge(8), 4, 4), ('wedge', wedge, 8, 12), ('rod', rod, 4, 6),
                                       ('thin edge', fin, 5, 5)):
            _, routes = plan(model, 5, layer, **fine)
            ends = [member.end for member in routes.members if member.contact]
            print(f'{name} @ {layer}: {len(ends)} contacts')
            check(low <= len(ends) <= high, f'{name} @ {layer}: expected {low} to {high} contacts, got {len(ends)}')
            if name.startswith('bridge'):  # under both edges, half a tip in
                check(all(abs(abs(xy[1]) - 0.55) < 0.02 for xy in ends), f'{name} @ {layer}: contacts off the edges {ends}')
            if name == 'thin edge':  # at each corner, and halfway along the far edge
                check(all(any(math.dist(xy, corner) < 0.05 for xy in ends) for corner in ((5.3, 1.8), (5.3, 0), (5.3, -1.8))),
                      f'thin edge @ {layer}: no contact at a corner {ends}')
                check(sum(xy[0] < 3.2 and abs(abs(xy[1]) - 1.8) < 0.05 for xy in ends) == 2,
                      f'thin edge @ {layer}: no contact where the edge leaves the column {ends}')
            if name == 'rod':
                check(all(abs(xy[1]) < 0.15 for xy in ends), f'rod @ {layer}: contacts not along the middle {ends}')
            if name == 'wedge':
                check(max((xy[0] for xy in ends), default=0) < 3.6, f'wedge @ {layer}: a contact at the far edge {ends}')
    routes = ran['spike', 0.04][1]
    check(any(member.contact and abs(member.top - 2.0) < 1e-6 and math.dist(member.end, (0, 0)) < 0.1
              for member in routes.members), 'spike: the tip of the spike got no contact')
    check(contacts_in(ran['arm over skirt', 0.04][1], 4.5, 99, -99, 99), 'arm over skirt: the arm got no contacts')
    routes = ran['tiny bumps', 0.04][1]
    check(routes.accepted + routes.rejected == 0, 'tiny bumps: bumps held by the column got contacts')
    routes = ran['crease', 0.04][1]
    check(routes.accepted + routes.rejected == 0, 'crease: a bump starting just off the wall was treated as an island')


def test_flat_bottoms():
    """A flat bottom in mid-air gets contacts around its edge, half a tip in; a wide one is reported."""
    for layer in (0.04, 0.2):
        for radius, low, high in ((0.75, 3, 3), (1.5, 5, 5), (5, 11, 12)):
            _, routes = plan(floating(disc(radius), 1), 4, layer, tip_diameter=0.4)
            edge = [m.end for m in routes.members if m.contact and abs(math.hypot(*m.end) - (radius - 0.2)) < 0.03]
            check(low <= len(edge) <= high,
                  f'floating disc r {radius} @ {layer}: expected {low} to {high} edge contacts, got {len(edge)}')
            check(len(routes.large) == (radius > 1.5), f'floating disc r {radius} @ {layer}: large flat areas {routes.large}')
    holds(ran['lifted hem', 0.04][1], 8, 0, 'lifted hem', rise=0.8 / 7.95)


def paper_edge(z):
    """A column, and a shelf in mid-air whose edge starts paper thin (0.04 mm) at Z 4 and is 2 mm wide from Z 4.12."""
    shapes = [disc(3)]
    if 4 <= z < 5:
        shapes.append(box(6, -1, 6.04 if z < 4.12 else 8, 1))
    if 5 <= z:
        shapes.append(box(0, -1, 8, 1))
    return shapely.union_all(shapes)


def test_thin_edges():
    """A tip under an edge too thin to print goes up to the first layer that prints, and is left alone otherwise."""
    for nozzle, top in ((0.2, 4.08), (0, 3.96)):  # one 0.04 mm gap layer below Z 4.12, or below the paper
        _, routes = plan(paper_edge, 6, 0.04, tip_diameter=0.4, vertical_contact_gap_layers=1,
                         nozzle_diameter=nozzle)
        tops = [m.top for m in contacts_in(routes, 3.5, 4.5, 5.9, 6.1)]
        check(tops and all(abs(found - top) < 1e-6 for found in tops) and not routes.rejected,
              f'paper edge, nozzle {nozzle}: expected tips up to Z {top}, got {tops}, {routes.rejected} dropped')
        plain = [contacts_in(plan(ledge, 6, 0.04, nozzle_diameter=n)[1], 0, 9, -9, 9) for n in (0, nozzle)]
        check([m.top for m in plain[0]] == [m.top for m in plain[1]], 'ledge: tips moved with nothing too thin')


def loose_piece(joins, size=0.2, grows=0.0, out=3.2):
    """A column, and a square loose piece at Z 4 that joins it at `joins` mm up, growing as it goes."""
    def model(z):
        shapes = [disc(3)]
        if 4 <= z < 4 + joins:
            half = size / 2 + grows * (z - 4)
            shapes.append(box(out, -half, out + size + grows * (z - 4), half))
        elif 4 + joins <= z < 7:
            shapes.append(box(0, -size / 2, out + size, size / 2))
        return shapely.union_all(shapes)
    return model


def test_specks():
    """A small piece that joins the model within half a tip of height is left out; a larger or longer one is an island."""
    for layer in (0.04, 0.08):
        for name, model, left_out, thin, contacts in (
                ('speck', loose_piece(layer), 0.2, 0, False),
                ('far speck', loose_piece(layer, out=5), 0.2, 0, True),
                ('small enough', loose_piece(layer, size=0.31), 0.31, 0, False),
                ('too large', loose_piece(layer, size=0.33), 0, 0, True),
                ('half a tip tall', loose_piece(0.16), 0.2, 0, False),
                ('too tall', loose_piece(0.32), 0, 1, True),
                ('sliver', loose_piece(0.16, size=0.3, grows=0.05), None, 0, False),
                ('tassel', loose_piece(2), 0, 1, True),
                ('growing island', loose_piece(1, grows=1), 0, 0, True)):
            layers, routes = plan(model, 8, layer, tip_diameter=0.4, nozzle_diameter=0.2)
            found = contacts_in(routes, 3.5, 4.5, 3, 9)
            left = 0 if left_out == 0 else round(0.16 / layer) if name in ('half a tip tall', 'sliver') else 1
            check(len(routes.specks) == left and len(routes.thin) == thin and bool(found) == contacts,
                  f'{name} @ {layer}: left out {sorted(routes.specks)}, thin {routes.thin}, {len(found)} contacts')
            removed = sum(a.solid.area - b.solid.area for a, b in zip(layers, routes.layers))
            check(left_out is None or abs(removed - left * left_out ** 2) < 1e-6,
                  f'{name} @ {layer}: took {removed:.4f} mm² out of the model')

    def beside_island(z):  # a speck that joins a floating block on the layer after it starts
        block = box(6, -2, 10, 2)
        return {True: shapely.union_all([disc(3), block]), False: disc(3)}[4 <= z < 8] if not 4.04 <= z < 4.12 else \
            shapely.union_all([disc(3), block, box(5.6, -0.1, 5.8 if z < 4.08 else 6, 0.1)])
    _, routes = plan(beside_island, 9, 0.04, tip_diameter=0.4, nozzle_diameter=0.2)
    check(len(routes.specks) == 1, f'speck beside an island: left out on {len(routes.specks)} layers, expected 1')

    def paper(z):  # too thin to print for three layers, then one that prints, then it joins
        return shapely.union_all([disc(3), box(3.2, -0.1, 3.24 if z < 4.12 else 3.4, 0.1)]) if 4 <= z < 4.16 else \
            shapely.union_all([disc(3), box(0, -0.1, 3.4, 0.1)]) if 4.16 <= z < 7 else disc(3)
    _, routes = plan(paper, 8, 0.04, tip_diameter=0.4, nozzle_diameter=0.2)
    check(len(routes.specks) == 4 and not contacts_in(routes, 3.5, 4.5, 3.1, 3.5),
          f'paper layers: left out on {len(routes.specks)} layers, expected 4 and no contact')
    for tip, dropped in ((0.8, True), (0.4, False)):  # the largest speck goes with the tip
        _, routes = plan(loose_piece(0.04, size=0.6), 8, 0.04, tip_diameter=tip, nozzle_diameter=0.2)
        check(bool(routes.specks) == dropped, f'a 0.6 mm square speck with a {tip} mm tip: left out {sorted(routes.specks)}')
    apart = lambda z: None if z < 2 else box(0, 0, 0.2, 0.2) if z < 2.04 else \
        shapely.union_all([box(0, 0, 0.2, 0.2), box(1, 0, 6, 5)]) if z < 2.08 else box(0, 0, 6, 5)
    _, routes = plan(apart, 4, 0.04, tip_diameter=0.4, nozzle_diameter=0.2)
    check(len(routes.specks) == 2 and routes.accepted, f'a speck alone on its layer: left out on {len(routes.specks)} layers')
    spike_up = lambda z: disc(3) if z < 4 else disc(0.1) if z < 4.04 else None
    check(not plan(spike_up, 6, 0.04, nozzle_diameter=0.2)[1].specks, 'the top of a spike was left out')


def test_leave_out():
    """Specks come out of Orca's own layer, and everything else on it stays."""
    class Surfaces:
        def __init__(self, shapes):
            self.set([types.SimpleNamespace(expolygon=types.SimpleNamespace(contour=types.SimpleNamespace(
                as_array=lambda shape=shape: np.asarray(shape.exterior.coords)[:-1] * 1000))) for shape in shapes])

        def set(self, surfaces):
            self.surfaces = surfaces
    model, speck, near = disc(3), box(3.2, -0.1, 3.4, 0.1), box(3.45, -0.1, 3.65, 0.1)
    region, other = (types.SimpleNamespace(slices=Surfaces(shapes)) for shapes in ([model, speck, near], [disc(1, 9)]))
    made = []
    layer = types.SimpleNamespace(regions=lambda: [region, other], make_slices=lambda: made.append(1))
    before = list(region.slices.surfaces)
    plugin._leave_out(layer, [speck], 0.001)
    check(region.slices.surfaces == [before[0], before[2]] and len(other.slices.surfaces) == 1 and made == [1],
          'leaving out a speck changed the wrong surfaces')


def test_build_plate_only():
    """With on build plate only, nothing stands on the model, where some supports would otherwise."""
    for name, model, height in (('tucked shelf', tucked_shelf, 6), ('tucked island', tucked_island, 8), ('canopy', canopy, 21)):
        on_model = {}
        for only in (False, True):
            _, routes = plan(model, height, 0.2, on_build_plate_only=only)
            on_model[only] = sum(not pillar.member.foot for pillar in routes.pillars)
        check(not on_model[True], f'{name}: {on_model[True]} supports on the model with on build plate only')
        if name == 'tucked shelf':
            check(on_model[False], f'{name}: expected supports on the model without on build plate only')


def test_orca():
    """Whole slices, from Orca's layers to the pins added to them, with a small stand-in for Orca's objects."""
    unit = 1e-6
    ring = lambda coords: types.SimpleNamespace(as_array=lambda: np.rint(np.asarray(coords)[:-1] / unit).astype(np.int64))
    result = lambda kind: lambda *text: types.SimpleNamespace(kind=kind, text=str(text[-1]) if text else '')
    shown = []
    orca.ExecutionResult = types.SimpleNamespace(**{kind: result(kind) for kind in ('success', 'skipped', 'failure')})
    orca.PluginResult = types.SimpleNamespace(FatalError='fatal')
    orca.LifecycleEvent = types.SimpleNamespace(SliceStarted='started', SlicingJobComplete='complete')
    orca.LifecycleEvtCode = types.SimpleNamespace(Ok='ok')
    orca.slicing.Step = types.SimpleNamespace(posSlice='slice')
    orca.slicing.unscale = lambda value: value * unit
    orca.host = types.SimpleNamespace(
        ExPolygon=lambda shell, holes: Polygon(shell * unit, [hole * unit for hole in holes]),
        SurfaceType=types.SimpleNamespace(stInternal='internal'),
        ui=types.SimpleNamespace(NotificationLevel=types.SimpleNamespace(WarningNotificationLevel='warning'),
                                 push_notification=lambda level, text: shown.append(text)))

    class Slices:
        def __init__(self, shapes):
            self.shapes, self.added = shapes, []

        def empty(self):
            return not self.shapes

        def append(self, islands, kind):
            self.added.extend(islands)

    class Layer:
        def __init__(self, z, height, shape):
            self.print_z, self.height, self.made = z + height, height, 0
            self.parts = list(plugin._parts(shape, 'Polygon'))
            self.region = types.SimpleNamespace(slices=Slices(self.parts))

        def lslices(self):
            return [types.SimpleNamespace(contour=ring(part.exterior.coords), holes=[ring(hole.coords) for hole in part.interiors])
                    for part in self.parts]

        def regions(self):
            return [self.region]

        def make_slices(self):
            self.made += 1

    def run(model, height, painted=False, modifier=False, native='0', raft=0.0, cancelled=False, **config):
        layers = [Layer(s.bottom + raft, s.top - s.bottom, s.solid) for s in layers_for(model, height, 0.2)]
        volume = types.SimpleNamespace(is_support_modifier=lambda: modifier)
        source = types.SimpleNamespace(is_fdm_support_painted=lambda: painted, volumes=lambda: [volume])
        obj = types.SimpleNamespace(config_value=lambda key: native, model_object=lambda: source, layers=lambda: layers)
        ctx = types.SimpleNamespace(step='slice', object=obj, cancelled=lambda: cancelled, config_value=lambda key: '0.4')
        capability = plugin.ResinPinSupports()
        capability.get_config = lambda: json.dumps(config)
        shown.clear()
        capability.on_lifecycle_event('started', None)
        outcome = capability.execute(ctx)
        capability.on_lifecycle_event('complete', types.SimpleNamespace(code='ok'))
        return outcome, layers, ' '.join(shown)

    # a floating frame: the hole has to come through, and the pins have to match the plan
    frame = lambda z: box(-6, -6, 6, 6).difference(box(-4, -4, 4, 4)) if z > 4 else None
    outcome, layers, warned = run(frame, 6)
    added = [shapely.union_all(layer.region.slices.added) for layer in layers]
    check(outcome.kind == 'success' and not warned, f'orca, frame: {outcome.kind}, {outcome.text}')
    check(all(shape.area > 0 and layer.made for shape, layer in zip(added[:19], layers)) and not any(s.area for s in added[19:]),
          'orca, frame: pins missing below it, or found inside it')
    planned = plugin._plan(layers_for(frame, 6, 0.2), dict(plugin._settings('{}'), nozzle_diameter=0.4), 30, False,
                           lambda: False).sections()
    check(all(added[i].symmetric_difference(shape).area < 0.01 for i, shape in planned.items()),
          "orca, frame: the pins added aren't the ones planned")

    block = lambda z: box(0, 0, 10, 10)
    outcome, layers, warned = run(block, 4)
    check(outcome.kind == 'success' and outcome.text == 'No pin supports required' and not warned
          and not any(layer.region.slices.added for layer in layers), f'orca, block on the bed: {outcome.text} {warned}')
    # walls all round leave no route to the bed for a shelf inside
    walled = lambda z: box(-9, -9, 9, 9).difference(box(-2, -2, 2, 2)) if 1 < z < 6 else box(-9, -9, 9, 9)
    outcome, layers, warned = run(walled, 8, on_build_plate_only=True)
    check(outcome.kind == 'success' and 'could not be routed' in warned and 'No pins were made' in warned,
          f'orca, no contact can be routed: {outcome.kind}, {outcome.text}')
    check(not any(layer.region.slices.added for layer in layers), 'orca, no contact can be routed: pins were added')
    # a stem too tall for its base, with nothing to support from below
    stem = lambda z: disc(6) if z < 2 else shapely.union_all([disc(1.5), disc(1, 4)]) if z < 30 else None
    for config, advice in (({'side_contacts': False}, 'Side contacts can hold them.'),
                           ({'tip_length': 0}, 'need a tip length above 0')):
        outcome, _, warned = run(stem, 30, **config)
        check(outcome.kind == 'success' and 'too tall' in warned and advice in warned, f'orca, tall stem, {config}: "{warned}"')
    for name, options, words in (('native support', {'native': '1'}, 'Enable support'), ('painted', {'painted': True}, 'painted'),
                                 ('modifier', {'modifier': True}, 'enforcer/blocker'), ('raft', {'raft': 1.0}, 'rafts')):
        outcome, layers, _ = run(frame, 6, **options)
        check(outcome.kind == 'failure' and words in outcome.text and not any(layer.region.slices.added for layer in layers),
              f'orca, {name}: expected the slice to stop, got {outcome.kind}, {outcome.text}')
    check(run(frame, 6, cancelled=True)[0].kind == 'skipped', 'orca: a cancelled slice was not skipped')


def test_steady():
    """Parts that get too tall for their holds get more: up to three on a cone, one at a time on a column or blade."""
    for layer, side in product((0.04, 0.2), (True, False)):
        layers, routes = plan(cone, 8, layer, tip_diameter=0.4, xy_distance=0.3, side_contacts=side)
        below = [m for m in routes.members if m.contact and m.top > 3.5]
        check(routes.sides == 3 and len(below) == 3 and all(m.slant for m in below) and not routes.steadied,
              f'cone @ {layer}: expected 3 angled contacts, got {routes.sides} and {routes.steadied} upright')
        check(all(1.1 < m.top - 3 < 1.3 + 2 * layer for m in below), f'cone @ {layer}: contacts not where it gets too tall')
        for m in below:  # a tip that runs along the surface fuses to it
            close = [i for i in routes.indices(m) if layers[i].solid.distance(Point(m.center(routes.zs[i]))) < 0.3]
            check(len(close) * layer <= 0.3 + layer, f'cone @ {layer}: a tip stays close to it for {len(close)} layers')
    for layer in (0.04, 0.2):
        for name, shape, height, first in (('column', disc(0.75), 15, 3.7), ('blade', box(-5, -0.6, 5, 0.6), 12, 3.6)):
            part = floating(shape, height)
            layers, routes = plan(part, height + 3, layer, tip_diameter=0.4, side_contacts=True)
            tops = [m.top - 3 for m in routes.members if m.slant]
            print(f'{name} @ {layer}: side contacts at {[round(top, 1) for top in tops]}')
            check(routes.sides == len(tops) == 3 and abs(tops[0] - first) < 2.1 * layer and not routes.too_tall,
                  f'{name} @ {layer}: expected 3 side contacts from {first} mm up, got {tops}')
            if name == 'blade':
                walls = [m.end[1] > 0 for m in routes.members if m.slant]
                check(walls[0] != walls[1] != walls[2], f'blade @ {layer}: side contacts do not alternate sides')
            _, routes = plan(part, height + 3, layer, tip_diameter=0.4)
            check(not routes.sides and len(routes.too_tall) == 1,
                  f'{name} @ {layer}: with side contacts off, expected it reported once, got {routes.too_tall}')
    boot = contacts_in(ran['lifted boot', 0.04][1], 1.9, 5.1, 5, 11)
    check(len(boot) >= 3, f'lifted boot: expected the boot spread over 3+ contacts, got {len(boot)}')


def test_no_late_modules():
    """Planning loads no numpy or shapely modules of its own: Orca asks for permission when that happens mid-slice."""
    late = sorted(name for name in set(sys.modules) - LOADED if name.startswith(('numpy', 'shapely')))
    check(not late, f'modules loaded while planning: {late}')


def test_tip_shape():
    """The top layer of a tip is the tip diameter, and the vertical gap is that many whole layers."""
    layers, routes, sections = ran['flared', 0.04]
    tip = BASELINE['tip_diameter']
    member = next((m for m in routes.members if m.contact and m.neck and not m.thin), None)
    if member is not None and sections.get(routes.indices(member)[-1]) is not None:
        width = top_width(routes, sections, member)
        check(width <= tip + 0.02, f'flared: top layer of a tip is {width:.2f} mm wide, expected {tip}')

    for layer in (0.04, 0.2):
        for gap_layers in (0, 1, 2):
            layers, routes = plan(flared, 8, layer, vertical_contact_gap_layers=gap_layers)
            bottoms = [item.bottom for item in layers]
            member = next(m for m in routes.members if m.contact)
            index = min(range(len(bottoms)), key=lambda i: abs(bottoms[i] - member.top))
            contact = index + gap_layers
            check(abs(bottoms[index] - member.top) < 1e-6 and contact < len(layers)
                  and not layers[contact].solid.is_empty,
                  f'flared @ {layer}, gap {gap_layers}: tip top at Z {member.top:.3f} is not {gap_layers} '
                  f'whole layers below a contact')


def test_settings():
    for raw, message in (('{"vertical_contact_gap_layers": 0.5}', 'a fractional gap'),
                         ('{"vertical_contact_gap_layers": 11}', 'a gap over the limit')):
        try:
            plugin._settings(raw)
            check(False, f'settings accepted {message}')
        except ValueError:
            pass
    defaults = plugin._settings('{}')
    check(defaults['vertical_contact_gap_layers'] == 1 and defaults['xy_distance'] == 0.3
          and defaults['threshold_angle'] == 30 and defaults['on_build_plate_only'] is False,
          'defaults: expected gap 1 layer, xy 0.3, threshold 30, on build plate only off')
    check(defaults['foot_brim_width'] == 3.0, 'defaults: expected a 3 mm foot brim')
    check(defaults['side_contacts'] is True, 'defaults: expected side contacts on')
    check((defaults['max_overhang_distance'], defaults['max_bridge_distance'], defaults['max_tips_per_pillar'],
           defaults['height_to_base_ratio'], defaults['max_brace_length']) == (1.5, 3.0, 12, 2.0, 15.0),
          'defaults: expected overhang 1.5, bridge 3, 12 tips per pillar, ratio 2, brace length 15')
    removed = {'pillar_bracing': 'none', 'max_speck_size': 0, 'mini_pillar_diameter': 2, 'foot_height': 5, 'foot_brim': False,
               'export_separate_parts': True, 'separate_part_3mf_path': ''}
    check(plugin._settings(json.dumps(removed)) == defaults, 'settings: saved values of removed settings still matter')
    for name, (model, height) in MODELS.items():  # the defaults as they are, without the baseline
        routes = plugin._plan(layers_for(model, height, 0.08), dict(defaults), 30, False, lambda: False)
        check(all(routes.clear(m) for m in routes.members), f'{name}, default settings: a support runs into the model')
        check(routes.accepted or not ran[name, 0.08][1].accepted, f'{name}, default settings: no contacts')
        check(routes.rejected <= routes.accepted, f'{name}, default settings: {routes.rejected} contacts dropped')
    html = plugin._config_html()
    check(all(f'name="{key}"' in html for key in plugin._DEFAULTS), 'config dialog: a setting has no field')


def test_feet():
    """Feet aren't cut off by the bounding box: each foot's first layer is whole, apart from the gap to the model."""
    for name in ('lifted hem', 'flared'):
        layers, routes, sections = ran[name, 0.04]
        cfg = routes.settings
        first = sections.get(0)
        feet = [m for m in routes.members if m.foot and m.bottom <= routes.ground + 1e-9]
        shaft, base = cfg['pillar_diameter'] / 2, max(cfg['pillar_diameter'], cfg['foot_diameter']) / 2
        radius = shaft + (base - shaft) * (1 - (routes.zs[0] - routes.ground) / plugin._FOOT_MM)
        outside = 0
        for m in feet:
            foot = Point(m.center(routes.zs[0])).buffer(radius * 0.98, quad_segs=16).difference(routes.keepout(0))
            missing = foot.difference(first).area if first is not None else foot.area
            check(missing < 0.01, f'{name}: a foot is missing {missing:.2f} mm² on the first layer')
            outside += not routes.envelope.contains(foot)
        if name == 'lifted hem':
            check(outside > 0, 'lifted hem: expected some feet to reach past the bounding box')
        print(f'{name}: {outside} of {len(feet)} feet reach past the bounding box')


def test_foot_brim():
    """First layer only, wider than the feet, clear of the model."""
    for name in ('lifted hem', 'flared'):
        model, height = MODELS[name]
        layers, plain = plan(model, height, 0.04)
        _, brimmed = plan(model, height, 0.04, foot_brim_width=3)
        before, after = plain.sections(), brimmed.sections()
        check(set(before) == set(after) and all(before[i].equals(after[i]) for i in before if i != 0),
              f'{name}: foot brim changed layers above the first')
        feet = [m for m in brimmed.members if m.foot and m.bottom <= brimmed.ground + 1e-9]
        first = after.get(0)
        check(feet and first is not None and first.area > before[0].area + 1,
              f'{name}: foot brim added nothing to the first layer')
        if first is not None:
            check(all(first.contains(Point(m.center(brimmed.zs[0]))) for m in feet),
                  f'{name}: a foot is not inside the brim')
            model_first = layers[0].solid
            if not model_first.is_empty:
                gap = first.difference(before[0]).distance(model_first)
                check(gap >= plugin._settings('{}')['xy_distance'] - 0.01,
                      f'{name}: foot brim comes {gap:.2f} mm from the model')
            print(f'{name}: first layer {before[0].area:.1f} mm² without brim, {first.area:.1f} mm² with')


def test_angled_tips():
    """A contact with no room straight below leans instead of being dropped."""
    for layer in (0.04, 0.2):
        layers, routes = plan(tucked_island, 6, layer)
        sections = keep('tucked island', layer, layers, routes)
        leaned = [m for m in routes.members if m.slant]
        island = [m for m in leaned if math.dist(m.end, (0, 0)) < 0.1 and abs(m.top - 5) < 1e-6]
        print(f'tucked island @ {layer}: {routes.accepted} routed, {routes.rejected} dropped, {len(leaned)} leaned tips')
        check(island, f'tucked island @ {layer}: the island contact did not get a leaned tip')
        for m in leaned:
            lean = math.degrees(math.atan2(math.dist(m.start, m.end), m.top - m.bottom))
            length = math.hypot(math.dist(m.start, m.end), m.top - m.bottom)
            check(lean <= 45 + 1e-6, f'tucked island @ {layer}: a tip leans {lean:.1f}°, more than 45°')
            check(abs(length - routes.settings['tip_length']) < 1e-6,
                  f'tucked island @ {layer}: a leaned tip is {length:.2f} mm long, not the tip length')
        _, upright = plan(tucked_island, 6, layer, tip_length=0)
        check(not any(m.slant for m in upright.members), f'tucked island @ {layer}: tip length 0 still leaned')
        if island:
            width = top_width(routes, sections, island[0])
            check(width <= routes.settings['tip_diameter'] + 0.02,
                  f'tucked island @ {layer}: top layer of the leaned tip is {width:.2f} mm wide')
    for name in MODELS:
        leaned = sum(m.slant for m in ran[name, 0.04][1].members)
        if leaned:
            print(f'{name}: {leaned} leaned tips at 0.04')

    # a leaned tip on a pillar too short for its landing taper only widens as far as the pillar got
    for layer in (0.04, 0.2):
        layers, routes = plan(tucked_shelf, 6, layer, on_build_plate_only=False)
        sections = keep('tucked shelf', layer, layers, routes)
        tips = [m for m in routes.members if m.slant and math.dist(m.end, (0, 0)) < 0.1]
        check(tips, f'tucked shelf @ {layer}: the island contact did not get a leaned tip')
        if not tips:
            continue
        tip = tips[0]
        stubs = [m for m in routes.members if m.land and not m.thin and math.dist(m.start, tip.start) < 1e-6]
        check(stubs and stubs[0].top - stubs[0].bottom < stubs[0].land,
              f'tucked shelf @ {layer}: expected a pillar shorter than its landing taper under the tip')
        if not stubs:
            continue

        def width(index, member):
            point = Point(member.center(routes.zs[index]))
            piece = [part for part in plugin._parts(sections.get(index), 'Polygon') if part.distance(point) < 1e-6]
            return max((part.bounds[2] - part.bounds[0] for part in piece), default=0)
        joint = width(routes.indices(stubs[0])[-1], stubs[0])
        widest = max(width(index, tip) for index in routes.indices(tip))
        print(f'tucked shelf @ {layer}: pillar {stubs[0].top - stubs[0].bottom:.2f} mm tall, '
              f'{joint:.2f} mm wide at the joint, tip at most {widest:.2f} mm wide')
        check(widest <= joint + 0.02, f'tucked shelf @ {layer}: tip {widest:.2f} mm wide on a {joint:.2f} mm pillar')


def test_outline_box():
    """A new bed pillar goes inside the model's outline box if it can, and beside the model if it can't."""
    post = lambda z: box(-6, -6, 6, 6) if z < 2 else disc(1)
    for layer in (0.04, 0.2):
        layers, routes = plan(post, 45, layer, tip_diameter=0.4, side_contacts=True, on_build_plate_only=True)
        beside = [p.member.start for p in routes.pillars if max(map(abs, p.member.start)) > 6]
        check(routes.accepted and not routes.rejected and len(beside) == len(routes.pillars),
              f'post on a slab @ {layer}: {routes.accepted} routed, {routes.rejected} dropped, pillars beside it: {beside}')
        check(all(routes.clear(m) for m in routes.members), f'post on a slab @ {layer}: a support runs into the model')
        # a shelf over a block: as much room on both sides, but only one side is inside the box
        shelf = lambda z: shapely.union_all([box(-1, -1, 1, 1) if z > 14 else box(-2, -2, 2, 2) if z < 4 else shapely.Polygon(),
                                             box(9, -1, 11, 1)])
        _, routes = plan(shelf, 16, layer, tip_diameter=0.4, on_build_plate_only=True)
        near = [p.member.start for p in routes.pillars if p.member.start[0] < 8]
        check(near and all(-2 <= x and abs(y) <= 2 for x, y in near), f'shelf over a block @ {layer}: pillars at {near}')


def test_crowding():
    """Measured between contacts, and islands are exempt."""
    for layer in (0.04, 0.2):
        layers, routes = plan(crowded_pair(True), 6, layer, on_build_plate_only=False)
        keep('crowded islands', layer, layers, routes)
        near = [m for m in routes.members if m.contact and math.dist(m.end, (2, 0)) < 0.1 and abs(m.top - 3) < 0.25]
        print(f'crowded islands @ {layer}: {routes.accepted} routed, {routes.rejected} dropped')
        check(near and near[0].thin and not near[0].slant,
              f'crowded islands @ {layer}: the island 2 mm from another support did not get a straight mini pillar')
        layers, routes = plan(crowded_pair(False), 6, layer, on_build_plate_only=False)
        keep('crowded ledge', layer, layers, routes)
        ledge = [m for m in routes.members if m.contact and abs(m.top - 3) < 0.25 and math.dist(m.end, (0, 0)) < 3]
        print(f'crowded ledge @ {layer}: {routes.accepted} routed, {routes.rejected} dropped')
        check(routes.rejected and not ledge,
              f'crowded ledge @ {layer}: an overhang contact within the bridge distance of another support was routed')
        check(not any(m.slant for m in routes.members), f'crowded ledge @ {layer}: a crowded contact leaned around the rule')


def test_side_contacts():
    """Tall, thin parts not held in both directions get a tip against their wall."""
    def side_tips(model, height, layer, **overrides):
        layers, routes = plan(model, height, layer, **overrides)
        _, plain = plan(model, height, layer, **{**overrides, 'side_contacts': False})
        before = {(m.start, m.end, m.top) for m in plain.members if m.slant}
        tips = [m for m in routes.members if m.slant and (m.start, m.end, m.top) not in before]
        return layers, routes, plain, tips

    for name, model, height, wanted in (('split post', split_post, 12, lambda m: m.end[0] > 2),
                                        ('hanging post', hanging_post, 11, lambda m: m.end[0] > -1),
                                        ('split rejoin', split_rejoin, 12, lambda m: m.end[0] > 1 and m.top < 9)):
        for layer in (0.04, 0.2):
            layers, routes, plain, tips = side_tips(model, height, layer, side_contacts=True)
            keep(name, layer, layers, routes)
            heights = ', '.join(f'{m.top:.1f}' for m in tips)
            print(f'{name} @ {layer}: {routes.sides} side contacts at Z {heights or "-"}, {routes.rejected} dropped')
            check(tips and routes.sides == len(tips), f'{name} @ {layer}: expected side contacts, got {len(tips)}')
            check(all(wanted(m) for m in tips), f'{name} @ {layer}: a side contact is on the wrong part ({heights})')
            for m in tips:
                lean = math.degrees(math.atan2(math.dist(m.start, m.end), m.top - m.bottom))
                check(abs(lean - 45) < 1e-6, f'{name} @ {layer}: a side contact leans {lean:.1f}°, not 45°')
                solid = layers[routes.indices(m)[-1]].solid
                check(not solid.contains(Point(m.end)), f'{name} @ {layer}: a side contact ends inside the model')
                tip_disc = Point(m.end).buffer(routes.settings['tip_diameter'] / 2)
                overlap = tip_disc.intersection(solid).area / tip_disc.area
                check(0.3 < overlap < 0.6, f'{name} @ {layer}: a side contact overlaps the wall by {overlap:.0%} of its top')
            check(plain.sides == 0 and not any(m.slant for m in plain.members),
                  f'{name} @ {layer}: side contacts off still added some')
    _, _, _, tips = side_tips(split_post, 12, 0.04, side_contacts=True, height_to_base_ratio=20)
    check(not tips, 'split post: a high ratio still added side contacts')
    _, _, _, tips = side_tips(split_post, 12, 0.04, side_contacts=True, tip_length=0)
    check(not tips, 'split post: tip length 0 still added side contacts')


def test_own_part():
    """A support that steadies a part never stands on it above its last hold: that moves along with the part."""
    def model(z):
        if z < 2:
            return box(-10, -10, 10, 10)  # as wide as the model, so no pillar can reach the bed
        if z < 5:
            return None
        # held under the flange, so all of its top is above the last hold; narrows in steps, so it stays one part
        return disc(next((r for top, r in ((5.2, 3), (5.4, 2.2), (5.6, 1.6), (5.8, 1.2), (6, 0.9)) if z < top), 0.7))
    for layer in (0.04, 0.2):
        layers, routes = plan(model, 16, layer, on_build_plate_only=False, height_to_base_ratio=1, side_contacts=True)
        _, plain = plan(model, 16, layer, on_build_plate_only=False, height_to_base_ratio=20, side_contacts=True)
        keep('flanged post', layer, layers, routes)
        bottoms = sorted({round(pillar.member.bottom, 1) for pillar in routes.pillars})
        print(f'flanged post @ {layer}: {routes.accepted} routed, {routes.rejected} dropped, pillars from Z {bottoms}')
        check(bottoms == [2], f'flanged post @ {layer}: a support stands on the part it steadies')
        check(routes.rejected > plain.rejected, f'flanged post @ {layer}: no contact on the post was dropped')


def test_new_parts():
    """A piece under half the size of what's below it is steadied as a new part, however many there are."""
    def tops(shapes, layer, base=box(-7, -3, 7, 3)):
        model = lambda z: base if z < 2 else shapely.union_all(shapes)
        _, routes = plan(model, 14, layer, tip_diameter=0.4, side_contacts=True, height_to_base_ratio=2)
        check(all(routes.clear(m) for m in routes.members), f'posts @ {layer}: a support runs into the model')
        return [sorted(round(m.top, 1) for m in routes.members if m.slant and shape.distance(Point(m.end)) < 0.3)
                for shape in shapes]
    for layer in (0.04, 0.2):
        for name, radii in (('a lone post', (0.5,)), ('equal posts', (0.5, 0.5)), ('nearly equal posts', (0.5, 0.49)),
                            ('three posts', (0.5, 0.5, 0.5))):
            found = tops([disc(r, x) for r, x in zip(radii, (-4, 4, 0))], layer)
            check(all(len(heights) >= 4 and abs(heights[0] - 4) < 0.3 for heights in found),
                  f'{name} @ {layer}: expected every post held from Z 4 up, got contacts at {found}')
        kept = tops([box(-5, -3, 5, 3)], layer)[0]  # over half the slab, so not a new part: 6 mm wide, held from the bed
        check(len(kept) == 1 and abs(kept[0] - 12) < 0.3, f'a step in a slab @ {layer}: contacts at {kept}, expected Z 12')


def test_unheld_piece():
    """A tiny piece with no contact that joins a part doesn't restart the height the part is measured from."""
    for layer in (0.04, 0.2):
        def model(z, sliver=True):
            joins = 5 + layer  # the sliver starts in mid-air at Z 5, and the column widens to take it in one layer later
            if sliver and 5 <= z < joins:
                return shapely.union_all([floating(disc(0.75), 15)(z), disc(0.08, 0.86)])
            return shapely.union_all([floating(disc(0.75), 15)(z) or shapely.Polygon(), disc(0.12, 0.8) if joins <= z < joins + layer else shapely.Polygon()])
        found = []
        for shape in (model, lambda z: model(z, sliver=False)):
            layers, routes = plan(shape, 18, layer, tip_diameter=0.4, side_contacts=True)
            found.append([round(m.top, 2) for m in routes.members if m.slant])
            pieces = max(len(list(plugin._parts(one.solid, 'Polygon'))) for one in layers if 4.9 < one.middle < 5.3)
            check(pieces == (2 if len(found) == 1 else 1), f'unheld piece @ {layer}: the model has {pieces} pieces at Z 5')
        print(f'unheld piece @ {layer}: side contacts at {found[0]}, without it {found[1]}')
        check(found[0] and found[0] == found[1],
              f'unheld piece @ {layer}: it moved the side contacts from {found[1]} to {found[0]}')


def test_contact_on_model_edge():
    """A contact exactly on the model's edge has no gap to bridge there, and doesn't crash."""
    underside = plugin._Underside.__new__(plugin._Underside)
    underside.model, underside.span = shapely.union_all([box(-3, -1, -1, 1), box(1, -1, 3, 1)]), 3
    underside.under = box(-3, -1, 3, 1)
    check(not underside.crosses_gap((-1.0, 0.0), (-1.0, 0.0)), 'contact on the model edge: counted as a bridge')
    check(underside.crosses_gap((0.0, 0.0), (-1.0, 0.0)), 'contact between two posts: not counted as a bridge')


def test_short_pillars():
    """Mini pillars and other short pillars on the model carry no branches. Checks every plan the other tests ran."""
    short = 0
    for (name, layer), (_, routes, _) in ran.items():
        for pillar in routes.pillars:
            m = pillar.member
            if not m.land or m.top - m.bottom > routes.settings['max_mini_pillar_length'] + 1e-9:
                continue
            short += 1
            others = [b for b in routes.members if not b.slant and b.start == m.start and b.end != m.end
                      and b.end not in {p.member.start for p in routes.pillars}]  # those are braces
            check(pillar.tips == 1 and not others, f'{name} @ {layer}: a {m.top - m.bottom:.1f} mm pillar on the model '
                                                   f'at Z {m.bottom:.1f} carries a branch')
    print(f'short pillars: {short} on the model')
    check(short, 'short pillars: no plan had one')


def test_merging():
    """Bed pillars merge when others can hold their contacts for less support, within the same limits as routing."""
    def merged(wall=None, side=None, **overrides):
        """Two pillars 3 mm apart, each under its own contact: 20 mm up at x 0 and 12 mm up at x 3.

        With 8 mm branches the short pillar can't reach the tall one's contact, so only the short one can go.
        """
        layers = [plugin._Slice(i * 0.2, (i + 1) * 0.2, wall or shapely.Polygon()) for i in range(125)]
        settings = plugin._settings(json.dumps({'max_branch_length': 8, **overrides}))
        routes = plugin._Routes(layers, dict(settings, overhang_tangent=math.tan(math.radians(31))), lambda: False)
        routes.add_pillar(plugin._Member((0.0, 0.0), (0.0, 0.0), 0.0, 20.0, 1.0, foot=True))
        if side:  # a tip leaning away from the first pillar, that could also lean toward it
            tips = tuple(plugin._Member((x, 0.0), (3.0, 0.0), 11.3, 12.0, 0.7, slant=True) for x in side)
            routes.add_pillar(plugin._Member(tips[0].start, tips[0].start, 0.0, 11.3, contact=False, foot=True, tip=tips[0]))
            tips[0].turns = tips
            routes.members.append(tips[0])
        else:
            routes.add_pillar(plugin._Member((3.0, 0.0), (3.0, 0.0), 0.0, 12.0, 1.0, foot=True))
        before = spots(routes)
        plugin._merge(routes)
        check(spots(routes) == before, f'merging {overrides}: the contacts changed')
        return routes

    def spots(routes):
        return sorted((m.end, m.top) for m in routes.members if m.contact)

    routes = merged()
    check([(p.member.start, p.tips) for p in routes.pillars] == [((0.0, 0.0), 2)], 'merging: two close pillars stayed apart')
    check(len(routes.members) == 2, 'merging: a removed pillar left something behind')
    check(len(merged(max_tips_per_pillar=1).pillars) == 2, 'merging: more contacts on a pillar than allowed')
    check(len(merged(max_branch_length=4).pillars) == 2, 'merging: a branch is longer than allowed')
    check(len(merged(max_branch_length=0).pillars) == 2, 'merging: pillars merged with branches off')
    check(len(merged(wall=box(1.2, -20, 1.8, 20)).pillars) == 2, 'merging: a branch goes through a wall')
    turned = merged(side=(3.7, 2.3))
    check(len(turned.pillars) == 1 and any(m.slant and m.start == (2.3, 0.0) for m in turned.members),
          "merging: a side contact didn't turn to face its new pillar")

    # every plan the other tests ran
    fewer = 0
    for (name, layer), (layers, routes, _) in ran.items():
        cfg = routes.settings
        for pillar in routes.pillars:
            check(pillar.tips <= cfg['max_tips_per_pillar'], f'{name} @ {layer}: too many contacts on a pillar')
            check(pillar.tips == len(pillar.branches) + bool(pillar.member.contact or pillar.member.tip),
                  f'{name} @ {layer}: a pillar lost count of its contacts')
            for branch in pillar.branches:
                length = math.dist((*branch.start, branch.bottom), (*branch.end, branch.top - branch.neck))
                check(length <= cfg['max_branch_length'] + 1e-6, f'{name} @ {layer}: a {length:.1f} mm branch')
                check(any(m is branch for m in routes.members), f'{name} @ {layer}: a branch is missing')
        check(all(routes.clear(m) for m in routes.members), f'{name} @ {layer}: a support runs into the model')
        bed = sum(p.member.foot for p in routes.pillars)
        tips = sum(p.tips for p in routes.pillars)
        check(tips == routes.accepted == len(spots(routes)), f'{name} @ {layer}: {routes.accepted} contacts routed, {tips} held')
        fewer += bed < routes.unmerged
    print(f'merging: fewer bed pillars in {fewer} of {len(ran)} plans')
    check(fewer, 'merging: no plan had pillars to merge')


def test_bracing():
    """Pillars on the model are braced, every pillar on the canopy finds a clear neighbour, mini pillars never."""
    for layer in (0.08, 0.2):
        layers, routes = plan(canopy, 21, layer, on_build_plate_only=False)
        keep('canopy', layer, layers, routes)
        landed = [p.member for p in routes.pillars if p.member.land and not p.member.thin]
        found = braces(routes)
        print(f'canopy @ {layer}: {routes.accepted} routed, {routes.rejected} dropped, '
              f'{len(landed)} pillars on the model, {len(found)} braces')
        check(routes.accepted and not any(p.member.foot for p in routes.pillars),
              f'canopy @ {layer}: expected every pillar to stand on the model')
        bare = [m for m in landed if not any(m.start in (b.start, b.end) for b in found)]
        check(not bare, f'canopy @ {layer}: {len(bare)} of {len(landed)} pillars on the model got no brace')
        lowest = min((m.bottom for m in found), default=99)
        check(lowest >= 2 + plugin._LANDING_MM - 1e-6,
              f'canopy @ {layer}: a brace starts at Z {lowest:.2f}, below the top of the landing')
        thin = {p.member.start for p in routes.pillars if p.member.thin}
        check(not any(m.start in thin or m.end in thin for m in found), f'canopy @ {layer}: a mini pillar was braced')
        _, plain = plan(canopy, 21, layer, on_build_plate_only=False, max_brace_length=0)
        check(not braces(plain), f'canopy @ {layer}: maximum brace length 0 still added braces')
    for name, (model, height) in MODELS.items():
        _, loose = plan(model, height, 0.04, on_build_plate_only=False)
        landed = {p.member.start for p in loose.pillars if p.member.land and not p.member.thin}
        on_model = [m for m in braces(loose) if m.start in landed or m.end in landed]
        if on_model:
            print(f'{name} (plate only off): {len(on_model)} braces on pillars on the model')


def test_brace_length():
    """Pillars are braced up to the maximum brace length apart, whatever the branch length."""
    layers = [plugin._Slice(i * 0.2, (i + 1) * 0.2, shapely.Polygon()) for i in range(125)]
    for apart, brace, branch, expected in ((12, 15, 10, True), (12, 15, 0, True), (12, 10, 10, False),
                                           (12, 10, 20, False), (12, 12, 10, True), (5, 0, 10, False)):
        settings = plugin._settings(json.dumps({'max_brace_length': brace, 'max_branch_length': branch}))
        routes = plugin._Routes(layers, settings, lambda: False)
        for x in (0.0, float(apart)):
            routes.add_pillar(plugin._Member((x, 0.0), (x, 0.0), 0.0, 25.0, foot=True))
        routes.brace()
        check(bool(braces(routes)) == expected, f'pillars {apart} mm apart, brace length {brace}, branch length '
                                                f'{branch}: {len(braces(routes))} braces')


def test_brace_need():
    """Braces go only where a stretch of pillar is bare for more than half the brace length, to the best neighbour."""
    def brace(*pillars, wall=None, brace_length=15):
        """Braces between pillars given as (x, top), as (x, height) at the lower and upper end."""
        layers = [plugin._Slice(i * 0.2, (i + 1) * 0.2, wall or shapely.Polygon()) for i in range(200)]
        settings = plugin._settings(json.dumps({'max_brace_length': brace_length}))
        routes = plugin._Routes(layers, settings, lambda: False)
        for x, top in pillars:
            routes.add_pillar(plugin._Member((float(x), 0.0), (float(x), 0.0), 0.0, float(top), foot=True))
        routes.brace()
        found = [((m.start[0], m.bottom), (m.end[0], m.top)) for m in braces(routes)]
        tops = dict(pillars)
        for ends in found:
            check(all(1 - 1e-6 <= z <= tops[x] - 1 + 1e-6 for x, z in ends), f'brace need {pillars}: {ends} misses a pillar')
        check(len(set(found)) == len(found), f'brace need {pillars}: the same brace twice')
        return found

    def bare(found, x, top):
        """Longest bare stretch of the pillar at x."""
        points = [1, *sorted(z for ends in found for at, z in ends if at == x), top]
        return max(b - a for a, b in zip(points, points[1:]))

    check(not brace((0, 8.4), (4, 8.4)), 'brace need: short pillars were braced')
    check(brace((0, 9), (4, 9)), 'brace need: a pillar just past the limit got no brace')
    check(len(brace((0, 16), (4, 11))) == 1, 'brace need: more than one brace where one is enough')
    check(bare(brace((0, 25), (4, 25)), 0, 25) <= 7.5 + 1e-6, 'brace need: a tall pillar has a long bare stretch')
    found = brace((0, 20), (4, 10))
    check(max(z for ends in found for x, z in ends if x == 0) > 10, 'brace need: no brace rises past the short pillar')
    found = brace((0, 20), (4, 4), (-9, 20))
    check(found and not any(x == 4 for ends in found for x, _ in ends), 'brace need: a stub was used before a tall neighbour')
    check(brace((0, 20), (4, 4)), 'brace need: a stub was not used when it was the only neighbour')
    found = brace((0, 30), (4, 10), (-9, 22))
    check({x for ends in found for x, _ in ends} == {0, 4, -9}, 'brace need: stopped at the nearest neighbour')
    found = brace((0, 20), (4, 20), (-6, 20), wall=box(1.5, -9, 2.5, 9))
    check(found and all(4 not in (a[0], b[0]) for a, b in found), 'brace need: a brace goes through a wall')


def test_brace_crossing():
    """Pillars more than half the brace length apart get crosses, closer ones single diagonals."""
    layers = [plugin._Slice(i * 0.2, (i + 1) * 0.2, shapely.Polygon()) for i in range(125)]
    for apart, brace, crossed in ((3, 15, False), (7.5, 15, False), (7.6, 15, True), (12, 15, True), (7.6, 20, False)):
        routes = plugin._Routes(layers, plugin._settings(json.dumps({'max_brace_length': brace})), lambda: False)
        for x in (0.0, float(apart)):
            routes.add_pillar(plugin._Member((x, 0.0), (x, 0.0), 0.0, 25.0, foot=True))
        routes.brace()
        found = {(m.start, m.end, m.bottom) for m in braces(routes)}
        pairs = sum((end, start, bottom) in found for start, end, bottom in found)
        check(found and (pairs == len(found)) == crossed,
              f'pillars {apart} mm apart, brace length {brace}: {pairs} of {len(found)} diagonals are crossed')


def test_half_crosses():
    """Where a whole cross doesn't fit, the lower half of the opposite brace goes in, up to the long one."""
    def brace(tops, apart=12.0, wall=None):
        layers = [plugin._Slice(i * 0.2, (i + 1) * 0.2, wall(i * 0.2) if wall else shapely.Polygon()) for i in range(200)]
        settings = plugin._settings('{}')
        routes = plugin._Routes(layers, settings, lambda: False)
        for x, top in zip((0.0, apart), tops):
            routes.add_pillar(plugin._Member((x, 0.0), (x, 0.0), 0.0, float(top), foot=True))
        routes.brace()
        whole = braces(routes)
        halves = [m for m in routes.members if not m.contact and m.start != m.end and m not in whole]
        check(all(routes.clear(m) for m in whole + halves), f'half crosses {tops}: a brace runs into the model')
        for m in halves:  # each meets a whole brace coming the other way, at the same height, and stops there
            met = [w for w in whole if w.end == m.start and abs(w.bottom - m.bottom) < 1e-6]
            middle = m.bottom + apart / 2
            check(len(met) == 1 and math.dist(met[0].center(middle), m.center(middle)) < 1e-6
                  and abs(m.top - middle) < 1e-6,
                  f'half crosses {tops}: a half brace does not meet the long one')
        return whole, halves

    whole, halves = brace((30, 11))
    check(whole and len(halves) == len(whole), f'half crosses, short pillar: {len(halves)} halves for {len(whole)} long braces')
    whole, halves = brace((30, 30))
    check(whole and not halves, f'half crosses, tall pillars: expected whole crosses, got {len(halves)} halves')
    # the first long brace has no whole opposite, but a later one crosses it: no half needed there
    whole, halves = brace((32, 20.5), apart=10.0)
    crossed = [w for w in whole if any(o.start == w.end and abs(o.bottom - w.bottom) < 5 for o in whole)]
    check(crossed and all(all(m.start != w.end or abs(m.bottom - w.bottom) > 1e-6 for m in halves) for w in crossed),
          'half crosses: a half brace beside a whole one that already crosses the long brace')
    whole, halves = brace((30, 11), apart=7)
    check(whole and not halves, f'half crosses, close pillars: expected single braces, got {len(halves)} halves')
    # a block beside the short pillar, from above the crossing up: only the upper half of the opposite brace is in the way
    whole, halves = brace((14, 30), wall=lambda z: box(1.5, -1, 2.5, 1) if 8 < z < 14 else shapely.Polygon())
    check(whole and halves, 'half crosses, upper half blocked: no half brace')
    # a block just above the foot of the tall pillar, where the opposite brace starts out
    whole, halves = brace((30, 11), wall=lambda z: box(1.5, -1, 2.5, 1) if z < 5 else shapely.Polygon())
    check(whole and not any(m.bottom < 3 for m in halves), 'half crosses, lower half blocked: a half brace got in')


def test_xy_distance():
    """No pin comes within the xy distance of the model, except at the top of a contact or where it lands."""
    gap = BASELINE['xy_distance']
    settings = {**plugin._settings('{}'), **BASELINE}

    def contact_height(member):
        if member.touch >= 0:  # island and side contacts: their own height
            return member.touch
        radius = member.thin or settings['tip_diameter'] / 2
        return radius * math.tan(math.radians(31))
    for (name, layer), (layers, routes, sections) in ran.items():
        for index, shape in sections.items():
            solid = layers[index].solid
            if solid.is_empty:
                continue
            close = shape.intersection(solid.buffer(gap - 0.02))
            if close.area < 1e-4:
                continue
            allowed = [Point(member.center(routes.zs[index])).buffer(settings['pillar_diameter'])
                       for member in routes.members if index in routes.indices(member)
                       and ((member.contact and routes.tops[index] > member.top - contact_height(member) - 1e-9)
                            or (member.land and routes.zs[index] < member.bottom + member.land))]
            stray = close.difference(shapely.union_all(allowed)) if allowed else close
            check(stray.area < 1e-3, f'{name} @ {layer}: pins within the xy distance of the model at Z '
                                     f'{layers[index].bottom:.2f} away from any contact ({stray.area:.4f} mm²)')


def main():
    for test in (test_models, test_sampling, test_flat_bottoms, test_thin_edges, test_specks, test_leave_out, test_orca,
                 test_build_plate_only,
                 test_steady, test_tip_shape, test_settings, test_feet, test_foot_brim, test_angled_tips,
                 test_outline_box, test_crowding, test_side_contacts, test_own_part, test_new_parts, test_unheld_piece, test_contact_on_model_edge, test_bracing, test_brace_length,
                 test_brace_need, test_brace_crossing, test_half_crosses, test_merging, test_short_pillars, test_xy_distance, test_no_late_modules):  # last: they check everything the others ran
        test()
    if failures:
        print('\nFAILED')
        for failure in failures:
            print(f'  {failure}')
        sys.exit(1)
    print('\nAll checks passed')


if __name__ == '__main__':
    main()

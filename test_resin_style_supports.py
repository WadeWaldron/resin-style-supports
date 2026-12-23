"""Runs Resin Style Supports' planner on synthetic models, without OrcaSlicer.

    uv run --no-project --with shapely --with numpy python -I test_resin_style_supports.py

Each model is built as layers of shapely polygons. The `orca` module is stubbed, so only the
pure geometry code runs: sampling, routing and the per-layer pin sections.
"""
import importlib.util
import math
import sys
import types
from pathlib import Path

import shapely
from shapely.geometry import Point, box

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
        return box(-10, -10, 10, 10)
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
            shapes.append(disc(1.2 if z >= 3 else 0.3, 2))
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
}


def layers_for(model, height, layer):
    layers = []
    z = 0.0
    while z < height - 1e-9:
        shape = model(z + layer / 2)
        layers.append(plugin._Slice(z, z + layer, shape if shape is not None else shapely.Polygon()))
        z += layer
    return layers


BASELINE = {'xy_distance': 0.35, 'vertical_contact_gap_layers': 0}


def plan(model, height, layer, **overrides):
    settings = plugin._settings('{}')
    settings.update(BASELINE)  # keep counts comparable with earlier results
    settings.update(overrides)
    layers = layers_for(model, height, layer)
    routes = plugin._plan(layers, settings, 30, False, lambda: False)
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


def braces(routes):
    return [m for m in routes.members if not m.contact and m.start != m.end]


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
    """Coverage check, spike tips, stacked features, minimum area and the off-the-wall bump."""
    routes = ran['ledge', 0.04][1]
    check(routes.accepted >= 12, f'ledge: expected the 8 mm ledge to be covered, got {routes.accepted} contacts')
    routes = ran['spike', 0.04][1]
    check(any(member.contact and abs(member.top - 2.0) < 1e-6 and math.dist(member.end, (0, 0)) < 0.1
              for member in routes.members), 'spike: the tip of the spike got no contact')
    check(contacts_in(ran['arm over skirt', 0.04][1], 4.5, 99, -99, 99), 'arm over skirt: the arm got no contacts')
    routes = ran['tiny bumps', 0.04][1]
    check(routes.accepted + routes.rejected == 0, 'tiny bumps: bumps under the minimum area got contacts')
    routes = ran['crease', 0.04][1]
    check(routes.accepted + routes.rejected == 0, 'crease: a bump starting just off the wall was treated as an island')


def test_island_support():
    """Boots get several contacts in the band, the hem is covered at the island spacing, nothing else changes."""
    routes = ran['lifted boot', 0.04][1]
    _, plain = plan(lifted_boot, 11, 0.04, island_support_height=0)
    boot = contacts_in(routes, 1.9, 3.6, 5, 11)
    check(len(boot) >= 3, f'lifted boot: expected the boot spread over 3+ contacts, got {len(boot)}')
    check(len(contacts_in(plain, 1.9, 3.6, 5, 11)) == 1, 'lifted boot: with island support off the boot should keep 1 contact')
    above = len(contacts_in(routes, 3.6, 99, -99, 99)), len(contacts_in(plain, 3.6, 99, -99, 99))
    check(above[0] == above[1], f'lifted boot: contacts above the band changed with island support on {above}')

    routes = ran['lifted hem', 0.04][1]
    spacing = plugin._settings('{}')['island_contact_spacing']
    hem = [member.end for member in contacts_in(routes, 1.9, 3.6, -99, 99)]
    far = max(min(math.dist((x, y), xy) for xy in hem)
              for x in range(-7, 8) for y in range(-7, 8) if math.hypot(x, y) <= 7.5)
    check(far <= spacing + 0.3, f'lifted hem: a spot under the hem is {far:.2f} mm from a contact, expected about {spacing}')

    for name, (model, height) in MODELS.items():
        if name.startswith('lifted') or name == 'spike':
            continue
        _, off = plan(model, height, 0.04, island_support_height=0)
        on = ran[name, 0.04][1]
        check((on.accepted, on.rejected) == (off.accepted, off.rejected),
              f'{name}: island support changed a model with no islands')


def test_tip_shape():
    """The top layer of a tip is the tip diameter, and the vertical gap is that many whole layers."""
    layers, routes, sections = ran['flared', 0.04]
    tip = plugin._settings('{}')['tip_diameter']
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
          and defaults['threshold_angle'] == 30 and defaults['on_build_plate_only'] is True,
          'defaults: expected gap 1 layer, xy 0.3, threshold 30, on build plate only on')
    check(defaults['foot_brim'] is False and defaults['foot_brim_width'] == 3.0,
          'defaults: expected foot brim off, width 3 mm')
    check(defaults['side_contacts'] is False, 'defaults: expected side contacts off')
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
        radius = shaft + (base - shaft) * (1 - (routes.zs[0] - routes.ground) / cfg['foot_height'])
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
        _, brimmed = plan(model, height, 0.04, foot_brim=True)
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
              f'crowded ledge @ {layer}: an overhang contact within the contact spacing of another support was routed')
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
    _, _, _, tips = side_tips(split_post, 12, 0.04, side_contacts=True, side_contact_ratio=20)
    check(not tips, 'split post: a high ratio still added side contacts')
    _, _, _, tips = side_tips(split_post, 12, 0.04, side_contacts=True, tip_length=0)
    check(not tips, 'split post: tip length 0 still added side contacts')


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
        _, plain = plan(canopy, 21, layer, on_build_plate_only=False, pillar_bracing='none')
        check(not braces(plain), f'canopy @ {layer}: Pillar bracing None still added braces')
    for name, (model, height) in MODELS.items():
        _, loose = plan(model, height, 0.04, on_build_plate_only=False)
        landed = {p.member.start for p in loose.pillars if p.member.land and not p.member.thin}
        on_model = [m for m in braces(loose) if m.start in landed or m.end in landed]
        if on_model:
            print(f'{name} (plate only off): {len(on_model)} braces on pillars on the model')


def test_xy_distance():
    """No pin comes within the xy distance of the model, except at the top of a contact or where it lands."""
    gap = BASELINE['xy_distance']
    settings = plugin._settings('{}')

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
    for test in (test_models, test_sampling, test_island_support, test_tip_shape, test_settings, test_feet,
                 test_foot_brim, test_angled_tips, test_crowding, test_side_contacts, test_bracing,
                 test_xy_distance):  # last: it checks every plan kept by the others
        test()
    if failures:
        print('\nFAILED')
        for failure in failures:
            print(f'  {failure}')
        sys.exit(1)
    print('\nAll checks passed')


if __name__ == '__main__':
    main()

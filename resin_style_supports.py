# /// script
# requires-python = ">=3.12"
# dependencies = ["shapely~=2.1", "numpy>=1.26"]
#
# [tool.orcaslicer.plugin]
# name = "Resin Style Supports"
# description = "Resin-style point supports for FDM overhangs in OrcaSlicer 2.5.3, based on Resin Supports by Gartov. USE: In Process settings, add Resin Style Supports under Slicing Pipeline Plugin (not G-code post-processing). Turn native Enable support off. Slice and check Preview under model wall line types, not Support: pins use the model's filament and extrusion settings. CONFIGURE: Plugins > Config > Resin Style Supports for global settings, or Process > Plugin Configuration > Configure for a process override. Hover over a setting for its range and default. All support settings, including threshold angle, support/object xy distance and on build plate only, are set here, not in OrcaSlicer. Click Save settings, then re-slice."
# author = "Wade Waldron, based on Resin Supports by Gartov"
# version = "3.1.0"
# type = "slicing-pipeline"
# ///
"""Resin Style Supports for OrcaSlicer 2.5.3.

Copyright (C) 2026 Wade Waldron (Resin Style Supports changes).
Copyright (C) 2026 Gartov (OrcaSlicer adaptation).
Original plugin: https://github.com/danigt91/Gartov.OrcaSlicer.Plugin.ResinSupports
Upstream pin support generator: Stavros Kasidis and BambuStudio contributors.
https://github.com/stavroskasidis/BambuStudio-ResinSupports/blob/b1f8822b9aeabdca6b5fb2de682e0d9da64ca5af/src/libslic3r/Support/PinSupport.cpp
Modified by Gartov as a Python port for OrcaSlicer (2026-12-01).
Modified as Resin Style Supports (2026-12-16): contact spacing, overhang regions,
mini pillars, contact shape and stability changes. See resin_style_supports_design.md.
SPDX-License-Identifier: AGPL-3.0-only

You may redistribute and/or modify this program under the GNU Affero General
Public License, version 3. It is provided without any warranty. See the
accompanying LICENSE or https://www.gnu.org/licenses/agpl-3.0.html.
"""

import json
import math
import re
from bisect import bisect_left, bisect_right
from collections import defaultdict
from dataclasses import dataclass, field, replace
from html import escape
from itertools import combinations, product

import shapely
import numpy as np
import orca
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import polylabel, substring


_NUMBERS = {
    "max_overhang_distance": (1.5, 0.1, 20),
    "max_bridge_distance": (3.0, 0.2, 50),
    "threshold_angle": (30, 1, 89),
    "tip_diameter": (0.4, 0.1, 5),
    "tip_length": (1.0, 0, 20),
    "max_mini_pillar_length": (4.0, 0, 20),
    "pillar_diameter": (1.2, 0.2, 10),
    "foot_diameter": (8.0, 0, 30),
    "foot_brim_width": (3.0, 0, 20),
    "max_brace_length": (15.0, 0, 100),
    "max_branch_length": (10.0, 0, 100),
    "max_tips_per_pillar": (12, 1, 50),
    "vertical_contact_gap_layers": (1, 0, 10),
    "xy_distance": (0.3, 0, 5),
    "height_to_base_ratio": (2.0, 0.5, 50),
}
_FLAGS = {
    "on_build_plate_only": False,
    "side_contacts": True,
}
_WHOLE_NUMBERS = ("max_tips_per_pillar", "vertical_contact_gap_layers")
_DEFAULTS = {key: limits[0] for key, limits in _NUMBERS.items()}
_DEFAULTS.update(_FLAGS)

_FOOT_MM = 1.0  # pillars on the bed: taper from foot to pillar diameter over this height
_LANDING_MM = 1.5  # pillars on the model: taper from tip to pillar diameter over this height
_LEAN_DEGREES = (15, 30, 45)  # leaned tips, from vertical; 45° is the steepest a branch runs
_MIN_PATCH_AREA = 1e-3  # mm²: smaller overhang patches (that aren't islands) are slicing noise
_LEVEL_MM = 0.1  # undersides this close in height count as the same height, for strands and holding upslope
_SIDE_LEAN_DEGREES = 45  # side contacts: the tip leans this far from vertical, away from the wall
_SIDE_TURNS = (0, 30, -30, 60, -60)  # side contacts: lean directions tried, in degrees from the wall's outward normal
_SIDE_CANDIDATES = 6  # side contacts: spots tried on the best side, then on the other
_LEFT_ALONE_MM = 1.0  # with less of a piece than this left above, a contact to steady it comes too late to help
_BRACE_STEP_MM = 0.25  # how finely heights are tried when looking for room for a brace
_MIN_PART_AREA = 0.01  # mm²: smaller pieces of a layer are slicing noise when following parts up the layers

_HELP = {
    'max_overhang_distance': 'How far a spot of an overhang may be, seen from above, from the model it grows from, a contact, or a line that bridges straight between two of those, before it needs a contact.',
    'max_bridge_distance': 'How far apart two holds (the model or contacts) at the same height may be and still hold a line printed straight from one to the other, across a gap or along an edge. Longer spans get contacts in between.',
    'tip_diameter': 'Diameter where a tapered pin touches the model: the top layer of a tip and the bottom layer of a pillar standing on the model. Must not exceed the pillar diameter. Too narrow for the extrusion width and it may not print; for a 0.4 nozzle, try 0.8. Also sets the width of mini pillars, how closely contacts follow a curved edge on a flat bottom, how tall a part can stand on one contact, and the largest speck left out of the print.',
    'tip_length': 'Length of the tip, which narrows from the pillar diameter to the tip diameter. Tips are vertical, but lean up to 45° when a contact has no room straight below it. Zero turns the taper off.',
    'max_mini_pillar_length': 'Supports from the model to the model this short or shorter print as a straight mini pillar with no taper or branches, as wide as a tip. Zero means they are always tapered pillars.',
    'pillar_diameter': 'Diameter of pillars, branches and braces. Keep this at least as large as the tip diameter.',
    'foot_diameter': 'Diameter of the flared foot on pillars that stand on the bed. It narrows to the pillar diameter over 1 mm of height. At or below the pillar diameter there is no flare.',
    'foot_brim_width': 'How far a single-layer brim reaches past the edge of each pillar foot on the bed, to help lone pillars stay down. Brims close together merge. Zero means no brim.',
    'max_branch_length': 'Longest angled branch from a contact to a pillar, measured along its slope. Zero means vertical pillars only.',
    'max_tips_per_pillar': 'Most contacts one pillar can carry, counting its own. Whole numbers only.',
    'threshold_angle': 'Overhangs flatter than this, measured from horizontal, get contacts. Same meaning as OrcaSlicer\'s Threshold angle, but set only here.',
    'vertical_contact_gap_layers': 'Number of empty layers between the tip and the model above it. Zero means tips touch the model. One layer snaps off cleanly on minis.',
    'xy_distance': 'Horizontal gap kept between the model and every pin. Pins only come closer at the very top of a contact and where a pillar lands on the model.',
    'max_brace_length': 'Farthest apart two pillars can be, center to center, and still get braced. Half this is the longest stretch of pillar left without a brace, so lower values add more braces. Pillars farther apart than half this are braced with crosses (or half crosses, where a whole one doesn\'t fit), closer ones with single diagonals. Zero means no bracing.',
    'on_build_plate_only': 'On: all supports stand on the bed, with nothing standing on the model (no mini pillars). Off: supports may also stand on the model when no route to the bed works.',
    'height_to_base_ratio': 'How tall a part may stand over its holds (contacts, the bed, or the piece it split off from), as a multiple of their narrowest width seen from above, before it gets more contacts. They lean in from below at 45°, or stand upright under a nearly flat surface. Higher means fewer.',
    'side_contacts': 'Lets the plugin hold a part by its walls when it gets too tall. When off, only surfaces that lean outward are used. Each tip leans in from below at 45° and fuses to the wall over its last layers, which can leave marks. Needs a tip length above zero.',
}

_ARTWORK = '''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 640 360" width="640" height="360"
role="img" aria-label="Two tapered pins supporting a layered overhang">
<rect width="640" height="360" rx="24" fill="#182827"/>
<path d="M94 300H546M130 314H510" fill="none" stroke="#52716b" stroke-width="3" stroke-linecap="round"/>
<path d="M236 277 253 260V173L263 150 273 173V260L290 277Z
M379 277 396 260V173L406 150 416 173V260L433 277Z" fill="#60dbc0"/>
<path d="M270 236 399 197" stroke="#60dbc0" stroke-width="13"/>
<path d="M270 237 399 198" stroke="#182827" stroke-width="2" opacity=".35"/>
<path d="M138 62H504V145H197V277H138Z" fill="#f2bd77"/>
<path d="M138 83H504M138 104H504M138 125H504M138 146H197M138 167H197
M138 188H197M138 209H197M138 230H197M138 251H197" stroke="#a96536" stroke-width="3"/>
<path d="M124 277H516" stroke="#9fbbb1" stroke-width="5" stroke-linecap="round"/>
</svg>'''


_CONFIG_GROUPS = (  # (key, label, unit); unit None is a checkbox
    ('Contacts', (('max_overhang_distance', 'Maximum overhang distance', 'mm'),
                  ('max_bridge_distance', 'Maximum bridge distance', 'mm'),
                  ('threshold_angle', 'Threshold angle', 'deg'),
                  ('tip_diameter', 'Tip diameter', 'mm'),
                  ('tip_length', 'Tip length', 'mm'),
                  ('vertical_contact_gap_layers', 'Vertical contact gap', 'layers'))),
    ('Pillars', (('pillar_diameter', 'Pillar diameter', 'mm'),
                 ('foot_diameter', 'Foot diameter', 'mm'),
                 ('foot_brim_width', 'Foot brim width', 'mm'),
                 ('max_brace_length', 'Maximum brace length', 'mm'),
                 ('xy_distance', 'Support/object xy distance', 'mm'),
                 ('on_build_plate_only', 'On build plate only', None),
                 ('max_mini_pillar_length', 'Maximum mini pillar length', 'mm'))),
    ('Branches', (('max_branch_length', 'Maximum branch length', 'mm'),
                  ('max_tips_per_pillar', 'Maximum tips per pillar', ''))),
    ('Stability', (('height_to_base_ratio', 'Height to base ratio', ''),
                   ('side_contacts', 'Side contacts', None))),
)


def _config_row(key, label, unit):
    if unit is None:
        help_text = escape(f'{_HELP[key]} Default: {"on" if _FLAGS[key] else "off"}.')
        return (f'<label title="{help_text}"><span>{label}</span>'
                f'<input type="checkbox" name="{key}" title="{help_text}"></label>')
    default, minimum, maximum = _NUMBERS[key]
    step = '1' if key in _WHOLE_NUMBERS else 'any'
    suffix = f' {unit}' if unit else ''
    help_text = escape(f'{_HELP[key]} Range: {minimum} to {maximum}{suffix}. Default: {default}{suffix}.')
    return (f'<label title="{help_text}"><span>{label} <small>{unit}</small></span>'
            f'<input title="{help_text}" type="number" name="{key}" value="{default}" min="{minimum}" '
            f'max="{maximum}" step="{step}" required></label>')


def _config_html():
    sections = ''.join(f'<fieldset><legend>{title}</legend>{"".join(_config_row(*field) for field in fields)}</fieldset>'
                       for title, fields in _CONFIG_GROUPS)
    return '''<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Resin Style Supports</title>
<style>:root{color-scheme:light dark;accent-color:#008776}*{box-sizing:border-box}
body{margin:12px;font:14px 'Segoe UI',sans-serif}form{max-width:35rem}fieldset{border:0;padding:0;margin:0 0 1rem;min-width:0}
legend{font-weight:600;padding:0 0 5px;border-bottom:1px solid GrayText;width:100%}
label{display:grid;grid-template-columns:minmax(0,1fr) minmax(5rem,28%);gap:.6rem;align-items:center;margin:.45rem 0}
small{color:GrayText}input,button{font:inherit;padding:.25rem .4rem}input{width:100%;min-width:0}
input[type=checkbox]{width:auto;justify-self:end}.actions{display:flex;gap:.45rem;flex-wrap:wrap}
header{display:flex;align-items:center;gap:.75rem;margin-bottom:1rem}
header svg{width:96px;height:54px;flex:none}h1{font-size:1.15rem;line-height:1.25;margin:0}header small{display:block;margin-top:.2rem}
output{display:block;margin:.5rem 0}output:empty{display:none}</style></head><body>
<header>''' + _ARTWORK + '''<div><h1>Resin Style Supports</h1><small>based on Resin Supports by Gartov</small></div></header>
<form id="settings">''' + sections + '''
<div class="actions"><button type="button" id="save">Save settings</button><button type="button" id="defaults">Load plugin defaults</button>
<button type="button" id="restore">Restore inherited settings</button></div><output role="status" id="status"></output></form>
<p>Copyright &copy; 2026 Wade Waldron (Resin Style Supports changes). Copyright &copy; 2026 Gartov (OrcaSlicer adaptation). Based on the work of Stavros Kasidis and BambuStudio contributors.
You may redistribute this plugin under the <a href="https://www.gnu.org/licenses/agpl-3.0.html">GNU AGPL v3</a>.
It comes with no warranty.</p>
<script>const defaults=''' + json.dumps(_DEFAULTS) + ''';
const form=document.querySelector('form'), statusText=document.querySelector('output'), api=window.orca;
let pending=null, saveTimeout=null, readOnly=true;
function show(values){for(const [key,fallback] of Object.entries(defaults)){
    const field=form.elements.namedItem(key), value=values[key] ?? fallback;
    if(field.type==='checkbox')field.checked=value;else field.value=value;
}}
function lock(locked){for(const field of form.querySelectorAll('input,button'))field.disabled=locked;}
lock(true);
api.onConfig(config=>{const values={...defaults,...config}, context=api.getContext();
    readOnly=!!context.readOnly;lock(readOnly);
    if(pending){
        const confirmed=Object.keys(defaults).every(key=>values[key]===pending[key]);
        clearTimeout(saveTimeout);pending=null;
        if(!confirmed && !readOnly){statusText.textContent='OrcaSlicer did not return the submitted settings. Check the dialog for an error and try again.';return;}
        statusText.textContent=context.scope==='preset'?'Applied to the current process. Save the process preset in OrcaSlicer to keep these changes.':'Global settings saved.';
    }
    show(values);
    if(readOnly)statusText.textContent='Read-only configuration.';
});
form.oninput=()=>{statusText.textContent='';};
document.querySelector('#save').onclick=()=>{
    if(readOnly)return;
    if(!form.reportValidity()){statusText.textContent='Check the highlighted field before saving.';return;}
    const values={};for(const key of Object.keys(defaults)){const field=form.elements.namedItem(key);
        values[key]=field.type==='checkbox'?field.checked:field.valueAsNumber;}
    if(values.tip_diameter>values.pillar_diameter){statusText.textContent='Tip diameter must not exceed pillar diameter.';
        form.elements.namedItem('tip_diameter').focus();return;}
    clearTimeout(saveTimeout);pending=values;statusText.textContent='Saving...';
    saveTimeout=setTimeout(()=>{if(pending)statusText.textContent='Save not confirmed. Check the OrcaSlicer dialog for an error before closing.';},5000);
    api.saveConfig(values);
};
document.querySelector('#defaults').onclick=()=>{show(defaults);statusText.textContent='Defaults loaded. Save settings to apply.';};
document.querySelector('#restore').onclick=()=>{clearTimeout(saveTimeout);pending=null;statusText.textContent='';api.restoreDefaults();};</script></body></html>'''


def _settings(raw):
    values = json.loads(raw or "{}")
    if not isinstance(values, dict):
        raise ValueError("Pin configuration must be a JSON object")
    settings = _DEFAULTS.copy()
    for key, (default, low, high) in _NUMBERS.items():
        value = values.get(key, default)
        if type(value) not in (int, float) or not math.isfinite(value) or not low <= value <= high:
            raise ValueError(f"{key} must be a number from {low} to {high}")
        settings[key] = value
    for key in _FLAGS:
        value = values.get(key, settings[key])
        if not isinstance(value, bool):
            raise ValueError(f"{key} must be true or false")
        settings[key] = value
    for key in _WHOLE_NUMBERS:
        if int(settings[key]) != settings[key]:
            raise ValueError(f"{key} must be a whole number")
        settings[key] = int(settings[key])
    if settings["tip_diameter"] > settings["pillar_diameter"]:
        raise ValueError("Tip diameter must not be larger than the pillar diameter")
    return settings


@dataclass(frozen=True)
class _Slice:
    bottom: float
    top: float
    solid: object

    @property
    def middle(self):
        return (self.bottom + self.top) * 0.5


class _Cancelled(Exception):
    pass


def _check(cancelled):
    if cancelled():
        raise _Cancelled


def _parts(shape, kind):
    if shape.is_empty:
        return
    if shape.geom_type == kind:
        yield shape
    elif hasattr(shape, "geoms"):
        for part in shape.geoms:
            yield from _parts(part, kind)


@dataclass
class _Patch:
    """Part of one layer that overhangs the layer below."""
    index: int
    shape: object
    island: bool  # the whole island starts here, with nothing below it
    reach: float  # how far a layer may overhang the one below without support


def _inside_point(shape):
    """The point deepest inside a polygon (its pole of inaccessibility)."""
    try:
        point = polylabel(shape, tolerance=0.01)
    except (ValueError, shapely.errors.ShapelyError):
        point = shape.representative_point()
    if point.is_empty:
        point = shape.representative_point()
    return point.x, point.y


def _overhang_tangent(threshold):
    """tan of the steepest slope that still needs support."""
    return math.tan(math.radians(min(89, threshold + 1)))


def _beside(part, lower, reach):
    """The layer below, near a part with nothing under it, if it's close enough to print off that wall; else None."""
    if reach <= 0:
        return None
    nearby = lower.intersection(part.envelope.buffer(2 * reach))
    return None if nearby.is_empty or part.distance(nearby) > reach else nearby


@dataclass(eq=False)
class _Loose:
    """A piece that starts in mid-air, followed up the layers until it joins the model."""
    pieces: list  # (layer index, polygon)
    first: int = None  # index of the first layer that prints
    joins: int = None  # index of the layer where it joins
    wide: bool = False  # got wider than a tip


def _printed_width(shape, line):
    """Diameter of the circle around what's left of a shape without the parts too thin to print."""
    printed = shape.buffer(-line / 2).buffer(line / 2) if line > 0 else shape
    return 0.0 if printed.is_empty else 2 * shapely.minimum_bounding_radius(printed)


def _joins_soon(layers, first, index, tip):
    """True if the layer at `index` is the one after `first`, or within half a tip diameter of height of it."""
    return index <= first + 1 or layers[index].bottom - layers[first].bottom <= tip / 2 + 1e-6


def _speck_area(settings):
    """The largest speck, in mm²: most of a tip's area. 0.1 for a 0.4 mm tip, which printed well."""
    return 0.8 * math.pi * (settings['tip_diameter'] / 2) ** 2


def _loose_pieces(layers, settings, threshold, cancelled):
    """Follow every piece that starts in mid-air until it joins the model or ends.

    One that's wider than a tip, and too large or too late to be a speck, is a real island: it isn't followed any
    further, and counts as the model for others that join it.
    """
    tangent = _overhang_tangent(threshold)
    tip, line = settings['tip_diameter'], settings.get('nozzle_diameter', 0) / 2
    found = []
    loose, held = [], list(_parts(layers[0].solid, 'Polygon'))  # the layer below: (polygon, _Loose), and the rest
    for index in range(1, len(layers)):
        _check(cancelled)
        lower, upper = layers[index - 1:index + 1]
        reach = (upper.middle - lower.middle) / tangent
        now_loose, now_held = [], []
        for part in _parts(upper.solid, 'Polygon'):
            under = []
            for shape, piece in loose:
                if piece not in under and part.intersects(shape):
                    under.append(piece)
            on_model = bool(held) and bool(shapely.intersects(held, part).any())
            if not on_model and not under:
                on_model = _beside(part, lower.solid, reach) is not None
            if on_model:
                for piece in under:
                    if piece.joins is None:
                        piece.joins = index
                now_held.append(part)
                continue
            if under:
                piece = under[0]
                for other in under[1:]:  # two loose pieces that meet go on as one
                    piece.pieces += other.pieces
                    piece.wide = piece.wide or other.wide
                    if piece.first is None or (other.first is not None and other.first < piece.first):
                        piece.first = other.first
                    found.remove(other)
                    loose = [(shape, piece if owner is other else owner) for shape, owner in loose]
                    now_loose = [(shape, piece if owner is other else owner) for shape, owner in now_loose]
            else:
                piece = _Loose([])
                found.append(piece)
            piece.pieces.append((index, part))
            width = _printed_width(part, line)
            piece.wide = piece.wide or width > tip
            if piece.first is None and width > 0:
                piece.first = index
            if piece.wide and (part.area > _speck_area(settings) or index + 1 == len(layers)
                               or not _joins_soon(layers, piece.first, index + 1, tip)):
                now_held.append(part)
            else:
                now_loose.append((part, piece))
        loose, held = now_loose, now_held
    return found


def _without_specks(layers, settings, threshold, cancelled):
    """The layers without their specks, the specks (layer index -> polygons), and the height of thin parts.

    A speck is no larger than 80% of a tip's area on any layer, and joins the model within half a tip diameter
    of height, or on the next layer. A thin part stays loose longer and never gets wider than a tip: it stays, but it
    may not print.
    """
    specks, thin = defaultdict(list), []
    for piece in _loose_pieces(layers, settings, threshold, cancelled):
        if piece.joins is None:
            continue
        if piece.first is not None and not _joins_soon(layers, piece.first, piece.joins, settings['tip_diameter']):
            if not piece.wide:
                thin.append(layers[piece.first].bottom)
            continue
        if max(shape.area for _, shape in piece.pieces) > _speck_area(settings):
            continue
        for index, shape in piece.pieces:
            specks[index].append(shape)
    cleaned = list(layers)
    for index, shapes in specks.items():
        kept = [part for part in _parts(layers[index].solid, 'Polygon') if not any(part.equals_exact(shape, 0) for shape in shapes)]
        cleaned[index] = _Slice(layers[index].bottom, layers[index].top, shapely.MultiPolygon(kept))
    return cleaned, dict(specks), thin


def _overhang_patches(layers, threshold, cancelled):
    tangent = _overhang_tangent(threshold)
    for index in range(1, len(layers)):
        _check(cancelled)
        lower, upper = layers[index - 1:index + 1]
        if upper.solid.is_empty or upper.solid.equals(lower.solid):
            continue
        reach = (upper.middle - lower.middle) / tangent
        for island in _parts(upper.solid, "Polygon"):
            overlap = island.intersection(lower.solid)
            if overlap.area == 0:
                nearby = _beside(island, lower.solid, reach)
                if nearby is None:
                    yield _Patch(index, island, True, reach)
                    continue
                # starts within overhang reach of the layer below: it prints off that wall, not in mid-air
                overlap = nearby
            for part in _parts(island.difference(overlap.buffer(reach)), "Polygon"):
                if part.area >= _MIN_PATCH_AREA:
                    yield _Patch(index, part, False, reach)


def _link_distance(reach):
    """Patches on neighbouring layers this close belong to the same overhang region."""
    return 1.5 * reach + 0.01


def _regions(patches, cancelled):
    """Group patches that touch across neighbouring layers into overhang regions."""
    parent = list(range(len(patches)))

    def root(item):
        while parent[item] != item:
            parent[item] = parent[parent[item]]
            item = parent[item]
        return item

    by_layer = defaultdict(list)
    for number, patch in enumerate(patches):
        by_layer[patch.index].append(number)
    for index, current in by_layer.items():
        previous = by_layer.get(index - 1)
        if not previous:
            continue
        _check(cancelled)
        tree = shapely.STRtree([patches[number].shape for number in previous])
        distance = _link_distance(max(patches[number].reach for number in current))
        pairs = tree.query([patches[number].shape for number in current], predicate='dwithin', distance=distance)
        for mine, theirs in pairs.T:
            first, second = root(current[mine]), root(previous[theirs])
            if first != second:
                parent[first] = second
    groups = defaultdict(list)
    for number, patch in enumerate(patches):
        groups[root(number)].append(patch)
    return sorted(groups.values(), key=lambda region: min(patch.index for patch in region))


class _Underside:
    """One overhang region seen from above: sample spots on it, how high its underside is there, and what holds them.

    A spot is held within the maximum overhang distance of a hold (the model the region grows from, or a
    contact) or of a strand: a printed line that runs straight between two holds at the same height, no longer
    than the maximum bridge distance. Lines run straight across a gap between two parts of the model, and along
    an edge. In the middle of a flat area they turn in mid-air, so no contact can hold it. Contacts and strands only hold spots level with them or higher.
    """

    def __init__(self, region, layers, settings, cancelled):
        self.settings, self.cancelled = settings, cancelled
        self.region, self.edges = region, {}
        self.indices = np.array([patch.index for patch in region])
        self.tree = shapely.STRtree([patch.shape for patch in region])
        self.tolerance = _link_distance(max(patch.reach for patch in region))
        self.footprint = shapely.union_all([patch.shape for patch in region]).buffer(self.tolerance).buffer(-self.tolerance)
        self.lowest, self.highest = int(self.indices.min()), int(self.indices.max())
        self.bottoms = np.array([layer.bottom for layer in layers])
        # an island has no model holding it
        solid = None if any(patch.island for patch in region) else layers[self.lowest - 1].solid
        span = settings['max_bridge_distance']
        if solid is not None and not self.footprint.is_empty:
            solid = solid.intersection(box(*self.footprint.bounds).buffer(span + 1))
        self.model = None if solid is None or solid.is_empty else solid

    def level(self, points):
        """Layer index of the underside at each point: the patch there, or the nearest one."""
        found, patches = self.tree.query_nearest(shapely.points(points), all_matches=True)
        result = np.full(len(points), np.iinfo(np.int64).max)
        np.minimum.at(result, found, self.indices[patches])
        return result

    def hold(self, contacts, place):
        """Call place(index, xy) for contacts until every spot is held. `contacts`: (index, xy) already there."""
        cfg = self.settings
        self.reach, self.span, tip = cfg['max_overhang_distance'], cfg['max_bridge_distance'], cfg['tip_diameter']
        footprint = self.footprint
        if footprint.is_empty:
            return
        step = max(min(self.reach / 8, self.span / 8), math.sqrt(footprint.area / 4000))
        left, low, right, high = footprint.bounds
        xs, ys = np.meshgrid(np.arange(left + step / 2, right, step), np.arange(low + step / 2, high, step))
        xs, ys = xs.ravel(), ys.ravel()
        inside = shapely.contains_xy(footprint, xs, ys)
        edges = [xy for part in _parts(footprint, 'Polygon') for ring in (part.exterior, *part.interiors)
                 for xy in ring.segmentize(step).coords[:-1]]
        self.points = np.array([*zip(xs[inside].tolist(), ys[inside].tolist()), *edges]).reshape(-1, 2)
        self.levels = self.level(self.points)
        self.heights = self.bottoms[self.levels]
        self.distance = np.full(len(self.points), np.inf)  # to the nearest hold or strand
        self.apart = np.full(len(self.points), np.inf)  # to the nearest contact, whatever its height
        self.contacts = []
        whole = footprint if self.model is None else shapely.union_all([footprint, self.model])
        self.under = whole.buffer(tip)  # strands stay under the part, straying no more than a tip diameter
        shapely.prepare(self.under)
        inner = whole.buffer(-tip / 2)
        limit = self.reach + step / 2  # as exact as the spots are
        if self.model is not None:
            self.distance = shapely.distance(self.model, shapely.points(self.points))
            self.bridge_model(limit)
        for index, xy in contacts:
            self.add(index, xy)
        self.limits = np.full(len(self.points), limit)
        self.loosen_middles(limit, self.span / 2 - step / 2)
        center = np.array(footprint.centroid.coords[0])

        for attempt in range(10000):
            if attempt % 16 == 0:
                _check(self.cancelled)
            loose = self.distance > self.limits
            if not loose.any():
                return
            # farthest from every hold, but near enough to bridge back to one if any spot is
            near = loose & (self.distance <= self.span - 2 * step)
            pool = np.flatnonzero(near if near.any() else loose)
            far = self.distance[pool].max()
            pool = pool[self.distance[pool] >= far - step / 2]
            # of those, the one farthest from other contacts, or from the middle
            spread = self.apart[pool]
            if not np.isfinite(spread).all():
                spread = np.hypot(*(self.points[pool] - center).T)
            spot = self.points[pool[spread.argmax()]]
            away = np.hypot(*(self.points - spot).T)
            options = np.flatnonzero(loose & (away <= self.reach))
            options = options[self.levels[options] == self.levels[options].min()]
            pick = options[away[options].argmin()]
            index, xy = int(self.levels[pick]), tuple(self.points[pick].tolist())
            moved = self.inwards(index, xy, inner, whole)
            place(index, moved)
            self.add(index, moved)  # even if it was dropped: another is within a tip diameter of it
            self.mark(np.hypot(*(self.points - xy).T), self.bottoms[index])  # still holds what it held from the edge
            self.distance[pool[spread.argmax()]] = 0

    def loosen_middles(self, limit, loosest):
        """The edges of flat areas have contacts already, and nothing can really hold the middle. Leave it out, or in a
        large flat area let it be half the bridge distance from a hold, so no gap across it is longer than that
        distance. A bridge, with model on both sides of a spot, is held like anything else."""
        for patch in self.region:
            if not _is_flat(patch.shape, self.settings['tip_diameter']):
                continue
            spots = np.flatnonzero((self.levels == patch.index) & (self.distance > limit))
            spots = spots[shapely.dwithin(patch.shape, shapely.points(self.points[spots]), 1e-6)]
            if self.model is not None and patch.index == self.lowest and len(spots):
                some = spots[::max(1, len(spots) // 200)]
                left, low, right, high = self.model.bounds
                hits = self.rays(self.points[some], 24, math.hypot(right - left, high - low) + self.span)
                gap = np.array([any(found[i] and found[i + 12] and self.under.covers(LineString([found[i], found[i + 12]]))
                                    for i in range(12)) for found in hits])
                spots = spots[~gap[shapely.STRtree(shapely.points(self.points[some])).nearest(
                    shapely.points(self.points[spots]))]]
            if _is_large(patch.shape, self.span):
                self.limits[spots] = max(limit, loosest)
            else:
                self.distance[spots] = 0

    def inwards(self, index, xy, inner, whole):
        """Move a contact in from the edge until its whole tip is under the part, staying at its own height."""
        tip = self.settings['tip_diameter']
        moved = _inwards(xy, whole, tip, inner)
        if moved == xy or self.level([moved])[0] == index:
            return moved
        level = np.flatnonzero((self.levels == index) & (np.hypot(*(self.points - xy).T) <= tip))
        level = level[shapely.intersects_xy(inner, *self.points[level].T)] if len(level) else level
        if not len(level):
            return xy
        return tuple(self.points[level[np.hypot(*(self.points[level] - xy).T).argmin()]].tolist())

    def mark(self, distance, height):
        """Lower the distance of every spot level with `height` or higher."""
        reached = self.heights >= height - _LEVEL_MM
        self.distance[reached] = np.minimum(self.distance[reached], distance[reached])

    def strand(self, start, end, height):
        if not self.under.covers(LineString([start, end])):
            return
        start, along = np.array(start), np.subtract(end, start)
        fraction = np.clip((self.points - start) @ along / max(along @ along, 1e-12), 0, 1)
        self.mark(np.hypot(*(self.points - start - fraction[:, None] * along).T), height)

    def add(self, index, xy):
        height = self.bottoms[index]
        away = np.hypot(*(self.points - xy).T)
        self.apart = np.minimum(self.apart, away)
        self.mark(away, height)
        low = self.model is not None and height <= self.bottoms[self.lowest] + _LEVEL_MM  # level with the model
        for other, where in self.contacts:
            if 0 < math.dist(xy, where) <= self.span and abs(self.bottoms[other] - height) <= _LEVEL_MM:
                if self.beside_edge(index, other).covers(LineString([xy, where])) or low and self.crosses_gap(xy, where):
                    self.strand(xy, where, max(height, self.bottoms[other]))
        self.contacts.append((index, xy))
        if low:
            for hit in self.rays([xy], 36)[0]:
                if hit is not None and self.crosses_gap(xy, hit):
                    self.strand(xy, hit, height)
            for end in self.along_edge(index, xy):
                self.strand(xy, end, height)

    def beside_edge(self, one, other):
        """Where a strand between two layers of the region follows an edge: no more than a tip diameter from the
        line contacts sit on, half a tip in."""
        key = min(one, other), max(one, other)
        if key not in self.edges:
            shapes = [patch.shape.boundary for patch in self.region if key[0] <= patch.index <= key[1]]
            self.edges[key] = shapely.union_all(shapes).buffer(1.5 * self.settings['tip_diameter'] + 1e-6)
            shapely.prepare(self.edges[key])
        return self.edges[key]

    def along_edge(self, index, xy):
        """Where the model is met by following an edge from xy: the nearest end, and the nearest the other way."""
        near = self.model.intersection(Point(xy).buffer(self.span))
        ends = [end for part in _parts(near, 'Polygon') for end in part.exterior.segmentize(0.1).coords[:-1]
                if 0 < math.dist(xy, end) <= self.span]
        if not ends:
            return
        beside = shapely.covers(self.beside_edge(self.lowest, index), shapely.linestrings([(xy, end) for end in ends]))
        ends = sorted((end for end, fits in zip(ends, beside) if fits), key=lambda end: math.dist(xy, end))
        if ends:
            yield ends[0]
            first = np.subtract(ends[0], xy)
            yield from [end for end in ends if first @ np.subtract(end, xy) < 0][:1]

    def crosses_gap(self, start, end):
        """True if the line through start and end runs from model to model under the part, like a bridge."""
        if math.dist(start, end) < 1e-9:  # a contact right on the model's edge: no gap, and no direction to follow
            return False
        along = np.subtract(end, start) / math.dist(start, end)
        left, low, right, high = self.model.bounds
        length = math.hypot(right - left, high - low) + self.span
        stops = []
        for origin, way in ((start, -along), (end, along)):
            met = LineString([origin, origin + way * length]).intersection(self.model)
            if met.is_empty:
                return False
            stops.append(shapely.shortest_line(met, Point(origin)).coords[0])
        return stops[0] == stops[1] or self.under.covers(LineString(stops))

    def rays(self, points, count, length=None):
        """For each point, where rays in `count` directions first meet the model within `length` (the bridge distance)."""
        angles = np.arange(count) * math.tau / count
        starts = np.repeat(np.asarray(points, float), count, axis=0)
        ends = starts + (length or self.span) * np.tile(np.column_stack([np.cos(angles), np.sin(angles)]), (len(points), 1))
        met = shapely.intersection(shapely.linestrings(np.stack([starts, ends], axis=1)), self.model)
        hits = shapely.get_point(shapely.shortest_line(met, shapely.points(starts)), 0)
        found = [None if hit is None or hit.is_empty else (hit.x, hit.y) for hit in hits]
        return [found[at:at + count] for at in range(0, len(found), count)]

    def bridge_model(self, limit):
        """Strands from model to model, like the posts under a bridge: hold the spots along them."""
        loose = np.flatnonzero((self.distance > limit) & (self.heights <= self.bottoms[self.lowest] + _LEVEL_MM))
        loose = loose[::max(1, len(loose) // 400)]
        if not len(loose):
            return
        bridged = []
        for number, hits in zip(loose, self.rays(self.points[loose], 24)):
            spot = self.points[number]
            ranges = [math.inf if hit is None else math.dist(hit, spot) for hit in hits]
            for i in range(12):
                if ranges[i] + ranges[i + 12] <= self.span + 1e-9:
                    bridged.append((hits[i], hits[i + 12]))
                    break
        for start, end in bridged:
            self.strand(start, end, self.bottoms[self.lowest])


def _inwards(xy, shape, tip, inner=None):
    """Move xy in from the edge of `shape` until a whole tip fits; where it's too narrow, to the middle."""
    for part in (1, 0.75, 0.5, 0.25):
        room = inner if part == 1 and inner is not None else shape.buffer(-tip / 2 * part)
        if room.is_empty:
            continue
        near = shapely.shortest_line(room, Point(xy)).coords[0]
        if math.dist(near, xy) <= tip * part:
            return near
    return xy


def _edge_spots(ring, span, stray):
    """Spots along a closed outline: neighbours no more than `span` apart, with the outline between them no more
    than `stray` from the straight line. The fewest that fit (at least three), evened out, from the sharpest corner."""
    points = np.array(ring.segmentize(max(0.02, min(stray / 4, ring.length / 60))).coords[:-1])
    count = len(points)
    # start at the sharpest corner: where the outline turns most over a short stretch
    width = max(1, round(stray / (ring.length / count)))
    before, after = points - np.roll(points, width, axis=0), np.roll(points, -width, axis=0) - points
    points = np.roll(points, -int(np.abs(np.arctan2(before[:, 0] * after[:, 1] - before[:, 1] * after[:, 0],
                                                    (before * after).sum(axis=1))).round(3).argmax()), axis=0)
    loop = np.vstack([points, points[:1]])

    def walk(scale):
        picks = [0]
        for i in range(2, count + 1):
            start, along = loop[picks[-1]], loop[i] - loop[picks[-1]]
            between = loop[picks[-1] + 1:i] - start
            size = max(math.hypot(*along), 1e-9)
            fraction = np.clip(between @ along / size ** 2, 0, 1)
            bow = np.hypot(*(between - fraction[:, None] * along).T).max() if len(between) else 0
            if size > span * scale or bow > stray * scale:
                picks.append(i - 1)
        return picks

    picks = walk(1)
    if len(picks) < 3:
        return [tuple(points[count * k // 3].tolist()) for k in range(3)]
    low, high, best = 0.05, 1.0, picks
    for _ in range(10):  # the tightest limits that need no more contacts: the most even spacing
        middle = (low + high) / 2
        tighter = walk(middle)
        low, high, best = (low, middle, tighter) if len(tighter) <= len(picks) else (middle, high, best)
    return [tuple(points[i].tolist()) for i in best]


def _is_flat(shape, tip):
    """Wider than two tips on one layer: its edge needs contacts of its own, and its middle can't be held."""
    return not shape.buffer(-tip).is_empty


def _is_large(shape, span):
    """Wider than the bridge distance both ways."""
    return not shape.buffer(-span / 2 - 0.01).is_empty


def _split_evenly(points, span, stray):
    """Spots along an open line, ends included: the fewest, evenly spaced, that keep neighbours within `span` and
    the line between them within `stray` of straight."""
    line = LineString(points)
    for count in range(max(1, math.ceil(math.dist(points[0], points[-1]) / span - 1e-6)), len(points) + 1):
        spots = [line.interpolate(k / count, normalized=True) for k in range(count + 1)]
        pieces = [substring(line, k / count, (k + 1) / count, normalized=True) for k in range(count)]
        if all(one.distance(other) <= span + 1e-6
               and max(Point(xy).distance(LineString([one, other])) for xy in piece.coords) <= stray
               for one, other, piece in zip(spots, spots[1:], pieces)):
            break
    return [(spot.x, spot.y) for spot in spots]


def _corners(points, width):
    """Where an open line turns more than 45° over `width` spots each way: the sharpest spot of each turn."""
    if len(points) <= 2 * width:
        return []
    before, after = points[width:-width] - points[:-2 * width], points[2 * width:] - points[width:-width]
    turn = np.abs(np.arctan2(before[:, 0] * after[:, 1] - before[:, 1] * after[:, 0], (before * after).sum(axis=1)))
    found = []
    for i in np.argsort(-turn.round(3), kind='stable'):
        if turn[i] <= math.pi / 4:
            break
        if all(abs(i + width - other) > 2 * width for other in found):
            found.append(int(i + width))
    return sorted(found)


def _overhang_edge_spots(patch, wall, settings):
    """Spots along the edge of a flat overhang that grows from `wall`, the layer below: at both ends of each stretch
    that reaches past the overhang distance, at its corners, and between them where they're too far apart."""
    reach, span, tip = settings['max_overhang_distance'], settings['max_bridge_distance'], settings['tip_diameter']
    clear = min(settings['xy_distance'] + tip / 2, reach)  # a pin closer to the wall than this has no room
    wall = wall.intersection(box(*patch.shape.bounds).buffer(reach + span))
    edge = patch.shape.boundary.difference(wall.buffer(patch.reach + 0.02))
    if edge.geom_type == 'MultiLineString':
        edge = shapely.line_merge(edge)
    step = tip / 8
    spots = []
    for line in _parts(edge, 'LineString'):
        points = np.array(line.segmentize(step).coords)
        away = shapely.distance(wall, shapely.points(points))
        past = away > reach
        if not past.any():
            continue
        if line.is_closed and past.all():
            spots += _edge_spots(line, span, tip)
            continue
        chord = LineString([points[0], points[-1]])
        if not line.is_closed and shapely.distance(chord, shapely.points(points)).max() <= tip:
            spots += _split_evenly(points, span, tip)[1:-1]  # straight from model to model
            continue
        if line.is_closed:  # start where the wall holds it
            start = int(away.argmin())
            points, away = np.roll(points[:-1], -start, axis=0), np.roll(away[:-1], -start)
            past = away > reach
        travelled = np.concatenate([[0], np.hypot(*np.diff(points, axis=0).T).cumsum()])
        changes = np.flatnonzero(np.diff(np.concatenate([[0], past, [0]]).astype(int)))
        for first, last in zip(changes[::2], changes[1::2] - 1):
            if travelled[first] <= 2 * reach:  # leaves the wall here
                first = int(np.flatnonzero(away[:first + 1] >= clear)[0])
            if travelled[-1] - travelled[last] <= 2 * reach:
                last += int(np.flatnonzero(away[last:] >= clear)[-1])
            stretch = points[first:last + 1]
            if len(stretch) < 2:
                spots.append(tuple(stretch[0].tolist()))
                continue
            stops = [0, *_corners(stretch, 4), len(stretch) - 1]
            for one, other in zip(stops, stops[1:]):
                spots += _split_evenly(stretch[one:other + 1], span, tip)
    return list(dict.fromkeys(spots))


def _sample(layers, settings, threshold, cancelled):
    """Contacts against sagging: (index, xy) list, the island contacts among them, and large flat areas.

    1. Group overhang patches into regions across layers.
    2. Islands that start in mid-air get a contact at their lowest point, or around the edge of a flat bottom.
    3. Flat overhangs get contacts along the edge that reaches out from the model.
    4. Each region gets contacts until every spot of it that can be held is (see `_Underside`).

    Large flat areas, wider than the bridge distance both ways, are reported as the layer index of each.
    """
    tip, span = settings['tip_diameter'], settings['max_bridge_distance']
    patches = list(_overhang_patches(layers, threshold, cancelled))
    regions = _regions(patches, cancelled)
    contacts = []
    occupied = defaultdict(list)
    size = max(tip, 0.5)

    def cell(point):
        return tuple(math.floor(value / size) for value in point)

    def add(index, xy):
        """Keep a contact unless another is closer than one tip diameter in 3D."""
        point = (xy[0], xy[1], layers[index].bottom)
        col, row, level = cell(point)
        if any(math.dist(point, other) < tip - 1e-9
               for dx, dy, dz in product((-1, 0, 1), repeat=3)
               for other in occupied.get((col + dx, row + dy, level + dz), ())):
            return False
        occupied[cell(point)].append(point)
        contacts.append((index, xy))
        return True

    islands = set()
    for patch in (patch for region in regions for patch in region if patch.island):
        _check(cancelled)
        spots = [_inside_point(patch.shape)]
        if _is_flat(patch.shape, tip):
            spots = [_inwards(xy, patch.shape, tip) for ring in (patch.shape.exterior, *patch.shape.interiors)
                     for xy in _edge_spots(ring, span, tip)]
        for xy in spots:
            if add(patch.index, xy):
                islands.add((patch.index, xy))
    for patch in patches:
        if not patch.island and _is_flat(patch.shape, tip):
            _check(cancelled)
            solid = layers[patch.index].solid.intersection(box(*patch.shape.bounds).buffer(2 * tip))
            for xy in _overhang_edge_spots(patch, layers[patch.index - 1].solid, settings):
                add(patch.index, _inwards(xy, solid, tip))

    for region in regions:
        _check(cancelled)
        under = _Underside(region, layers, settings, cancelled)
        held = [(index, xy) for index, xy in contacts if under.lowest <= index <= under.highest
                and under.footprint.distance(Point(xy)) < under.tolerance]
        under.hold(held, add)
    large = [patch.index for patch in patches if _is_large(patch.shape, span)]
    return contacts, islands, large


@dataclass
class _Member:
    start: tuple
    end: tuple
    bottom: float
    top: float
    neck: float = 0.0
    contact: bool = True
    foot: bool = False
    land: float = 0.0  # height above bottom that tapers onto the model (pillar on the model)
    thin: float = 0.0  # radius of a mini pillar; 0 = normal pillar
    touch: float = -1.0  # height at the top of a contact that may reach the model; < 0 = from the threshold
    lift: float = 0.0  # how far a contact was moved up, through model too thin to print
    slant: bool = False  # leaned tip: straight from start to end over its whole height, tapering along it
    wide: float = 0.0  # widest radius allowed (a leaned tip on a pillar too short to reach full width); 0 = no limit
    tip: object = None  # the leaned tip this pillar or branch carries on its top
    turns: tuple = field(default=(), compare=False, repr=False)  # side contact: its tip in every direction it may lean

    def center(self, z):
        run = self.top - self.bottom if self.slant else self.top - self.neck - self.bottom
        fraction = min(1.0, max(0.0, (z - self.bottom) / run)) if run > 0 else 1.0
        return tuple(start + (end - start) * fraction for start, end in zip(self.start, self.end))


@dataclass
class _Pillar:
    member: _Member
    contact: tuple = None  # the contact it holds, for the crowding rule
    tips: int = 1
    branches: list = field(default_factory=list)


class _Routes:
    def __init__(self, layers, settings, cancelled):
        self.layers = layers
        self.settings = settings
        self.cancelled = cancelled
        self.zs = [layer.middle for layer in layers]
        self.tops = [layer.top for layer in layers]
        self.ground = layers[0].bottom
        bounds = [layer.solid.bounds for layer in layers if not layer.solid.is_empty]
        self.envelope = None
        if bounds:
            left, low, right, high = zip(*bounds)
            self.envelope = box(min(left), min(low), max(right), max(high))
        self.keepouts = {}
        self.pillars = []
        self.cells = defaultdict(list)
        self.holds = defaultdict(list)  # layer index -> xy of every routed contact there (for steadying parts)
        self.loose = {}  # layer index -> polygons of the part being steadied, above its last hold
        self.steadied = 0  # upright contacts added to steady a part
        self.sides = 0  # angled contacts added to steady a part
        self.too_tall = []  # height of each part that got too tall with nothing to hold it by
        self.large = []  # height of each large flat area
        self.specks = {}  # specks left out of the print: layer index -> polygons
        self.thin = []  # height of each thin part that starts in mid-air
        self.members = []
        self.accepted = 0
        self.rejected = 0
        self.lowest_missed_z = None

    def indices(self, member):
        ceilings = self.tops if member.contact else self.zs
        return range(bisect_left(self.zs, member.bottom), bisect_right(ceilings, member.top + 1e-8))

    def keepout(self, index):
        if index not in self.keepouts:
            solid = self.layers[index].solid
            gap = self.settings['xy_distance']
            shape = solid.buffer(gap) if gap and not solid.is_empty else solid
            shapely.prepare(shape)
            self.keepouts[index] = shape
        return self.keepouts[index]

    def clear(self, member):
        indices = self.indices(member)
        if not indices:
            return False
        for index in indices:
            if index % 64 == 0:
                _check(self.cancelled)
            if member.land and self.zs[index] < member.bottom + member.land:
                continue
            if member.lift and self.layers[index].bottom >= member.top - member.lift - 1e-9:
                continue
            # only the very top of a contact may come closer to the model than the xy distance
            shape = self.layers[index].solid if self.touching(member, index) else self.keepout(index)
            if shapely.intersects_xy(shape, *member.center(self.zs[index])):
                return False
        return True

    def touching(self, member, index):
        """True on the top layers of a contact, where it may come right up to the model.

        That's the height over which the supported slope is still within the contact's radius:
        radius × tan(threshold). Below it, contacts keep the xy distance like any pillar.
        """
        if not member.contact:
            return False
        if member.touch >= 0:
            height = member.touch
        else:
            height = (member.thin or self.settings['tip_diameter'] / 2) * self.settings['overhang_tangent']
        return self.tops[index] > member.top - member.lift - height - 1e-9

    def on_loose(self, xy, height):
        """True if a pillar at xy starting at this height stands on the part it would have to steady."""
        below = bisect_right(self.tops, height + 1e-6) - 1  # the layer it stands on
        return any(piece.distance(Point(xy)) < 1e-6 for piece in self.loose.get(below, ()))

    def cell(self, xy):
        size = self.settings['max_branch_length'] or 1
        return tuple(math.floor(value / size) for value in xy)

    def neighbours(self, xy):
        span = self.settings['max_branch_length']
        if span <= 0:
            return []
        col, row = self.cell(xy)
        candidates = ((math.dist(xy, self.pillars[index].member.start), index)
                      for dx, dy in product((-1, 0, 1), repeat=2)
                      for index in self.cells.get((col + dx, row + dy), ()))
        return sorted(item for item in candidates if item[0] <= span)

    def attach(self, layer_index, xy, plate_only, touch=-1.0, top=None, neck=None, contact=True,
               holds=None, island=False, lift=0.0):
        """Route a contact at xy, or (with top, neck 0 and contact off) the base of a leaned tip.

        `holds` is the contact being held (xy itself unless routing from a leaned tip's base).
        """
        cfg = self.settings
        holds = holds or xy
        if top is None:
            top = self.layers[max(0, layer_index - cfg['vertical_contact_gap_layers'])].bottom
        if neck is None:
            neck = cfg['tip_length']
        for distance, index in self.neighbours(xy):
            trunk = self.pillars[index]
            if trunk.member.land and (trunk.member.top - trunk.member.bottom
                                      <= max(cfg['max_mini_pillar_length'], trunk.member.land) + 1e-9):
                continue  # mini pillars, and others on the model as short, don't carry branches
            if trunk.tips >= cfg['max_tips_per_pillar']:
                continue
            join = min(top - neck - distance, trunk.member.top - trunk.member.neck)
            if join <= trunk.member.bottom or math.hypot(distance, top - neck - join) > cfg['max_branch_length']:
                continue
            if trunk.member.land and self.on_loose(trunk.member.start, trunk.member.bottom):
                continue
            branch = _Member(trunk.member.start, xy, join, top, neck, contact=contact, touch=touch, lift=lift)
            if self.clear(branch):
                trunk.tips += 1
                trunk.branches.append(branch)
                self.members.append(branch)
                return True

        bottom = self.ground
        for index in range(layer_index - 1, -1, -1):
            if index % 64 == 0:
                _check(self.cancelled)
            if lift and self.layers[index].bottom >= top - lift - 1e-9:
                continue
            if shapely.intersects_xy(self.layers[index].solid, *xy):
                bottom = self.layers[index].top
                break
        on_bed = bottom == self.ground
        shaft = _Member(xy, xy, bottom, top, neck, contact=contact, foot=on_bed,
                        land=0.0 if on_bed else _LANDING_MM, touch=touch, lift=lift)
        short = cfg['max_mini_pillar_length']
        if contact and not on_bed and short and top - bottom <= short:
            shaft.thin = cfg['tip_diameter'] / 2  # never under a leaned tip: that's a normal pillar
        if shaft.foot and self.clear(shaft):
            self.add_pillar(shaft, holds)
            return True

        # Prefer an angled branch down to the bed; land on the model only as a last resort.
        reach = min(cfg['max_branch_length'] / math.sqrt(2), top - neck - self.zs[0])
        rings = 0 if reach <= 0 or self.envelope is None else \
            min(8, max(1, math.ceil(reach / cfg['pillar_diameter'])))
        for outside, ring in product((False, True), range(1, rings + 1)):  # inside the model's outline box first
            distance = reach * ring / rings
            join = top - neck - distance
            for direction in range(12):
                _check(self.cancelled)
                angle = math.tau * direction / 12
                root = (xy[0] + distance * math.cos(angle), xy[1] + distance * math.sin(angle))
                if shapely.intersects_xy(self.envelope, *root) == outside:
                    continue
                base = _Member(root, root, self.ground, join, contact=False, foot=True)
                branch = _Member(root, xy, join, top, neck, contact=contact, touch=touch, lift=lift)
                if self.clear(branch) and self.clear(base):
                    self.add_pillar(base, holds)
                    self.pillars[-1].branches.append(branch)
                    self.members.append(branch)
                    return True

        if not shaft.foot and not plate_only and not self.on_loose(xy, bottom):
            # keep supports on the model a bridge distance apart, seen from above, so tight gaps don't fill solid;
            # measured between contacts, so leaning can't dodge it, and islands always get their contact
            crowded = not island and any(math.dist(holds, other.contact) < cfg['max_bridge_distance']
                                         for other in self.pillars if other.member.land)
            if not crowded and self.clear(shaft):
                self.add_pillar(shaft, holds)
                return True
        return False

    def lean(self, index, xy, plate_only, touch=-1.0, island=False, lift=0.0):
        """Last resort for a contact that can't route: tilt the tip, then route from its base.

        Smallest lean first, 12 directions each. The tip keeps its length (along the slant) and taper.
        """
        cfg = self.settings
        length = cfg['tip_length']
        if length <= 0:
            return False
        top = self.layers[max(0, index - cfg['vertical_contact_gap_layers'])].bottom
        for degrees in _LEAN_DEGREES:
            rise = length * math.cos(math.radians(degrees))
            run = length * math.sin(math.radians(degrees))
            bottom = top - rise
            if bottom <= self.ground:
                continue
            for direction in range(12):
                _check(self.cancelled)
                angle = math.tau * direction / 12
                base = (xy[0] + run * math.cos(angle), xy[1] + run * math.sin(angle))
                if self.seat(_Member(base, xy, bottom, top, rise, touch=touch, lift=lift, slant=True),
                             plate_only, island):
                    return True
        return False

    def seat(self, tip, plate_only, island):
        """Add a leaned tip if it's clear and something routes from its base (no second tip, never a mini pillar).

        The tip widens no further than the top of the pillar it sits on.
        """
        below = bisect_right(self.tops, tip.bottom + 1e-9)  # layers wholly below the tip's base
        if self.clear(tip) and self.attach(below, tip.start, plate_only, top=tip.bottom, neck=0.0, contact=False,
                                           holds=tip.end, island=island):
            tip.wide = self.top_radius(self.members[-1])
            self.members[-1].tip = tip
            self.members.append(tip)
            return True
        return False

    def top_radius(self, member):
        """Radius of a pillar's top layer, or 0 if it reaches the full pillar diameter.

        A pillar on the model shorter than its landing taper never gets to full width; a leaned tip
        sitting on it only widens to match.
        """
        if not member.land or member.thin:
            return 0.0
        indices = self.indices(member)
        if not indices:
            return 0.0
        shaft = self.settings['pillar_diameter'] / 2
        tip = self.settings['tip_diameter'] / 2
        rise = max(0.0, self.layers[indices[-1]].bottom - member.bottom)
        return 0.0 if rise >= member.land else min(shaft, tip + (shaft - tip) * rise / member.land)

    def route(self, index, xy, plate_only, touch=-1.0, island=False, lift=0.0):
        if (self.attach(index, xy, plate_only, touch, island=island, lift=lift)
                or self.lean(index, xy, plate_only, touch, island=island, lift=lift)):
            self.accepted += 1
            self.holds[index].append(xy)
            return True
        self.missed(index)
        return False

    def missed(self, index):
        self.rejected += 1
        height = self.layers[index].bottom
        if self.lowest_missed_z is None or height < self.lowest_missed_z:
            self.lowest_missed_z = height

    def side(self, index, wall, normal, plate_only):
        """Side contact: a tip leaning in from below and outside, its top end against the wall at xy `wall`.

        `normal` points out of the model. The tip ends on the wall at the top of layer `index`, so half its
        top layer overlaps the wall and fuses to it; leaning 45°, it moves off the wall as it goes down.
        No vertical gap: there's nothing above it. Routed from its base like a leaned tip.
        """
        cfg = self.settings
        length = cfg['tip_length']
        if length <= 0:
            return False
        lean = math.radians(_SIDE_LEAN_DEGREES)
        rise, run = length * math.cos(lean), length * math.sin(lean)
        top = self.tops[index]
        bottom = top - rise
        if bottom <= self.ground:
            return False
        end = (wall[0] + normal[0] * 0.01, wall[1] + normal[1] * 0.01)  # just off the wall, so it's clear
        facing = math.atan2(normal[1], normal[0])
        tips = []
        for turn in _SIDE_TURNS:
            angle = facing + math.radians(turn)
            base = (end[0] + run * math.cos(angle), end[1] + run * math.sin(angle))
            # the top may come right up to the wall until the tip is the xy distance clear of it
            away = math.tan(lean) * math.cos(math.radians(turn))
            touch = min(rise, (cfg['tip_diameter'] / 2 + cfg['xy_distance']) / away)
            tips.append(_Member(base, end, bottom, top, rise, touch=touch, slant=True))
        for tip in tips:
            _check(self.cancelled)
            # like an island contact, it skips the crowding rule: the part needs it
            if self.seat(tip, plate_only, island=True):
                tip.turns = tuple(tips)
                self.accepted += 1
                self.sides += 1
                return True
        return False

    def add_pillar(self, shaft, contact=None):
        self.cells[self.cell(shaft.start)].append(len(self.pillars))
        self.pillars.append(_Pillar(shaft, contact or shaft.start))
        self.members.append(shaft)

    def brace(self):
        """Brace pillars wherever they have a bare stretch longer than half the maximum brace length.

        Tallest pillars first, each from the bottom up. A brace counts for both pillars it joins.
        """
        cfg = self.settings
        longest = cfg['max_brace_length']
        if longest <= 0:
            return
        limit = longest / 2
        shafts = [pillar.member for pillar in self.pillars if not pillar.member.thin]  # mini pillars are too short
        # braces meet a pillar between these: the top of its foot or landing, and the base of its tip
        lows = [shaft.bottom + (shaft.land or _FOOT_MM) for shaft in shafts]
        highs = [shaft.top - cfg['tip_length'] for shaft in shafts]
        met = [[] for _ in shafts]  # heights where braces meet each pillar
        placed = defaultdict(list)  # (from, to) -> heights where braces between them start
        lone = []  # long braces whose opposite one didn't fit: (from, to, height where it starts, distance)

        def diagonal(low, high, bottom, distance):
            """A brace rising from one pillar to another, or None if it misses either, hits the model or doubles one up."""
            if not (lows[low] - 1e-6 <= bottom <= highs[low] + 1e-6
                    and lows[high] - 1e-6 <= bottom + distance <= highs[high] + 1e-6):
                return None
            if any(abs(bottom - other) < distance / 2 for other in placed[low, high]):
                return None
            brace = _Member(shafts[low].start, shafts[high].start, bottom, bottom + distance, contact=False)
            return brace if self.clear(brace) else None

        def half(low, high, bottom, distance):
            """The lower half of a diagonal that doesn't fit whole, up to where it meets the opposite one, or None."""
            if (not lows[low] - 1e-6 <= bottom <= highs[low] + 1e-6
                    or any(abs(bottom - other) < distance / 2 for other in placed[low, high])):
                return None
            middle = tuple((a + b) / 2 for a, b in zip(shafts[low].start, shafts[high].start))
            brace = _Member(shafts[low].start, middle, bottom, bottom + distance / 2, contact=False)
            return brace if self.clear(brace) else None

        def shorten(index, near, start, stop):
            """Add a brace that splits a bare stretch: as high as it fits within the limit, or else as low as it can."""
            floor, top = start + cfg['pillar_diameter'], min(stop - cfg['pillar_diameter'], highs[index])
            best = start + limit
            steps = math.ceil((stop - start) / _BRACE_STEP_MM)
            heights = [best + step * _BRACE_STEP_MM for step in (*range(0, -steps, -1), *range(1, steps))]
            heights = [height for height in heights if floor <= height <= top]
            for distance, other in near:
                for height in heights:
                    _check(self.cancelled)
                    for low, high, bottom in ((other, index, height - distance), (index, other, height)):
                        brace = diagonal(low, high, bottom, distance)
                        if not brace:
                            continue
                        found = [(low, high, brace)]
                        if distance > limit:  # far apart: a cross
                            opposite = diagonal(high, low, bottom, distance)
                            if opposite:
                                found.append((high, low, opposite))
                            else:
                                lone.append((low, high, bottom, distance))
                        for one, two, member in found:
                            self.members.append(member)
                            placed[one, two].append(member.bottom)
                            met[one].append(member.bottom)
                            met[two].append(member.top)
                        return True
            return False

        for index in sorted(range(len(shafts)), key=lambda index: shafts[index].bottom - shafts[index].top):
            near = []
            for other, shaft in enumerate(shafts):
                distance = math.dist(shafts[index].start, shaft.start)
                if other != index and cfg['pillar_diameter'] <= distance <= longest:
                    # neighbours too short for a whole diagonal between the two feet and their own top come last
                    short = max(lows[index], lows[other]) + distance > highs[other]
                    near.append((short, distance, other))
            near = [item[1:] for item in sorted(near)]
            done = lows[index]  # everything below this is braced, or can't be
            while near:
                points = [lows[index], *sorted(met[index]), shafts[index].top]
                bare = next((pair for pair in zip(points, points[1:])
                             if pair[0] >= done - 1e-6 and pair[1] - pair[0] > limit + 1e-6), None)
                if bare is None:
                    break
                if not shorten(index, near, *bare):
                    done = bare[1]
        # last, so they don't change where whole braces go: only where nothing between the two pillars crosses a long one
        for low, high, bottom, distance in lone:
            brace = half(high, low, bottom, distance)
            if brace:
                self.members.append(brace)
                placed[high, low].append(bottom)

    def sections(self):
        cfg = self.settings
        shaft = cfg['pillar_diameter'] / 2
        tip = cfg['tip_diameter'] / 2
        base = max(shaft, cfg['foot_diameter'] / 2)
        if self.envelope is None or not self.members:
            return {}
        starts = defaultdict(list)
        ends = defaultdict(list)
        for number, member in enumerate(self.members):
            indices = self.indices(member)
            starts[indices.start].append(number)
            ends[indices.stop].append(number)
        active = {}
        result = {}
        for index, z in enumerate(self.zs):
            _check(self.cancelled)
            for number in ends[index]:
                active.pop(number, None)
            for number in starts[index]:
                active[number] = self.members[number]
            if not active:
                continue
            layer_top = self.tops[index]
            layer_bottom = self.layers[index].bottom
            discs = []
            landings = []
            tips = []
            for number, member in enumerate(active.values()):
                if number % 128 == 0:
                    _check(self.cancelled)
                touching = self.touching(member, index)
                if member.thin:
                    # mini pillar: straight column; touches the model only at its two ends
                    on_model = touching or (member.land and z < member.bottom + member.land)
                    (tips if on_model else discs).append(Point(member.center(z)).buffer(member.thin, quad_segs=8))
                    continue
                radius = shaft
                if member.foot and z < member.bottom + _FOOT_MM:
                    radius += (base - shaft) * (1.0 - max(0.0, z - member.bottom) / _FOOT_MM)
                if member.contact and member.neck > 0:
                    # measured at the layer's top, so the top layer of a tip is exactly the tip diameter
                    below = member.top - min(layer_top, member.top)
                    if below < member.neck:
                        radius = min(radius, tip + (shaft - tip) * below / member.neck)
                if member.wide:
                    radius = min(radius, member.wide)
                if member.land and z < member.bottom + member.land:
                    # taper onto the model, measured at the layer's bottom so the first layer is the tip diameter
                    radius = min(radius, tip + (shaft - tip) * max(0.0, layer_bottom - member.bottom) / member.land)
                    if radius > 0:
                        landings.append(Point(member.center(z)).buffer(radius, quad_segs=8))
                    continue
                if touching:
                    tips.append(Point(member.center(z)).buffer(radius, quad_segs=8))
                    continue
                discs.append(Point(member.center(z)).buffer(radius, quad_segs=8))
            added = shapely.union_all(discs).difference(self.keepout(index))
            if tips:
                solid = self.layers[index].solid
                tip_shape = shapely.union_all(tips)
                if not solid.is_empty:
                    tip_shape = tip_shape.difference(solid)
                added = shapely.union_all([added, tip_shape])
            if landings:
                added = shapely.union_all([added, *landings])
            if not added.is_empty:
                result[index] = added
        brim = self.foot_brim()
        if brim is not None:
            result[0] = shapely.union_all([result[0], brim]) if 0 in result else brim
        return result

    def foot_brim(self):
        """Single-layer brim on the first layer around every pillar foot on the bed, or None."""
        cfg = self.settings
        if cfg['foot_brim_width'] <= 0 or self.envelope is None:
            return None
        feet = [member for member in self.members if member.foot and member.bottom <= self.ground + 1e-9]
        if not feet:
            return None
        radius = max(cfg['pillar_diameter'], cfg['foot_diameter']) / 2 + cfg['foot_brim_width']
        rings = shapely.union_all([Point(member.center(self.zs[0])).buffer(radius, quad_segs=16) for member in feet])
        # fill gaps between neighbouring brims narrower than the brim width, so no thin slivers print
        gap = cfg['foot_brim_width'] / 2
        rings = rings.buffer(gap, quad_segs=16).buffer(-gap, quad_segs=16)
        brim = rings.difference(self.keepout(0))
        return None if brim.is_empty else brim


def _printed_from(layers, index, xy, settings):
    """The layer where the model above a contact first prints: an edge can start too thin for that.

    Orca prints an edge from about half a nozzle wide. It has to reach the contact's spot, give or take a
    quarter of the tip's radius.
    """
    width = settings.get('nozzle_diameter', 0) / 2
    if width <= 0:
        return index
    spot = Point(xy)
    around = spot.buffer(settings['tip_diameter'] + 4 * width, quad_segs=2)
    for higher in range(index, len(layers)):
        if layers[higher].bottom - layers[index].bottom > settings['tip_length']:
            break
        wide = layers[higher].solid.intersection(around).buffer(-width / 2).buffer(width / 2)
        if wide.distance(spot) <= settings['tip_diameter'] / 8:  # never true if nothing is left
            return higher
    return index


def _plan(layers, settings, threshold, plate_only, cancelled):
    """Leave out specks, route every contact, highest first, steady the parts that get too tall, merge pillars, then brace."""
    settings = dict(settings, overhang_tangent=_overhang_tangent(threshold))
    layers, specks, thin = _without_specks(layers, settings, threshold, cancelled)
    routes = _Routes(layers, settings, cancelled)
    routes.specks, routes.thin = specks, thin
    contacts, islands, large = _sample(layers, settings, threshold, cancelled)
    routes.large = [layers[index].bottom for index in large]
    lifted = [(_printed_from(layers, index, xy, settings), index, xy) for index, xy in contacts]
    for index, start, xy in sorted(lifted, key=lambda item: -item[0]):
        _check(cancelled)
        routes.route(index, xy, plate_only, island=(start, xy) in islands,
                     lift=layers[index].bottom - layers[start].bottom)
    _steady(routes, plate_only)
    _merge(routes)
    routes.brace()
    return routes


def _merge(routes):
    """Remove bed pillars whose contacts other bed pillars can hold, if that leaves less support to print.

    Contacts are routed one at a time, so an early pillar can end up beside a later one that could have done
    its job. The biggest saving goes first, until nothing more is saved. Pillars that stay don't move.
    """
    cfg = routes.settings
    limit = cfg['max_branch_length']
    pillars = [pillar for pillar in routes.pillars if pillar.member.foot]
    if limit <= 0 or len(pillars) < 2:
        return
    roots = [pillar.member.start for pillar in pillars]
    tops = [pillar.member.top - pillar.member.neck for pillar in pillars]  # grows if a branch joins higher up
    contacts = []  # the pillar or branch under each contact
    held = []  # pillar -> {contact: (length, height it leaves the pillar, member)}
    for pillar in pillars:
        shaft, ways = pillar.member, {}
        if shaft.contact or shaft.tip:
            ways[len(contacts)] = 0.0, 0.0, shaft
            contacts.append(shaft)
        for branch in pillar.branches:
            rise = branch.top - branch.neck - branch.bottom
            ways[len(contacts)] = math.hypot(math.dist(branch.start, branch.end), rise), branch.bottom, branch
            contacts.append(branch)
        held.append(ways)
    ceilings, reached, near = {}, {}, {}

    def ceiling(host):
        """How high branches can leave a pillar: up to the contact on its top, or else to the model above it."""
        if host not in ceilings:
            shaft = pillars[host].member
            ceilings[host] = tops[host]
            if not shaft.contact and not shaft.tip:
                blocked = (routes.layers[index].bottom for index in range(len(routes.layers))
                           if shapely.intersects_xy(routes.keepout(index), *roots[host]))
                ceilings[host] = max(tops[host], next(blocked, routes.tops[-1]))
        return ceilings[host]

    def reach(host, number):
        """The shortest branch from a pillar to a contact, as in `held`, or None."""
        if (host, number) not in reached:
            _check(routes.cancelled)
            best, member = None, contacts[number]
            for tip in (member.tip.turns or (member.tip,)) if member.tip else (None,):
                end, height = tip.start if tip else member.end, member.top - member.neck
                distance = math.dist(roots[host], end)
                join = min(height - distance, ceiling(host))
                length = math.hypot(distance, height - join)
                if join <= routes.ground or length > limit or best and length >= best[0]:
                    continue
                branch = replace(member, start=roots[host], end=end, bottom=join, foot=False, tip=tip)
                if routes.clear(branch) and (tip is None or tip is member.tip or routes.clear(tip)):
                    best = length, join, branch
            reached[host, number] = best
        return reached[host, number]

    def around(number):
        """Pillars that might reach a contact, nearest first."""
        if number not in near:
            member = contacts[number]
            ends = [tip.start for tip in member.tip.turns] if member.tip and member.tip.turns else [member.end]
            spans = ((min(math.dist(root, end) for end in ends), host) for host, root in enumerate(roots))
            near[number] = [host for span, host in sorted(spans) if span <= limit]
        return near[number]

    def share_out(gone, first):
        """Give a pillar's contacts to `first` where it can take them, else to the nearest that can.

        Returns the length of support saved and (pillar, contact) pairs, or None if one has nowhere to go.
        """
        added, heights, given = defaultdict(int), {}, []
        saved = tops[gone] - routes.ground
        for number, (length, _, _) in held[gone].items():
            for host in (first, *around(number)):
                if host == gone or not held[host] or len(held[host]) + added[host] >= cfg['max_tips_per_pillar']:
                    continue
                way = reach(host, number)
                if way:
                    break
            else:
                return None
            added[host] += 1
            given.append((host, number))
            height = heights.get(host, tops[host])
            heights[host] = max(height, way[1])
            saved += length - way[0] - (heights[host] - height)
        return saved, given

    merged = False
    while True:
        best = 1e-6, None, None
        for gone, ways in enumerate(held):
            _check(routes.cancelled)
            for first in sorted({host for number in ways for host in around(number)} - {gone}):
                result = share_out(gone, first)
                if result and result[0] > best[0]:
                    best = result[0], gone, result[1]
        _, gone, given = best
        if gone is None:
            break
        merged = True
        for host, number in given:
            held[host][number] = reach(host, number)
            tops[host] = max(tops[host], reach(host, number)[1])
        held[gone] = {}
    if not merged:
        return

    old = {id(member) for pillar in pillars for member in (pillar.member, *pillar.branches)}
    old |= {id(member.tip) for member in contacts if member.tip}
    routes.members = [member for member in routes.members if id(member) not in old]
    for pillar, ways, top in zip(pillars, held, tops):
        shaft = pillar.member
        shaft.top = top + shaft.neck
        pillar.tips = len(ways)
        pillar.branches = [member for _, _, member in ways.values() if member is not shaft]
        if ways:
            routes.members.append(shaft)
            routes.members += pillar.branches
            routes.members += [member.tip for _, _, member in ways.values() if member.tip]
    routes.pillars = [pillar for pillar in routes.pillars if pillar.tips]


@dataclass
class _Track:
    """One connected piece of the slice, followed up the layers."""
    shape: object
    hull: object  # convex hull of its holds seen from above, out to the edges of the tips; None if nothing holds it
    held: float  # height of its last hold
    pins: bool = False  # stands only on contacts: started in mid-air and hasn't joined the model
    side: tuple = None  # where its last contact to steady it touches
    reported: bool = False  # already counted as too tall


def _follow(layers, cancelled):
    """Pieces of every layer, the pieces each one stands on in the layer below, and how high each one goes on.

    A piece goes on until it ends, or joins a larger one.
    """
    parts, below, above = [], [], []
    for layer in layers:
        _check(cancelled)
        current = [part for part in _parts(layer.solid, 'Polygon') if part.area >= _MIN_PART_AREA]
        links = [[] for _ in current]
        children = [[] for _ in (parts[-1] if parts else ())]
        if current and children:
            found, previous = shapely.STRtree(parts[-1]).query(current, predicate='intersects')
            for i, j in zip(found.tolist(), previous.tolist()):
                links[i].append(j)
                children[j].append(i)
        if parts:
            above.append(children)
        parts.append(current)
        below.append(links)
    above.append([[] for _ in parts[-1]])
    ends = [[layer.top] * len(current) for layer, current in zip(layers, parts)]
    for index in range(len(layers) - 2, -1, -1):
        for i, children in enumerate(above[index]):
            mine = [child for child in children
                    if i == max(below[index + 1][child], key=lambda other: parts[index][other].area)]
            if mine:
                ends[index][i] = max(ends[index + 1][child] for child in mine)
    return parts, below, above, ends


def _base_widths(shapes):
    """Short side of the smallest rectangle around each shape."""
    corners = [shape.minimum_rotated_rectangle for shape in shapes]
    widths = []
    for shape in corners:
        if shape.geom_type != 'Polygon':
            widths.append(0.0)
            continue
        a, b, c = shape.exterior.coords[:3]
        widths.append(min(math.dist(a, b), math.dist(b, c)))
    return widths


def _widen(*shapes):
    """Convex hull of the given holds, ignoring None; None if there are none."""
    shapes = [shape for shape in shapes if shape is not None]
    return shapely.union_all(shapes).convex_hull if shapes else None


def _outline(part, step):
    """Spots along a piece's outline, with outward normals, and whether each is clear of the piece's corners."""
    # evenly spaced, so corners and fine detail in the outline don't get more spots
    count = max(8, math.ceil(part.exterior.length / step))
    points = np.array([part.exterior.interpolate(i / count, normalized=True).coords[0] for i in range(count)])
    before, after = points - np.roll(points, 1, axis=0), np.roll(points, -1, axis=0) - points
    along = before + after
    normals = np.column_stack([along[:, 1], -along[:, 0]]) / np.maximum(np.hypot(*along.T), 1e-9)[:, None]
    if not part.exterior.is_ccw:
        normals = -normals
    turn = np.abs(np.arctan2(before[:, 0] * after[:, 1] - before[:, 1] * after[:, 0], (before * after).sum(axis=1)))
    corner = turn > math.radians(45)
    plain = ~(corner | np.roll(corner, 1) | np.roll(corner, -1))
    return points, normals, plain if plain.any() else np.full(count, True)


def _steady_contacts(routes, index, part, track, left, plate_only):
    """Contacts on a piece that got too tall, where they widen its base most. Returns their holds, for its hull.

    One, or up to three if it stands only on contacts, one wouldn't last the height it has `left`, and more make the
    base clearly wider. Upright where the tip
    clears the model like any other contact, otherwise angled against the surface. With side contacts off, only
    spots under a surface that leans outward are used.
    """
    cfg = routes.settings
    tip, gap = cfg['tip_diameter'], cfg['xy_distance']
    if index < 1 or cfg['tip_length'] <= 0:
        return []
    points, normals, plain = _outline(part, max(0.2, part.exterior.length / 64))
    spots = shapely.points(points)

    def clear(depth):
        """Spots at least the xy distance from the model this far down: the surface leans outward above there."""
        solid = routes.layers[max(0, min(index - 1, bisect_right(routes.tops, routes.layers[index].bottom - depth)))].solid
        return np.full(len(points), True) if solid.is_empty else shapely.distance(solid, spots) >= max(gap, 1e-6)

    under = clear(cfg['tip_length'])
    flat = clear(tip / 2 * cfg['overhang_tangent'])
    usable = np.flatnonzero(plain if cfg['side_contacts'] else plain & under)
    if not len(usable):
        return []
    # an upright tip, or one under the surface, holds out to its edges; on a wall, only up to the wall
    marks = [Point(xy).buffer(tip / 2, quad_segs=4) if under[i] else Point(xy) for i, xy in enumerate(points)]

    def place(i):
        xy = tuple(points[i].tolist())
        if flat[i] and routes.attach(index, xy, plate_only, island=True):
            routes.accepted += 1
            routes.steadied += 1
        elif not routes.side(index, xy, tuple(normals[i].tolist()), plate_only):
            return False
        track.side = xy
        return True

    widths = dict(zip(usable.tolist(), _base_widths([_widen(track.hull, marks[i]) for i in usable])))
    if track.pins:
        some = usable[sorted(set(np.linspace(0, len(usable) - 1, min(12, len(usable))).round().astype(int).tolist()))]
        chosen, width = (), max(widths.values())
        for size in (2, 3):
            if width * cfg['height_to_base_ratio'] > left - _LEFT_ALONE_MM:
                break  # steady enough until it ends or joins a larger piece
            sets = [pick for pick in combinations(some.tolist(), size)
                    if all(math.dist(points[a], points[b]) >= tip for a, b in combinations(pick, 2))]
            wider = _base_widths([_widen(track.hull, *(marks[i] for i in pick)) for pick in sets])
            best = max(zip(wider, sets), default=(0.0, ()))
            if best[0] >= 1.1 * width:
                width, chosen = best
        placed = [marks[i] for i in chosen if place(i)]
        if placed:
            return placed
    center = np.array((track.hull or part).centroid.coords[0])
    last = center if track.side is None else np.array(track.side)
    order = sorted(widths, key=lambda i: (-round(widths[i] / 0.05), -math.dist(points[i], last)))
    first = points[order[0]] - center
    other = [i for i in order if (points[i] - center) @ first < 0]
    for i in dict.fromkeys(order[:_SIDE_CANDIDATES] + other[:_SIDE_CANDIDATES]):
        if place(i):
            return [marks[i]]
    return []


def _steady(routes, plate_only):
    """Add contacts to pieces that get too tall for what holds them.

    Follows each piece of the slice up the layers. It's held by its first-layer outline (on the bed), its
    cross-section where it starts as a new part (under half the size of the piece below, or split off beside a
    larger one), and every contact on it. When it rises the height to
    base ratio times the narrowest width of those holds above the last of them, it gets more at that height.
    """
    cfg = routes.settings
    ratio, tip = cfg['height_to_base_ratio'], cfg['tip_diameter']
    parts, below, above, ends = _follow(routes.layers, routes.cancelled)
    tracks = []
    for index, layer in enumerate(routes.layers):
        _check(routes.cancelled)
        z = layer.bottom
        current = []
        for i, part in enumerate(parts[index]):
            prev = below[index][i]
            siblings = above[index - 1][prev[0]] if len(prev) == 1 else ()
            if not prev:  # starts here: on the bed, or in mid-air
                track = _Track(part, part.convex_hull if index == 0 else None, z, pins=index > 0)
            elif len(prev) == 1 and (part.area < parts[index - 1][prev[0]].area / 2
                                     or part.area < max(parts[index][k].area for k in siblings)):
                track = _Track(part, part.convex_hull, z)  # a new part, like a post on a slab: held where it starts
            else:
                # a piece that nothing holds yet doesn't restart the height when it joins
                latest = max((tracks[j] for j in prev), key=lambda old: (old.hull is not None, old.held))
                hull = latest.hull if len(prev) == 1 else _widen(*(tracks[j].hull for j in prev))
                track = _Track(part, hull, latest.held, all(tracks[j].pins for j in prev), latest.side, any(tracks[j].reported for j in prev))
            spots = [xy for xy in routes.holds.get(index, ()) if part.distance(Point(xy)) <= tip]
            if spots:
                track.hull = _widen(track.hull, *(Point(xy).buffer(tip / 2, quad_segs=4) for xy in spots))
                track.held = z
            if z - track.held >= ratio * tip - 1e-9 and ends[index][i] - z >= _LEFT_ALONE_MM:
                width = max(tip, _base_widths([track.hull])[0] if track.hull is not None else 0.0)
                if z - track.held >= ratio * width - 1e-9:
                    routes.loose, pieces, lower = {}, {i}, index
                    while pieces and routes.tops[lower] > track.held + 1e-9:
                        routes.loose[lower] = [parts[lower][k] for k in pieces]
                        pieces = {j for k in pieces for j in below[lower][k]}
                        lower -= 1
                    marks = _steady_contacts(routes, index, part, track, ends[index][i] - z, plate_only)
                    routes.loose = {}
                    if marks:
                        track.hull, track.held = _widen(track.hull, *marks), z
                    elif cfg['side_contacts'] and cfg['tip_length'] > 0:
                        routes.missed(index)
                        track.held = z  # so a piece that can't be reached isn't retried every layer
                    elif not track.reported:  # tried again on the next layer: it may lean outward higher up
                        track.reported = True
                        routes.too_tall.append(z)
            current.append(track)
        tracks = current


def _read_solid(layer, unit):
    shapes = []
    for island in layer.lslices():
        shell = island.contour.as_array() * unit
        holes = [hole.as_array() * unit for hole in island.holes]
        shape = Polygon(shell, holes)
        shapes.extend(_parts(shape if shape.is_valid else shapely.make_valid(shape), 'Polygon'))
    return shapely.union_all(shapes)


def _leave_out(layer, shapes, unit):
    """Take specks out of one of Orca's layers."""
    specks = shapely.union_all(shapes)
    changed = False
    for region in layer.regions():
        surfaces = region.slices.surfaces
        kept = []
        for surface in surfaces:
            shape = Polygon(surface.expolygon.contour.as_array() * unit)
            shape = shape if shape.is_valid else shapely.make_valid(shape)
            if shape.intersection(specks).area <= shape.area / 2:
                kept.append(surface)
        if len(kept) < len(surfaces):
            region.slices.set(kept)
            changed = True
    if changed:
        layer.make_slices()


def _host_islands(shape, unit):
    def ring(coords):
        return np.rint(np.asarray(coords)[:-1] / unit).astype(np.int64)

    return [orca.host.ExPolygon(ring(part.exterior.coords), [ring(hole.coords) for hole in part.interiors])
            for part in _parts(shapely.set_precision(shape, unit), 'Polygon')]


def _nozzle(ctx):
    """Diameter of the (first) nozzle in mm, or 0 if Orca doesn't say."""
    found = re.search(r'\d+(\.\d+)?', str(ctx.config_value('nozzle_diameter')))
    return float(found.group()) if found else 0.0


def _flag(value):
    return str(value).strip().lower() in ('true', '1')


class ResinPinSupports(orca.slicing.SlicingPipelineCapabilityBase):
    def __init__(self):
        super().__init__()
        self._warnings = []

    def get_name(self):
        return 'Resin Style Supports'

    def get_default_config(self):
        return _DEFAULTS.copy()

    def has_config_ui(self):
        return True

    def get_config_ui(self):
        return _config_html()

    def on_lifecycle_event(self, event, ctx):
        if event == orca.LifecycleEvent.SliceStarted:
            self._warnings.clear()
        elif event == orca.LifecycleEvent.SlicingJobComplete:
            warnings, self._warnings = self._warnings, []
            if warnings and ctx.code == orca.LifecycleEvtCode.Ok:
                ui = orca.host.ui
                ui.push_notification(ui.NotificationLevel.WarningNotificationLevel, '\n'.join(warnings))

    def execute(self, ctx):
        if ctx.step != orca.slicing.Step.posSlice or ctx.object is None:
            return orca.ExecutionResult.success()
        try:
            return self._slice(ctx, _settings(self.get_config()))
        except _Cancelled:
            return orca.ExecutionResult.skipped('Pin generation cancelled')
        except ValueError as error:
            return orca.ExecutionResult.failure(orca.PluginResult.FatalError, f'Resin Style Supports: {error}')

    def _slice(self, ctx, settings):
        obj = ctx.object
        _check(ctx.cancelled)
        if _flag(obj.config_value('enable_support')):
            raise ValueError('Turn off native Enable support to avoid generating two sets of supports.')
        model = obj.model_object()
        if model.is_fdm_support_painted() or any(volume.is_support_modifier() for volume in model.volumes()):
            raise ValueError('This plugin cannot apply painted support masks or enforcer/blocker volumes. '
                             'Remove them or use native supports for this object.')
        host_layers = obj.layers()
        if len(host_layers) < 2:
            return orca.ExecutionResult.success()
        if abs(host_layers[0].print_z - host_layers[0].height) > 1e-5:
            raise ValueError('This plugin needs an object layer on the bed; rafts and elevated objects are unsupported.')
        unit = orca.slicing.unscale(1)
        layers = []
        for layer in host_layers:
            _check(ctx.cancelled)
            layers.append(_Slice(layer.print_z - layer.height, layer.print_z, _read_solid(layer, unit)))
        settings['nozzle_diameter'] = _nozzle(ctx)
        routes = _plan(layers, settings, settings['threshold_angle'], settings['on_build_plate_only'], ctx.cancelled)
        notes = []
        if routes.rejected:
            notes.append(f'{routes.rejected} of {routes.accepted + routes.rejected} contacts could not be routed '
                         f'(lowest at Z {routes.lowest_missed_z:.2f} mm). '
                         f'{"The other pins were made" if routes.accepted else "No pins were made"}; '
                         'inspect these areas in Preview before printing.')
        if routes.large:
            notes.append(f'{len(routes.large)} large flat {"area is" if len(routes.large) == 1 else "areas are"} hard to '
                         f'hold with pins (lowest at Z {min(routes.large):.2f} mm). Tilting the model helps most.')
        if routes.too_tall:
            notes.append(f'{len(routes.too_tall)} {"part gets" if len(routes.too_tall) == 1 else "parts get"} too tall for '
                         f'what holds them, with no underside to support (lowest at Z {min(routes.too_tall):.2f} mm). '
                         + ('Side contacts can hold them.' if settings['tip_length'] > 0 else
                            'Side contacts can hold them, but need a tip length above 0.'))
        if routes.thin:
            notes.append(f'{len(routes.thin)} thin {"part hangs" if len(routes.thin) == 1 else "parts hang"} in mid-air and '
                         f'may not print (lowest at Z {min(routes.thin):.2f} mm).')
        warning = f'Resin Style Supports: {" ".join(notes)}' if notes else ''
        if warning:
            self._warnings.append(warning)
        sections = routes.sections()
        left_out = ''
        if routes.specks:
            count = sum(len(shapes) for shapes in routes.specks.values())
            left_out = f'. Left out {count} {"speck" if count == 1 else "specks"}'
        if not sections:
            if routes.accepted:
                raise ValueError('Contacts were routed, but no printable pin contours remain.')
            if left_out:
                for index, shapes in routes.specks.items():
                    _leave_out(host_layers[index], shapes, unit)
            summary = f'{"No pins made" if warning else "No pin supports required"}{left_out}'
            return orca.ExecutionResult.success(f'{summary}. {warning}' if warning else summary)
        region_index = next((index for layer in host_layers for index, region in enumerate(layer.regions())
                             if not region.slices.empty()), None)
        pending = []
        for index, shape in sections.items():
            _check(ctx.cancelled)
            layer = host_layers[index]
            regions = layer.regions()
            if region_index is None or region_index >= len(regions):
                raise ValueError('No consistent print region for the pin material.')
            islands = _host_islands(shape, unit)
            if islands:
                pending.append((layer, regions[region_index], islands))
        _check(ctx.cancelled)
        if not pending:
            raise ValueError('No printable pin contours remain at the slicer coordinate precision.')
        for index, shapes in routes.specks.items():
            _leave_out(host_layers[index], shapes, unit)
        for layer, region, islands in pending:
            region.slices.append(islands, orca.host.SurfaceType.stInternal)
            layer.make_slices()
        summary = f'{routes.accepted} contacts, {len(routes.pillars)} pillars, {len(pending)} layers with pins'
        if routes.steadied or routes.sides:
            summary += f' ({routes.steadied} upright and {routes.sides} angled to steady tall parts)'
        summary += left_out
        if warning:
            summary += f'. {warning}'
        return orca.ExecutionResult.success(summary)


@orca.plugin
class ResinPinPackage(orca.base):
    def register_capabilities(self):
        orca.register_capability(ResinPinSupports)
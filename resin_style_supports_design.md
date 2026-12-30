# Resin Style Supports: design

How the plugin works. Design changes go here first, then into the code.

## Goals

* **Settings mean what they say.** Distances are in millimetres and mean the same at every layer height and nozzle size. Each describes a physical limit, like how far an overhang may reach before it sags.

* **Few settings.** Add one only when no existing setting can do the job.

* **Contacts where they're needed.** Support what would sag or rock, wherever that is.

* **Nothing where it isn't.** A small bump next to the wall it grows from is held by that wall and gets no contact.

* **Easy removal.** Pins touch the model only at narrow tips that snap off.

## Terms

* **Contact:** a point on the model that gets supported, usually on an underside.

* **Tip:** the tapered top of a support, narrowing from the pillar diameter to the tip diameter where it touches the model.

* **Pillar:** the main vertical support, with a flared **foot** on the bed or a tapered **landing** on the model.

* **Branch:** an angled member from a contact to a nearby pillar or down to the bed.

* **Brace:** a diagonal between two pillars.

* **Mini pillar:** a short, straight column from the model to the model, with no taper or branches.

* **Side contact:** an angled tip pressed against the side of a tall, thin part.

* **Island:** a piece of a layer that starts in mid-air, with nothing below it.

* **Speck:** a small piece that starts in mid-air and joins the model within a few layers.

* **Overhang region:** one connected overhang, followed up through all the layers it spans.

* **Hold:** something that keeps part of an overhang from sagging: the model it grows from, or a contact.

* **Strand:** a printed line that runs straight from one hold to the next, close enough to bridge.

## Settings

Grouped as in the config dialog. Defaults in parentheses. They come from minis that printed well with a 0.2 nozzle at 0.04 mm layers. The tip diameter is the only one tied to the nozzle: about twice its width.

### Contacts

* **Threshold angle** (30°): Surfaces flatter than this, measured from horizontal, are overhangs.

* **Maximum overhang distance** (1.5 mm): How far a spot of an overhang may be from its nearest hold or strand before it needs a contact.

* **Maximum bridge distance** (3.0 mm): The longest strand: how far apart two holds may be and still hold a line printed straight from one to the other.

* **Tip diameter** (0.4 mm): Where a pin touches the model. Can't be larger than the pillar diameter. About two nozzle widths; narrower than one extrusion width may not print. Also sets how closely contacts follow a curved edge on a [flat bottom](#flat-areas), how tall a part can stand on one contact, the width of [mini pillars](#shapes) and the largest [speck](#specks) left out of the print.

* **Tip length** (1.0 mm): Measured along the tip, so a leaned tip is as long as a vertical one. 0 turns the taper off, and with it leaned tips and side contacts.

* **Vertical contact gap** (1 layer): Empty layers between a tip and the model above it. 0 means tips touch the model; 1 snaps off cleanly on minis.

### Pillars

* **Pillar diameter** (1.2 mm): Diameter of pillars, branches and braces.

* **Foot diameter** (8.0 mm): The flared foot on bed pillars. It narrows to the pillar diameter over a fixed 1 mm of height. At or below the pillar diameter there's no flare.

* **Foot brim width** (3.0 mm): A one-layer brim around every bed foot. 0 means no brim.

* **Maximum brace length** (15.0 mm): The farthest apart two pillars can be, center to center, and still get braced. Half of it is the longest stretch of pillar left without a brace, wherever a neighbour can reach, and the distance beyond which braces are crosses. Separate from the branch length, so short branches don't leave a tall pillar standing alone. 0 means no bracing.

* **Support/object xy distance** (0.3 mm): Horizontal gap between the model and every pin, except at the top of a contact and in a landing.

* **On build plate only** (off): When on, nothing stands on the model: no pillars and no mini pillars.

* **Maximum mini pillar length** (4.0 mm): Model-to-model supports this short or shorter print as mini pillars. 0 means they're always normal pillars.

### Branches

* **Maximum branch length** (10.0 mm): Longest branch, measured along its slope, so a 10 mm branch at 45° reaches about 7 mm sideways. 0 means vertical pillars only.

* **Maximum tips per pillar** (12): Most contacts one pillar can carry, counting its own.

### Stability

* **Height to base ratio** (2): How tall a part may stand over its holds, as a multiple of their narrowest width, before it needs more contacts. Higher means fewer. At 2, a part on one 0.4 mm tip is steady to 0.8 mm.

* **Side contacts** (on): Lets the plugin hold a too-tall part by its walls, not only under surfaces that lean outward. They fuse to the wall and can leave marks on visible surfaces.

### Where settings live

Every value lives in the plugin's own config, using Orca's names where Orca has one. Orca greys out its support settings while Enable support is off, and the plugin needs it off. The only other Orca setting it reads is the nozzle diameter, for [edges too thin to print](#edges-too-thin-to-print). The slice stops if Enable support is on, if the object is on a raft, or if it has painted supports, support blockers or support enforcers.

Changing a setting's meaning or units needs a new config key, so old saved values can't be misread. Unknown keys are ignored.

## Sagging

The question for each spot of an overhang: is anything holding it? If not, it gets a contact, however small the overhang is.

### Specks

Where a surface curves down to a point or an edge, the slice often starts with a tiny loose piece beside the model that joins it on the next layer. By the slice it's an island, but there's nothing worth supporting: it's in mid-air for a single layer. So before anything else, every piece that starts in mid-air is followed up the layers until it joins the model:

1. **A speck is left out of the print.** It joins within half a tip diameter of height, and on no layer is it larger than 80% of a tip's area (0.1 mm² for a 0.4 mm tip). The height is measured from its first layer that prints (see [edges too thin to print](#edges-too-thin-to-print)), and joining on the next layer always counts, however thick the layers are. A contact for something this small can cost a whole pillar. The layer where it joins is then an ordinary overhang: if that reaches too far, the maximum overhang distance gives it contacts.
2. **Anything larger, or loose for longer,** is an island and gets supported.
3. **A thin part** is an island that's still no wider than the tip diameter when it joins, more than half a tip diameter up: a tassel, or a dagger pointing down. It's supported, but it may not print, so the slice reports how many there are and the lowest one. Width is the smallest circle around the part of it that prints.

Any contact with the model counts as joining it, however slight, and even if the piece separates again higher up. Pieces with model under them, like the top of a spike, are never left out.

### Finding overhangs

1. **Patches.** On each layer, the parts that overhang the layer below by more than the threshold angle allows. Slivers under 0.001 mm² are slicing noise.
2. **Regions.** Patches touching across neighbouring layers are grouped into a region and judged as a whole, seen from above. Each region has its own holds, so stacked features (an arm over a skirt) don't affect each other.
3. **Islands.** A patch is an island if it has nothing below it and is more than one overhang reach from the layer below. Closer than that, it prints off the wall beside it.

### What holds a spot

A spot is held if it's within the maximum overhang distance of a hold or a strand, on the same layer or above it.

* **Holds** are the contacts already in the region, and the model just below its lowest layer. An island has no model holding it.

* **Holds only reach up.** A contact holds what prints after it, so on a slope it holds only the part above it. On a flat underside it reaches all round.

* **Strands** join two holds on the same layer, no more than the maximum bridge distance apart, where a printed line runs straight from one to the other. A line that turns or curves on the way isn't a bridge. Two kinds of line do run straight:

  * **Across a gap between two parts of the model,** like the posts under a bridge. Contacts along the way split it into shorter strands.

  * **Along an edge,** because the outer loop follows it. The holds can be two contacts, or a contact and the model. A strand may stray by no more than one tip diameter from the line the contacts sit on, half a tip in from the edge, so a gentle curve still counts and a corner needs a contact of its own. In a narrow strip, like the bottom of a round rod or ring, every line follows the edge.

  The model counts as being on the region's lowest layer. Heights within 0.1 mm count as the same layer.

* **The middle of a flat area can't be held.** The loops there turn in mid-air and a pin only touches one or two of them. So flat areas get contacts along their edges, and in the middle only where they're [large](#flat-areas), or where the middle is a bridge between two parts of the model.

* **Slopes only bridge sideways.** Each layer of a slope adds a narrow strip that runs across it. Contacts at the same height can have strands between them, but nothing bridges up the slope.

### Placing contacts

1. **Islands first.** Every island gets a contact at its lowest point, or around its edge if it has a [flat bottom](#flat-areas).
2. **Then flat overhangs,** along their [edges](#flat-areas).
3. **Then the least held spot.** Take the spot farthest from every hold and strand, but no farther than the maximum bridge distance if there is one, so its contact can bridge back if it's on an edge. Its contact goes at the lowest unheld point within the maximum overhang distance of that spot; of equally low points, the one nearest the spot. Repeat until every spot is held.
4. **Half a tip in from edges.** A contact on an edge moves in until its whole tip is under the part. It moves along its own layer, so on a slope it only moves sideways. If the part is too narrow for the whole tip, the contact goes in the middle. It still counts as holding everything it held from the edge.
5. **At least one tip diameter apart,** in 3D. A contact that would land closer to another is dropped.

This puts contacts:

* down the middle of a round rod or ring, where it's lowest;

* under both edges of a flat bar wider than the overhang distance;

* at the corners of a flat edge that reaches out, including where it leaves the wall;

* in rows up a slope, one overhang distance apart, with the bridge distance setting the spacing along each row.

An island that rises too steeply to count as overhang (a boot, a sword tip) won't sag, so its lowest contact is all it gets here. Whether it needs more to stand steady is covered in [Steady parts](#steady-parts).

### Edges too thin to print

A gently sloped edge can start paper thin, and Orca only prints it once it's about half a nozzle wide. A tip placed under the thin part would stop short of the first plastic above it. So each contact moves up, in the same spot, to the first layer where the model above it is at least that wide. If that doesn't happen within one tip length, it stays where it was.

### Flat areas

A flat area is a piece of one layer's overhang wider than two tip diameters. It gets contacts along its edge, and none in the middle unless it's large.

**Flat bottoms.** An island's lowest layer has nothing beside it to stick to. With one contact in the middle, only the innermost loop touches it, and every loop outside that prints in mid-air. So its edge gets contacts:

1. **Narrow bottoms** (nowhere wider than two tip diameters, however long) keep contacts down the middle. That covers points, round rods and rounded edges.
2. **Wider bottoms** get contacts around the edge, spaced along it by two limits:

   * neighbours are no more than the maximum bridge distance apart, in a straight line;

   * the edge between them strays no more than one tip diameter from that line. Filament in mid-air pulls straight, so on a curve it cuts the corner between contacts.

   Start at the sharpest corner, use the fewest contacts that fit (at least three), and even them out. Then move each one half a tip in.

**Flat overhangs.** Where a flat area grows from the model, only the edge that reaches more than the maximum overhang distance from the wall needs contacts:

1. **Straight from model to model** is a bridge: contacts only split it into strands no longer than the maximum bridge distance.
2. **Any other edge** gets a contact at each end, where it leaves the wall, and at each corner. The outer loop curves where it leaves the wall, so it can't bridge from the wall itself. The end contacts sit as close to the wall as the xy distance allows. If the edge runs on along the wall, the end is where it comes back within the overhang distance.
3. **Between those,** more contacts, evenly spaced, by the same two limits as a flat bottom.
4. **An edge that goes all the way round,** like a cap on a stem, is spaced like a flat bottom.

**Outer walls have to print first.** The contacts only touch the outer loops, which then hold the ones inside. That's Orca's outer/inner wall order, set in the print profile; with inner walls first, the middle prints in mid-air. Extra perimeters on overhangs has to be off too, because Orca prints those before the walls, whatever the order.

![Flat bottoms](docs/placement/flat_bottoms.svg)

**Large flat areas are a known limit.** That's any flat underside wider than the maximum bridge distance in both directions, floating or not. They get contacts in the middle too, so that every spot is within half the maximum bridge distance of a contact, the model or a strand, and no gap across the area is longer than the bridge distance. That limits how far the middle can sag, but doesn't hold it: most of its lines still miss the tips, and holding them all would take a solid layer under the part, which pins can't give. So this is a best effort, and the slice reports how many there are and the lowest one. Better options: tilt the model so the flat becomes a slope, sit the flat on the bed, or use Orca's own supports.

### Expected placement

What the rules should give at 1 mm overhang and 3 mm bridge distance (the overhang default is 1.5 mm). Contacts are placed by hand, not taken from the plugin. Grey is the model, lines are strands, green is held, tan is the middle of a flat area, and red would be unheld. The flat cap and floating disc are large flat areas, so theirs are a best effort. All diagrams are drawn by `docs/placement/draw_expected.py`.

![Bridge, 2 mm span](docs/placement/bridge_2mm.svg)
![Bridge, 4 mm span](docs/placement/bridge_4mm.svg)
![Bridge, 8 mm span](docs/placement/bridge_8mm.svg)
![Thin edge reaching out](docs/placement/thin_fin.svg)
![Wedge at 20°](docs/placement/wedge_20.svg)
![Rod lying flat](docs/placement/rod_flat.svg)
![Rod at 30°](docs/placement/rod_30.svg)
![Ring lying flat](docs/placement/torus_flat.svg)
![Flat cap on a stem](docs/placement/mushroom.svg)
![Floating disc](docs/placement/floating_disc.svg)

## Steady parts

Some parts won't sag but still need support: a boot standing on one contact, a staff, the edge of a cape. As the part gets taller the nozzle pushes it around, and it rings, blobs or breaks free. What matters is how far it rises above its holds against how wide they are, seen from above, in their narrowest direction.

When a part gets too tall for its holds, it gets more contacts at that height, on the spots that steady it best. Then it's measured again from there. This runs once, from the bottom up, after the sag contacts are routed.

### The test

1. **Follow each part up the layers.** Each connected piece of a layer (ignoring pieces under 0.01 mm²) is linked to the pieces it overlaps on the layer below. Pieces that merge combine their holds and are measured from the most recent of their last holds; a piece nothing holds yet doesn't count. A new part starts fresh (see the next rule). A **loose part** started in mid-air, so it stands only on contacts.
2. **What holds a part:** every contact on it, its outline on the bed, and its cross-section where it starts as a new part. A piece starts as a new part when it's less than half the size of the piece below it, like a post on a slab, or when it splits off beside a larger one. The largest piece of a split carries on as the old part, unless it's under half the size too.
3. **Too tall.** The base width is the short side of the smallest rectangle around all the holds, seen from above and measured to the outer edges of the tips, and never less than one tip diameter. An angled contact on a wall counts to the wall; under a surface that leans outward it counts to the edge of its tip, like an upright one. The height is measured from the last hold. A part is too tall when its height reaches the ratio times the base width.
4. **Near the top.** With less than 1 mm left before the part ends or joins a larger one, it's left alone: a support there comes too late to help.

### Where the contact goes

1. **One contact,** on the part's outline where it widens the base most. Where several spots do that equally, the one farthest from the last one, so they alternate sides and move along a long part. It stays clear of corners.
2. **Up to three on a loose part,** at least one tip diameter apart, if one wouldn't keep it steady until it ends or joins a larger part, and more make the base at least 10% wider. A part that grows out of the model already has the model to lean on, so it gets one.
3. **With side contacts off,** only spots under a surface that leans outward count: at least the xy distance over one tip length. If there are none, later layers are tried. The slice reports how many parts got too tall with nothing to hold them, and the lowest height where it happened.
4. **Never standing on the part itself** above its last hold: that stretch moves with the contact, so it can't hold it. Neither can a branch from a pillar that stands there.
5. **If it's blocked,** the next best spots are tried: 6 in all, then the 6 best on the other side. If none route, it's counted as dropped, and the part is measured afresh from that layer.

A cone as wide as it is tall, on a 0.4 mm tip, gets three at about 0.8 mm, three more at about 3 mm, and the next at about 9 mm. On a blade or staff the base can't get wider than the part itself, so they come one at a time at even heights, on alternating sides.

### Upright or angled

* **Upright,** like any other contact, only where the surface is flat enough for the tip to keep the xy distance from the model below its top few layers. On anything steeper, an upright tip would run along the surface and fuse to it.

* **Angled** everywhere else. The tip leans at 45°, coming up from below and outside, straight out from the surface or turned 30° or 60° either way if that's blocked. Half its top layer overlaps the surface and fuses, with no vertical gap. Below its last few layers it keeps the xy distance.

### Expected stability contacts

What the rules should give at ratio 2 with side contacts on and a 0.4 mm tip. Green is steady and red is too tall for its holds.

![Cone, point down](docs/placement/stability_cone.svg)
![Floating column](docs/placement/stability_column.svg)
![Blade on its edge](docs/placement/stability_blade.svg)

## Routing

Contacts are routed highest first. Each tries these routes in order and keeps the first that works:

1. **Branch to a pillar:** an angled branch from the base of the tip to the nearest pillar that can take it (under its maximum tips, within the maximum branch length). Never to a mini pillar, or to any other pillar on the model that's no taller than the maximum mini pillar length or its landing, such as a short one under a leaned tip.
2. **Straight pillar to the bed.**
3. **Branch to the bed:** a branch down to a new bed pillar nearby, in rings out to the maximum branch length, 12 directions each. Spots inside the model's outline box (the rectangle around the whole model, seen from above) are tried first, then spots outside it, so supports only spread past the model when they have to.
4. **On the model**, only with on build plate only off: straight down to the model below, as a mini pillar if it's short enough, otherwise as a normal pillar with a landing.
5. **Leaned tip:** if all of that fails, the tip leans to reach room beside it.

A contact with no route is dropped. The slice reports how many were dropped and the lowest one, and finishes without them, even if that leaves no pins at all.

Every member keeps the xy distance from the model along its whole length, apart from the top of a contact and the landing.

### Merging pillars

Contacts are routed one at a time, so a pillar placed early can end up next to a later one that could have done its job too. Once every contact is routed, sag and stability alike, and before bracing, pillars that aren't needed are removed:

1. **When a pillar goes.** A bed pillar is removed if other bed pillars can take all of its contacts and that leaves less support to print, counting the length of pillars and branches.
2. **Where its contacts go.** One pillar takes every contact it can reach. Each one left goes to the nearest other pillar that can take it.
3. **Same limits as routing:** the maximum branch length, the maximum tips per pillar and the xy distance. A side contact's tip may turn to face its new pillar, in any of its usual directions that are clear.
4. **Biggest saving first,** repeated until no merge saves anything.

Every contact stays where it was, and so does every pillar that's left. Pillars on the model aren't merged.

### Shapes

* **Tips:** the top layer is exactly the tip diameter, the vertical contact gap below the model.

* **Pillars on the model:** the bottom layer is exactly the tip diameter and sits on the model's top surface, widening to the pillar diameter over a fixed 1.5 mm landing. A pillar shorter than its landing widens as far as it gets; anything on top of it only widens to match.

* **Mini pillars:** as wide as a tip for their whole length. No taper, no landing.

* **Top of a contact:** the part allowed closer to the model than the xy distance is the contact's radius × tan(threshold), about 0.12 mm for a 0.4 mm tip at 30°.

Pins are added to the model's own slices, so they print as model, with its filament and settings. [Specks](#specks) are the only thing ever taken out of them.

### Crowding

A support standing on the model is rejected if another support on the model holds a contact within the maximum bridge distance, seen from above. This keeps narrow gaps from filling up with supports. It's measured between contacts, not pillars, so leaning or branching can't dodge it. Island contacts and stability contacts skip the rule, but still count for others.

### Leaned tips

1. **Smallest lean first:** 15°, 30°, then 45° from vertical, 12 directions each.
2. **Same tip, tilted:** the same length along its slant, taper, vertical gap and clearances.
3. **Routed from its base** like any contact, but never as a mini pillar, since a leaned tip widens to the pillar diameter.

## Bracing

A tall pillar bends more the longer it stands with nothing holding it, so braces go where a pillar needs them and nowhere else.

1. **When a pillar needs a brace.** It has a bare stretch longer than half the maximum brace length: from its foot or landing to the first brace, between two braces, or from the last brace to its top. Tallest pillars first, each from the bottom up. A brace counts for both pillars it joins.
2. **Which neighbour.** Any pillar within the maximum brace length and at least one pillar diameter away. The ones tall enough for a whole diagonal between the two feet and their own top come first, nearest to farthest. The shorter ones are tried only if none of those work, also nearest first: a short pillar isn't much to lean on, but it's better than nothing.
3. **Where it goes.** At 45°, with each end between the foot or landing and one tip length below the top of the pillar it meets. So a brace can rise from a short pillar to a point on a tall one well above the short one's top. It meets the pillar that needs it as high as it can within the limit, or if nothing fits there, as low as it can above it. It never runs beside a brace between the same two pillars that's less than half a diagonal away.
4. **When it stops.** When no stretch is too long, or no neighbour can shorten the ones that are. The part of a pillar that rises well above all its neighbours stays bare, held only by its branches.
5. **Single or crossed.** Pillars up to half the maximum brace length apart get one diagonal at a time. Farther apart, each brace is a cross: the opposite diagonal goes in too, starting at the same height on the other pillar. Until a brace meets something, its free end sways under the nozzle, and the longer it is the worse it gets. The two halves of a cross meet in the middle at the same height and steady each other, so neither runs free for more than half its length.
6. **Half a cross.** When the whole opposite diagonal doesn't fit, because the pillar it rises to is too short or the model is in the way, only its lower half goes in: from its own pillar to where the two meet. They line up exactly at that height, so it ends inside the long brace. Its upper half isn't needed, since the long brace is steady once they've met. If the lower half doesn't fit either, the long brace stands alone. Half braces go in last, so they never change where whole braces go, and are skipped where another brace between the same two pillars already crosses the long one: one that starts less than half a diagonal higher or lower on the other pillar.
7. **Bed and model pillars** can brace to each other. Mini pillars are never braced.

## Feet and foot brim

Feet are always printed whole, even where they reach past the model's outline box. They're only trimmed back from the model.

Orca's own brim is built around the model's first layer, so on a lifted mini it doesn't surround the feet. The foot brim does: one layer around every bed foot, out to the foot brim width. Close brims merge, gaps narrower than the brim width are filled, and it stays clear of the model by the xy distance. It helps pillars that carry many branches stay down.

## Testing

`test_resin_style_supports.py` builds synthetic layers, plans supports for them, and checks the results at 0.04, 0.08 and 0.2 mm layers. Its docstring has the command. Most checks use fixed settings (`BASELINE`) instead of the defaults, so results stay comparable when a default changes; the defaults get a check of their own. Contact counts should barely change with layer height.

## Known limits

* **Bed and other objects.** Each object is planned on its own, without the bed's edges or the objects beside it. Feet and brims can reach past the edge or into a neighbour.

* **Large flat undersides.** Pins can't hold the middle; see [Flat areas](#flat-areas).

* **Leaning parts.** A part's lean isn't measured, only its height over its holds. A lower height to base ratio makes up for it by adding contacts more often.

* **Long blades.** One side contact per height steadies the middle, but the ends of a very long blade could still flex.

* **Lone long braces.** Where not even half a cross fits, a long brace has nothing to steady it on the way. With 1.2 mm pillars, braces about 10 mm long print cleanly, and at about 15 mm the free end starts to wobble. At the default maximum brace length, a lone brace can be up to 21 mm long.

* **Gradual narrowing.** A part that tapers slowly into a thin post never drops to under half its size from one layer to the next, so it keeps the wide base as its hold and isn't treated as thin.

* **Very low overhangs.** A pin needs at least one layer below the contact gap. With a gap of one layer, an overhang only one layer above the bed or the model leaves no room for a pin, so it gets none and the slice reports it. Two layers above the bed, the pin is only its foot and brim, one empty layer below the model, so it may be hard to pry off.

* **Gentle slopes.** A long slope just flatter than the threshold is held a little by every layer below it, so it may get more contacts than it needs.

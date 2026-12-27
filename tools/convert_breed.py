"""Build a class character file for DoPoutch from the local Dofus install (read only).

  python convert_breed.py <breed id> <output json> <texture name prefix>

Writes the json plus half and quarter size textures into site/anim-half and anim-quarter.
Simplified compared with the site's own files: masks are skipped, and equipment pieces
that attach inside another part (the site's "anchors" and "nested") are not supported.
"""
import json
import pathlib
import sys

from convert_fx import A, SITE, layers, whiten


class Builder:
    def __init__(self, breed):
        self.breed = str(breed)
        look = json.loads((SITE / 'data/appearances.json').read_text(encoding='utf-8'))[self.breed]
        body_id = next(e[1] for e in look['bodies'][0] if e[2] == 'De base')
        self.body = A.Skin(body_id).geo
        self.head = A.Skin(look['heads'][0][0][1]).geo
        self.textures, self.atlas_at = [], {}
        self.symbols, self.parts, self.cache = [], [], {}
        self.slots, self.nodes, self.body_parts = {}, {}, []
        self.symbol_cache = {}

    def texture(self, geo, index, white):
        key = (id(geo), index, white)
        if key not in self.atlas_at:
            image = geo.textures[index]
            self.atlas_at[key] = len(self.textures)
            self.textures.append(whiten(image) if white else image)
        return self.atlas_at[key]

    def symbol(self, geo, chunk, white):
        start, count = chunk['startVertexIndex'], chunk['vertexCount']
        first, length = chunk['startIndexIndex'], chunk['indexCount']
        key = (id(geo), start, first, length, white)
        if key not in self.symbol_cache:
            symbol = {
                'positions': [round(float(v), 2) for xy in geo.pos[start:start + count] for v in xy],
                'uvs': [round(float(v), 5) for u, w in geo.uv[start:start + count] for v in (u, 1 - w)],
                'indices': [int(v) for v in geo.tris[first:first + length]],
                'tint': 0xFFFFFF,
                'texture': self.texture(geo, chunk['textureIndex'], white)}
            colour_slot = int(round(float(geo.z[start]))) if count else 0
            if colour_slot > 0 and not white:
                symbol['gray'] = colour_slot
            self.symbol_cache[key] = len(self.symbols)
            self.symbols.append(symbol)
        return self.symbol_cache[key]

    def part(self, key, geo, chunks, white):
        if (key, white) not in self.cache:
            self.cache[key, white] = len(self.parts)
            self.parts.append([self.symbol(geo, c, white) for c in chunks
                               if c.get('maskState', 0) not in (1, 3)])
        return self.cache[key, white]

    # -- display trees -------------------------------------------------------
    def tree(self, geo, name):
        """[('chunk', chunk) | ('sym', name, items)] for one part of a skin or bone."""
        part = geo.parts.get(name)
        if part is None:
            return []
        entries, chunks, used = part['DisplayListEntry'], part['skinChunks'], [0]

        def build(low, high):
            items, i = [], low
            while i < high:
                entry = entries[i]
                if entry['symbolId'] < 0:
                    if used[0] < len(chunks):
                        items.append(('chunk', chunks[used[0]]))
                    used[0] += 1
                    i += 1
                else:
                    size = max(entry['entries'], 0)
                    ref = geo.refs[entry['symbolId']] if entry['symbolId'] < len(geo.refs) else '?'
                    items.append(('sym', ref, build(i + 1, i + 1 + size)))
                    i += 1 + size
            return items

        return build(0, len(entries))

    def provider(self, name):
        for geo, is_body in ((self.head, False), (self.body, True)):
            if name in geo.parts:
                return geo, is_body
        return None, False

    def named_part(self, name, white):
        """The part equipment replaces: filled by body or head, else an empty slot."""
        geo, is_body = self.provider(name)
        chunks = []

        def collect(items):
            for item in items:
                if item[0] == 'chunk':
                    chunks.append(item[1])
                else:
                    collect(item[2])

        if geo is not None:
            collect(self.tree(geo, name))
        index = self.part(('name', name), geo, chunks, white)
        if not white:
            if geo is None:
                self.slots[name] = index
            elif self.nodes.setdefault(name, index) == index and is_body and index not in self.body_parts:
                self.body_parts.append(index)
        return index

    # -- one frame -----------------------------------------------------------
    def frame(self, bone, states):
        entries = []

        def name_of(state):
            if 0 <= state.slot < len(bone.slot_names):
                return bone.slot_names[state.slot]
            if 0 <= state.graphic < len(bone.graphics):
                return 'gfx:' + bone.graphics[state.graphic]
            return None

        def emit(state, make):
            if state.matrix is None or state.mask & 5:
                return
            for white in (False, True):
                found = layers_for(state, make, white)
                entries.extend(found)

        def layers_for(state, make, white):
            probe = state.copy()
            probe.graphic = -2
            wanted = [e for e in layers(probe, -3) if (e[0] == -3) == white]
            if wanted:
                index = make(white)
                for entry in wanted:
                    entry[0] = index
            return wanted

        def ordered(state, make):
            # Base layer first, then its additive silhouette.
            emit(state, make)

        def draw(i, limit):
            state = states[i]
            end = min(i + 1 + max(state.extra, 0), limit)
            children, order, j = {}, [], i + 1
            while j < end:
                child = name_of(states[j])
                order.append(j)
                if child is not None:
                    children.setdefault(child, j)
                j = min(j + 1 + max(states[j].extra, 0), end)
            used = set()
            name = name_of(state)
            if state.slot >= 0 and name is not None:
                geo, key = self.provider(name)[0], name
                items = self.tree(geo, name) if geo is not None else []
            elif name is not None and bone.geo is not None:
                geo, key = bone.geo, bone.graphics[state.graphic]
                items = self.tree(geo, key)
            else:
                geo, key, items = None, None, []

            def overridden(its):
                return any(it[0] == 'sym' and (it[1] in children or overridden(it[2])) for it in its)

            if key is not None and not overridden(items):
                if state.slot >= 0:
                    ordered(state, lambda white: self.named_part(name, white))
                else:
                    chunks = []

                    def collect(its):
                        for it in its:
                            chunks.append(it[1]) if it[0] == 'chunk' else collect(it[2])

                    collect(items)
                    if chunks:
                        ordered(state, lambda white: self.part((bone.name, key), geo, chunks, white))
            elif key is not None:
                run = []

                def flush():
                    if run:
                        chunks = list(run)
                        piece = (id(geo), key) + tuple(c['startIndexIndex'] for c in chunks)
                        ordered(state, lambda white: self.part(piece, geo, chunks, white))
                        run.clear()

                def walk(its):
                    for it in its:
                        if it[0] == 'chunk':
                            run.append(it[1])
                        elif it[1] in children:
                            if children[it[1]] not in used:
                                flush()
                                used.add(children[it[1]])
                                draw(children[it[1]], end)
                        else:
                            walk(it[2])

                walk(items)
                flush()
            for j in order:
                if j not in used:
                    draw(j, end)
            return end

        i = 0
        while i < len(states):
            i = draw(i, len(states))
        return entries

    def build(self, prefix):
        reference = set(json.loads((SITE / 'anim/breed-6.json').read_text())['clips'])
        # The preparation screen also shows the standing and exploration poses.
        reference |= set(json.loads((SITE / 'anim/pose-breed-6.json').read_text())['clips'])
        clips = {}
        sources = [(f'1-{self.breed}-combat', True), (f'1-{self.breed}-static', False),
                   ('1-combat', False), ('1-combat-armes', False), ('1-movement', False),
                   ('1-static', False)]
        for bundle, every in sources:
            bone = A.BoneBundle(bundle)
            for name in bone.anims:
                if name in clips or not (every or name in reference):
                    continue
                animation = bone.anim(name)
                clips[name] = {'labels': [[f, t] for f, t in animation.labels],
                               'frames': [self.frame(bone, s) for s in A.evaluate(animation)]}
            print(bundle, 'done,', len(clips), 'animations so far', flush=True)
        colours = json.loads((SITE / 'data/breeds.json').read_text(encoding='utf-8'))
        colours = next(b['colors'] for b in colours if str(b['id']) == self.breed)
        return {'v': 2, 'fps': 30, 'colors': colours,
                'textures': [f'{prefix}-{i}.webp' for i in range(len(self.textures))],
                'symbols': self.symbols, 'parts': self.parts, 'slots': self.slots,
                'anchors': {}, 'nodes': self.nodes, 'body': self.body_parts, 'nested': {},
                'clips': clips}


def main(breed, output, prefix):
    builder = Builder(breed)
    data = builder.build(prefix)
    for name, image in zip(data['textures'], builder.textures):
        for folder, divisor in (('anim-half', 2), ('anim-quarter', 4)):
            small = image.resize((max(1, image.width // divisor), max(1, image.height // divisor)))
            small.save(SITE / folder / name, 'WEBP', quality=90)
    pathlib.Path(output).write_text(json.dumps(data, separators=(',', ':')), encoding='utf-8')
    print(len(data['clips']), 'animations,', len(data['parts']), 'parts,', len(data['textures']),
          'textures,', len(data['slots']), 'empty slots,', len(data['nodes']), 'body parts')


if __name__ == '__main__':
    main(*sys.argv[1:4])

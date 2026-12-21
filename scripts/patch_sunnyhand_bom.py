"""Extract reviewed Mk-IV assets from the exact supplied static HTML.

Usage: python scripts/patch_sunnyhand_bom.py ORIGINAL_HTML OUTPUT_DIRECTORY
Geometry, transforms, pose values and motion logic are unchanged.
"""
from pathlib import Path
import hashlib
import re
import sys

ORIGINAL_SHA256 = '83ebfb22c74896276860911e13f66d93e5fced19548663948c67ddb491edb2df'
PATCHES = (
    (b'shadows:!0,dpr:[1,1.75],camera:{position:[-210,168,312],fov:32,',
     b'shadows:{type:1},dpr:[1,1.75],camera:{position:[-210,168,312],fov:50,'),
    (b'e.fov=n<1.05?52:32,e.updateProjectionMatrix()',
     b'e.fov=n<1.05?52:50,e.updateProjectionMatrix()'),
    (b'children:`FUNCTIONAL HAND`', b'children:`HAND CONCEPT`'),
    (b'Six Feetech STS3215 servos close four fingers and a thumb. Each digit is a printed bone chain, an aluminum capstan, a UHMWPE tendon, a dorsal elastic, steel pins, and a TPU pad.',
     b'The concept models six STS3215 servos, printed bones, aluminum capstans, UHMWPE tendons, return elastics, steel pins and TPU pads.'),
    (b'Prices are single-unit shelf listings recorded ',
     b'Source price estimates and material allowances dated '),
    (b'`Bench time is `', b'`Estimated bench time is `'),
    (b'12 V, 8.5 A. Covers six servos at rated torque. Does not cover six stalls at once. Not a mesh in the hand.',
     b'12 V, 8.5 A supply. Suitability for simultaneous servo loads requires verification. Not a mesh in the hand.'),
)


def extract(data):
    if hashlib.sha256(data).hexdigest() != ORIGINAL_SHA256:
        raise ValueError('Expected the exact supplied Mk-IV HTML')
    modules = re.findall(rb'<script type="module">([\s\S]*?)</script>', data)
    styles = re.findall(rb'<style[^>]*>([\s\S]*?)</style>', data)
    if len(modules) != 1 or len(styles) != 1:
        raise ValueError('Expected one inline module and one stylesheet')
    module = modules[0]
    for before, after in PATCHES:
        if module.count(before) != 1:
            raise ValueError('Reviewed patch target is not unique')
        module = module.replace(before, after)
    # Only the versioned title, shopping list and eyebrow in this pinned export.
    module, titles = re.subn(
        rb'children:`[A-Za-z]+ Mk-IV( shopping list)?`',
        rb'children:`SunnyHand Mk-IV\1`', module)
    module, badges = re.subn(
        rb'children:`[A-Z]+ MK-IV`', b'children:`SUNNYHAND MK-IV`', module)
    if (titles, badges) != (2, 1):
        raise ValueError('Expected three Mk-IV display labels')
    return module, styles[0]


if __name__ == '__main__':
    source, target = map(Path, sys.argv[1:])
    target.mkdir(parents=True, exist_ok=True)
    for extension, data in zip(('js', 'css'), extract(source.read_bytes())):
        name = f'sunnyhand-mkiv-{hashlib.sha256(data).hexdigest()[:12]}.{extension}'
        (target / name).write_bytes(data)
        print(name)

#!/usr/bin/env python3
"""Rebuild the offline UI font from Google's pinned Noto Sans SC variable TTF.

Run only when updating UI coverage, not during installation or application use.
Usage: python scripts/build_ui_font.py PATH/TO/NotoSansSC.ttf
Requires fontTools and Brotli. See docs/FONTS.md for the source and license.
"""
import hashlib
import sys
from pathlib import Path

from fontTools import subset
from fontTools.ttLib import TTFont

SOURCE_HASH = 'a3041811a78c361b1de50f953c805e0244951c21c5bd412f7232ef0d899af0da'
STATIC = Path(__file__).resolve().parents[1] / 'studio/static'
FAMILY = 'Studio UI Sans'
if __name__ == '__main__':
    source = Path(sys.argv[1])
    if hashlib.sha256(source.read_bytes()).hexdigest() != SOURCE_HASH:
        sys.exit('Unexpected source font SHA-256; see docs/FONTS.md')
    chars = set(range(0x20, 0x100))
    for path in sorted(STATIC.iterdir()):
        if path.suffix in {'.html', '.js'}:
            chars.update(map(ord, path.read_text(encoding='utf-8')))
    font = TTFont(source, recalcTimestamp=False)
    options = subset.Options()
    options.name_IDs = ['*']
    options.name_languages = ['*']
    options.layout_features = ['*']
    options.notdef_glyph = True
    options.notdef_outline = True
    subsetter = subset.Subsetter(options=options)
    subsetter.populate(unicodes=chars)
    subsetter.subset(font)
    names = font['name']
    keep = {1:FAMILY, 2:'Regular', 3:'AudioBookStudio:StudioUISans:1.0',
            4:FAMILY, 6:'StudioUISans-Regular', 16:FAMILY, 17:'Regular',
            25:'StudioUISans'}
    for r in list(names.names):
        if r.nameID in keep:
            names.setName(keep[r.nameID], r.nameID, r.platformID, r.platEncID, r.langID)
    font.flavor = 'woff2'
    output = STATIC / 'studio-ui-sans.woff2'
    font.save(output)
    print(f'{output.name}: {len(font.getBestCmap())} Unicode points, {output.stat().st_size} bytes')

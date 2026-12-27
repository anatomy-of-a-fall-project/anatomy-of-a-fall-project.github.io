"""Generate an original 5×7 pixel display typeface for Fall Project.
Requires fonttools only when regenerating the font. MIT-0 license.
"""
from pathlib import Path
import unicodedata
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen

# One hexadecimal number per row, 5 bits wide, top to bottom.
patterns = {
'A':'0e11111f111111','B':'1e11111e11111e','C':'0f10101010100f','D':'1e11111111111e',
'E':'1f10101e10101f','F':'1f10101e101010','G':'0f10101711110f','H':'1111111f111111',
'I':'0e04040404040e','J':'0702020212120c','K':'11121418141211','L':'1010101010101f',
'M':'111b1515111111','N':'11191513111111','O':'0e11111111110e','P':'1e11111e101010',
'Q':'0e11111115120d','R':'1e11111e141211','S':'0f10100e01011e','T':'1f040404040404',
'U':'1111111111110e','V':'11111111110a04','W':'1111111515150a','X':'11110a040a1111',
'Y':'11110a04040404','Z':'1f01020408101f',
'a':'00000e011f110f','b':'1010161911111e','c':'00000e1010100e','d':'01010d1311110f',
'e':'00000e111f100e','f':'0609081c080808','g':'00000f11110f01','h':'10101619111111',
'i':'04000c0404040e','j':'02000602020212','k':'10101214181412','l':'0c04040404040e',
'm':'00001a15151515','n':'00001619111111','o':'00000e1111110e','p':'00001e11111e10',
'q':'00000f11110f01','r':'00001619101010','s':'00000f100e011e','t':'08081c08080906',
'u':'0000111111110f','v':'00001111110a04','w':'0000111115150a','x':'0000110a040a11',
'y':'00001111110f01','z':'00001f0204081f',
'0':'0e11131519110e','1':'040c040404040e','2':'0e11010204081f','3':'1e01010601011e',
'4':'02060a121f0202','5':'1f101e0101110e','6':'0608101e11110e','7':'1f010204080808',
'8':'0e11110e11110e','9':'0e11110f01020c',
' ':'00000000000000','!':'04040404040004','?':'0e110102040004','.' :'00000000000c0c',
',':'00000000000c08',':':'000c0c000c0c00',';':'000c0c000c0800','-':'0000001f000000',
'_':'0000000000001f','+':'0004041f040400','=':'00001f001f0000','/':'01010204081010',
'\\':'10100804020101','(':'02040808080402',')':'08040202020408','[':'0e08080808080e',
']':'0e02020202020e','{':'06040418040406','}':'0c04040304040c','<':'01020408040201',
'>':'10080402040810','"':'0a0a0000000000',"'":'04040000000000','`':'08040000000000',
'@':'0e11171716100f','#':'0a0a1f0a1f0a0a','$':'040f140e051e04','%':'19190204081313',
'&':'0c12140c15120d','*':'00150e1f0e1500','|':'04040404040404','~':'00000916000000',
'^':'040a1100000000','·':'00000004000000','•':'00000e0e0e0000','…':'00000000001515',
'°':'06090906000000','€':'06081e081e0806','£':'0609081c08081f','¢':'040f1414140f04',
'©':'0e11171919110e','®':'0e111d151b110e','±':'0004041f04001f','×':'0000110a040a11',
'÷':'0004001f000400','←':'0408101f100804','→':'0402011f010204','↑':'040e1504040404',
'↓':'04040404150e04','↘':'10100804021f07','↗':'070f0102040810','✓':'00000102140800',
'«':'00000912240900','»':'00001209091200','–':'0000000e000000','—':'0000001f000000',
'’':'04040000000000','‘':'04080000000000','“':'0a140000000000','”':'0a0a0000000000',
'ß':'0c12121c12121c','æ':'00000e051f140b','Æ':'0f14141e141417','œ':'00000e151f140b','Œ':'0f14141e14140f',
'ø':'00000f1319151e','Ø':'0f13151911111e','Ł':'1012181410101f','ł':'0c040c1404040e',
' ':'00000000000000',' ':'00000000000000',
}
# Correct guillemets, keeping every row within the 5-pixel raster.
patterns['«']='0000091212120900'[0:14]
patterns['«']='00000912120900'
patterns['»']='00001209091200'
def cells_for(c):
    p=patterns.get(c)
    if p:
        assert len(p)==14,(c,p)
        return {(x,6-y) for y in range(7) for x in range(5) if int(p[2*y:2*y+2],16)&(1<<(4-x))}
    decomp=unicodedata.normalize('NFD',c)
    if len(decomp)>1 and decomp[0] in patterns:
        cells=cells_for(decomp[0]).copy()
        for accent in decomp[1:]:
            marks={
              '\u0300':{(1,8),(2,7)},'\u0301':{(3,8),(2,7)},'\u0302':{(2,8),(1,7),(3,7)},
              '\u0308':{(1,8),(3,8)},'\u0303':{(1,8),(2,7),(3,8)},
              '\u030a':{(2,8),(1,7),(3,7),(2,6)},'\u0327':{(2,-1),(1,-2)},
              '\u0304':{(1,8),(2,8),(3,8)},'\u030c':{(1,8),(3,8),(2,7)}}
            cells.update(marks.get(accent,set()))
        return cells
    return None

# Extend descenders for lowercase glyphs, adjusting the original raster.
for char in 'gjpqy':
    pass  # addressed in the glyph builder below

def makeglyph(c):
    cells=cells_for(c)
    if cells is None: return None
    if c in ('g','j','p','q','y'):
        cells={(x,y-1) for x,y in cells}
        if c in ('g','y','j'):cells.update({(1,-2),(2,-2),(3,-2)})
    pen=TTGlyphPen(None)
    # Use solid rectangles merged across horizontally adjacent cells to avoid
    # pixel seams in common rasterizers.
    for y in sorted({y for x,y in cells}):
        xs=sorted(x for x,yy in cells if yy==y)
        while xs:
            x0=xs.pop(0); x1=x0
            while xs and xs[0]==x1+1:x1=xs.pop(0)
            left=50+x0*100; right=50+(x1+1)*100
            bottom=y*100; top=bottom+100
            pen.moveTo((left,bottom));pen.lineTo((left,top));pen.lineTo((right,top));pen.lineTo((right,bottom));pen.closePath()
    return pen.glyph()
chars=set(patterns)
for i in range(0x00a0,0x0250):
    if cells_for(chr(i)) is not None:chars.add(chr(i))
glyphs={'.notdef':makeglyph('?')}; cmap={}
for c in sorted(chars):
    g=makeglyph(c)
    if g is not None:
        name='uni%04X'%ord(c);glyphs[name]=g;cmap[ord(c)]=name
order=list(glyphs);fb=FontBuilder(1000,isTTF=True)
fb.setupGlyphOrder(order);fb.setupCharacterMap(cmap)
fb.setupGlyf(glyphs)
fb.setupHorizontalMetrics({n:(600,glyphs[n].xMin if hasattr(glyphs[n],'xMin') else 0) for n in order})
fb.setupHorizontalHeader(ascent=920,descent=-220)
fb.setupNameTable({'familyName':'Fall Teletext','styleName':'Regular','uniqueFontIdentifier':'FallTeletext-Regular-1.0','fullName':'Fall Teletext Regular','psName':'FallTeletext-Regular','version':'Version 1.0','copyright':'Copyright 2026 Fall Project contributors','licenseDescription':'MIT-0 License'})
fb.setupOS2(sTypoAscender=920,sTypoDescender=-220,usWinAscent=920,usWinDescent=220,sTypoLineGap=0,sxHeight=500,sCapHeight=700,fsSelection=0x40)
fb.setupPost(isFixedPitch=1);fb.setupMaxp()
dest=Path(__file__).with_name('FallTeletext.ttf');fb.save(dest)
print(dest, len(cmap),'characters')

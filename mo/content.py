# SPDX-License-Identifier: GPL-3.0-or-later
"""Read ordinary uncompressed Mental Omega MIX entries by their Westwood file names."""
from pathlib import Path
from functools import cache
import os
import zlib,struct
here=Path(__file__).resolve().parent
# The original 3.3.6 data supplies the multiplayer metadata. The Mac app
# supplies the staged rule files. Neither belongs in the source checkout.
game = Path(os.environ.get('MO_SOURCE_GAME') or here.parents[1]/'Mental Omega/Game').expanduser().resolve()
staged = (Path(os.environ['MO_TEST_APP']).expanduser().resolve() / 'Contents/Resources/Game'
          if os.environ.get('MO_TEST_APP') else here/'Game')

def fragment(name):
    """Read an inline template, keeping file metadata in its licensed source file."""
    text = (here / name).read_text(encoding='utf-8')
    return text.removeprefix('// SPDX-License-Identifier: GPL-3.0-or-later\n')

def check_rule_inputs():
    """Report missing inputs before the generator attempts to read any rules."""
    if not (game/'INI/MentalOmegaMaps.ini').is_file() or not any(game.glob('expandmo*.mix')):
        raise SystemExit('Set MO_SOURCE_GAME to your original 3.3.6 Game folder containing INI and expandmo*.mix.')
    if not all((staged/name).is_file() for name in ('rulesmd.ini','artmd.ini')):
        raise SystemExit('Set MO_TEST_APP to your Vibe Edition .app with the matching rules and artwork.')
    if not all(data(name) for name in ('rulesmo.ini', 'battlemo.ini')):
        raise SystemExit('Check MO_SOURCE_GAME. The required rulesmo.ini or battlemo.ini is missing.')

def file_id(name):
    b=name.upper().encode('ascii')
    n=len(b)%4
    if n:b+=bytes([n])+b[-n:-n+1 if n>1 else None]*(3-n)
    return zlib.crc32(b)
class Mix:
    def __init__(self,path):
        self.path=path
        with path.open('rb') as stream:
            flags,num,size=struct.unpack('<IHI',stream.read(10))
            if flags!=0:raise ValueError('Expected a plain MIX file')
            self.index={i:(10+num*12+pos,n) for i,pos,n in struct.iter_unpack('<III',stream.read(12*num))}
    def get(self,name):
        entry=self.index.get(file_id(name))
        if not entry:return
        off,length=entry
        with self.path.open('rb') as f:
            f.seek(off)
            data=f.read(length)
            if len(data)!=length:raise ValueError('Short entry')
            return data
@cache
def source_mixes():
    # Packaged tests also import Mix. Do not open a second installation for them.
    return [Mix(p) for p in sorted(game.glob('expandmo*.mix'),reverse=True)]
def data(name):
    for m in source_mixes():
        b=m.get(name)
        if b is not None:return b
if __name__=='__main__':
    for x in source_mixes():
        print(x.path.name,len(x.index))
        for n in 'rulesmo.ini rulesmd.ini rules.ini artmo.ini artmd.ini art.ini ra2mo.csf ra2md.csf soundmo.ini themesmo.ini thememo.ini evamo.ini aimo.ini uimO.ini cameo.pal conquer.mix ra2.csf ra2md.ini areddawn.map audio.bag audiomo.bag localmd.mix localmo.mix xcc'.split():
            b=x.get(n)
            if b:print(n,len(b),repr(b[:32]))

def labels(blob):
    """Yield complete raw CSF records including any optional extra strings."""
    sig,version,count,total,reserved,language=struct.unpack_from('<4s5I',blob)
    if sig!=b' FSC':raise ValueError('Expected CSF')
    pos=24
    for index in range(count):
        start=pos
        tag,num,length=struct.unpack_from('<4sII',blob,pos)
        if tag!=b' LBL':raise ValueError((tag,pos))
        pos+=12
        key=blob[pos:pos+length].lower()
        pos+=length
        for _ in range(num):
            kind,n=struct.unpack_from('<4sI',blob,pos)
            if kind not in (b' RTS',b'WRTS'):raise ValueError((kind,pos))
            pos+=8+n*2
            if kind==b'WRTS':
                pos+=4+struct.unpack_from('<I',blob,pos)[0]
        if pos>len(blob):raise ValueError(key)
        yield key,(num,blob[start:pos])

def string_table():
    records={}
    for name in ['ra2md.csf','stringtable00.csf','stringtable01.csf']:
        records.update(labels(data(name)))
    base=bytearray(data('ra2md.csf')[:24])
    struct.pack_into('<II',base,8,len(records),sum(r[0] for r in records.values()))
    for key in sorted(records):base+=records[key][1]
    if b'name:unitedstates' not in records:raise ValueError('Missing MO strings')
    return bytes(base)


def native_splash(blob):
    """Remove the two unconditional Windows launcher notices from Mac startup.

    Keep the keys present, as a missing key displays a placeholder. Leave the
    rest of the table, including actual error dialogs, byte-for-byte intact.
    """
    targets = {
        b'gui:trademarktop': 'Game has launched incorrectly. Please exit and try again.',
        b'gui:trademarkbottom': 'In case this problem persists, try restarting your computer.',
    }
    result = bytearray(blob[:24])
    blank = b' RTS' + struct.pack('<I', 1) + b'\xdf\xff'  # CSF space
    for key, (count, record) in labels(blob):
        if key in targets:
            at = 12 + len(key)
            expected = targets.pop(key)
            previous = b' RTS' + struct.pack('<I', len(expected)) + bytes(
                v ^ 255 for v in expected.encode('utf-16le'))
            if count != 1 or record[at:] not in (previous, blank):
                raise ValueError(f'Unexpected startup label {key!r}')
            record = record[:at] + blank
        result.extend(record)
    if targets:
        raise ValueError(f'Missing startup labels {tuple(targets)}')
    return bytes(result)


# Dialog templates and engine lookups which have no usable caption in the
# merged mod table. Preserve the exact keys, including the original typos.
# Never substitute a global label for GUI:Blank, GUI:Empty or TXT_NONE.
MENU_FALLBACKS = {
    'GUI:MainMenu': 'Main Menu',
    'GUI:Version': 'Engine',
    'GUI:SelectMultiplayerMap': 'Select Multiplayer Map',
    'GUI:Go!': 'Go!',
    'GUI:Bases': 'Bases',
    'GUI:Crates': 'Crates',
    'GUI:FogOfWar': 'Fog of War',
    'GUI:BridgesDestroyable': 'Destroyable Bridges',
    'GUI:HarvesterTruce': 'Harvester Truce',
    'GUI:ReDepMCV': 'MCV Repacks',
    'GUI:AlliesAllowed': 'Allies Allowed',
    'GUI:HostLocation': 'Host Location',
    'GUI:Player0': 'Host',
    'GUI:AssumeNoObserve': 'Disable Observers',
    'GUI:OptionsInternet': 'Internet Options',
    'GUI:NormalServers': 'Standard Servers',
    'GUI:WDTServers': 'WDT Servers',
    'GUI:TwoPlayer': '2 Players',
    'GUI:FourPlayer': '4 Players',
    'GUI:AddBuddyQuery': 'Add this player to your buddy list?',
    'GUI:Squad': 'Squad',
    'GUI:ChangeServer': 'Change Server',
    'GUIL:Exit': 'Exit',
    'STT:KeyboardLabelError': 'This message explains why a hotkey cannot be assigned.',
    'MP:AttackerTeam': 'Attackers',
    'MP:DefenderTeam': 'Defenders',
    'MP:ObserverTeam': 'Observers',
    'MP:OnlyOneBeseiged': 'Only one player can defend.',
    'MP:IllegalTeam': 'Choose a valid team.',
    'MP:NoDefender': 'Choose one defender.',
    'MP:NoAttackers': 'Choose at least one attacker.',
    'TXT_NAME_NOT_SPECIFIED': 'Enter a player name to send a private message.',
    'NAME:FLTCAR': 'Flat Car',
    'NAME:CASHROUD': 'Map Shroud Generator',
    'NAME:UltimaWeapon': 'Ion Storm',
    'NAME:CrateDrop': 'Crate Drop',
    'NAME:BLASTCHARGE': 'Charging',
}


def native_strings(blob):
    """Apply Mac menu defaults to new or previously staged data."""
    blob = native_splash(blob)
    records = dict(labels(blob))
    for label, text in MENU_FALLBACKS.items():
        key = label.lower().encode('ascii')
        if key in records:
            count, record = records[key]
            # Only replace a single empty plain string. Keep translations,
            # metadata and multi-value records exactly as supplied.
            if count != 1 or record[12+len(key):] != b' RTS' + bytes(4):
                continue
        encoded = bytes(b ^ 255 for b in text.encode('utf-16le'))
        header = struct.pack('<4sII', b' LBL', 1, len(key)) + key
        records[key] = (1, header + struct.pack('<4sI', b' RTS', len(encoded)//2) + encoded)
    result = bytearray(blob[:24])
    struct.pack_into('<II', result, 8, len(records), sum(n for n, _ in records.values()))
    for key in sorted(records):
        result.extend(records[key][1])
    return bytes(result)

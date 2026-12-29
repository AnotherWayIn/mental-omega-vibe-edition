# SPDX-License-Identifier: GPL-3.0-or-later
"""Map original menu identifiers to the first two faction missions."""
def campaign_aliases(battle):
    for name,alias in [(b'AREDDAWN',b'all1'), (b'SBLEED',b'sov1')]:
        assert b'['+name+b']' in battle
        battle=battle.replace(b'='+name,b'='+alias).replace(b'['+name+b']',b'['+alias+b']')
    # 3.3.6 lists SFATAL and sfatal.map under a misspelled section.
    return battle.replace(b'[SFATAP]',b'[SFATAL]')
def mission_list(battle):
    import re
    entries=[]
    for line in battle.decode('cp1252').splitlines():
        if line.startswith(';;') and not line.startswith(';;;'):
            chapter=line[2:].strip()
            if chapter=='Endings':break
            number=0
        match=re.fullmatch(r'\w+=([a-zA-Z0-9_]+)\s*;\s*(.+)',line)
        if match:
            key,title=match.groups()
            number+=1
            entries.append(f'{key}\t{chapter}  ·  {number:02}   {title.strip()}')
    if len(entries)!=97:raise ValueError(len(entries))
    return '\n'.join(entries)

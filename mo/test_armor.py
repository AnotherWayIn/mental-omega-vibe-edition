# SPDX-License-Identifier: GPL-3.0-or-later
"""Calculate each warhead's expected values independently of the native loader."""
from pathlib import Path
import re,sys,math
root=Path(__file__).resolve().parent
rules={}
section={}
for raw in (root/'Game/rulesmd.ini').read_text('latin1').splitlines():
    text=raw.partition(';')[0].strip().lower()
    if text.startswith('['): section=rules.setdefault(text[1:].split(']')[0],{})
    elif '=' in text:
        k,v=map(str.strip,text.split('=',1))
        section[k]=v
standard='none flak plate light medium heavy wood steel concrete special_1 special_2'.split()
custom=rules['armortypes']
actual={}
for line in (root/(sys.argv[1] if len(sys.argv)>1 else 'armor-test/run.log')).read_text(errors='replace').splitlines():
    if not line.startswith('mo-armor '):continue
    name,*values=line.split()[1:]
    if len(values)==len(standard)+len(custom):actual.setdefault(name.lower(),values)
def amount(s):
    return float(s.removesuffix('%'))/(100 if s.endswith('%') else 1)
errors=[]
count=0
for name,values in actual.items():
    section=rules.get(name,{})
    base=section.get('verses','').split(',')
    if len(base)!=11:continue
    matrix={}
    for i,kind in enumerate(standard+list(custom)):
        key='versus.'+kind
        if key in section or kind in standard or custom.get(kind)=='0%':
            r=amount(section.get(key,base[i] if i<11 else '0%'))
            flags={0:0,0.01:1,0.02:3}.get(r,7)
        else:
            r,flags=matrix[custom[kind]]
        for bit,field in [(1,'forcefire'),(2,'retaliate'),(4,'passiveacquire')]:
            if key+'.'+field in section:
                if section[key+'.'+field] in ('yes','true','1'):flags|=bit
                else:flags&=~bit
        matrix[kind]=(r,flags)
        observed,mask=values[i].split('/')
        count+=1
        if not math.isclose(float(observed),r,rel_tol=2e-6,abs_tol=1e-6) or int(mask)!=flags:
            errors.append((name,kind,r,flags,observed,mask))
print(len(actual),'warheads logged,',count,'damage and targeting combinations checked,',len(errors),'differences')
for row in errors[:10]:print(*row)
if errors or count<100000:raise SystemExit(1)

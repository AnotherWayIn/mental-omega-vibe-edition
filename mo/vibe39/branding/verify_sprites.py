"""Check isolated Border Order readbacks from Modern, Classic and the previous build."""
# SPDX-License-Identifier: GPL-3.0-or-later
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
from PIL import Image, ImageChops, ImageStat

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from diagnostics.artwork import check_art

# These rectangles are in the full Retina readback at tick 950, away from
# animated flags, the pointer, the shroud and selection outlines.
REGIONS = {'yard':(821,537,1119,661), 'barracks':(1043,740,1177,808), 'infantry':(760,483,798,546)}
SETTINGS = {
    'before': ('modern','smooth',False),
    'after': ('modern','smooth',True),
    'fullscreen': ('modern','smooth',True),
    'sharp': ('modern','sharp',True),
    'nearest': ('modern','nearest',True),
    'default': ('modern','sharp',True),
    'classic': ('classic','sharp',False)
}

def require(condition,reason):
    if not condition:
        raise ValueError(reason)

def verify(root):
    rows={}
    reference=None
    for name,(mode,scaling,active) in SETTINGS.items():
        folder=root/name
        text=(folder/'run.log').read_text(errors='replace')
        config=json.loads((folder/'config.json').read_text())
        require(config['env']['MO_GRAPHICS']==mode and re.search(r'^mo-display: .*, '+mode+'$',text,re.M),
                name+' preset')
        require('scaling '+scaling+',' in text and 'scenario: starting borderorder.yrm' in text and
                ('RA2_NATIVE_ENHANCEMENTS' not in config['env'])==(name=='default'),name+' scaling')
        require('host: quitting' in text and text.count('host: window dump 1\n')==1,name+' readback')
        prefix,rest=text.split('host: window dump 1\n')
        require(('mo-atlas: active ' in prefix)==active, name+' atlas')
        require('mo-eva f470 constructed GAPILE' in prefix and 'mo-eva f1056 produced E1' in rest,
                name+' construction or production')
        if active:
            check_art(prefix)
            require('mo-graphics: full shading, 8 halo samples, 3 shadow samples' in prefix,name+' shading')
        if mode=='modern':
            frame=re.search(r'^mo-metal-submit (\d+) [^\n]*\n(?:.*\n){0,8}?mo-present (\d+) ',rest,re.M)
            require(frame and frame[2]=='950' and re.search(r'^mo-metal-shown '+frame[1]+r' [1-9]\d*$',rest,re.M),
                    name+' shown frame')
        samples=re.findall(r'^soak-digest .+$',text,re.M)
        require([int(x.split()[1]) for x in samples]==list(range(25,1151,25)),name+' state sequence')
        if reference is None:reference=samples
        require(samples==reference,name+' simulation difference')
        with Image.open(folder/'game.png') as picture:
            require(picture.size==((2880,1800) if name=='fullscreen' else (2304,1440)),name+' resolution')
            if name=='fullscreen':
                require('host: fullscreen' in prefix,'Expected actual fullscreen')
            else:
                rows[name]={k:picture.crop(box).convert('RGB') for k,box in REGIONS.items()}
        print('PASS',name,mode,scaling, 'HD',active)
    for name,crops in rows.items():
        if name=='after':continue
        errors={}
        for key,region in crops.items():
            diff=ImageChops.difference(region,rows['after'][key])
            error=max(ImageStat.Stat(diff).mean)
            if name in ('before','classic'):
                require(error>12,name+' must use the old art at '+key)
            else:
                require(error<2,name+' lost the modern '+key)
            errors[key]=round(error,3)
        print(name,'maximum mean channel differences from Smooth',errors)
    print('PASS all 46 simulation samples agree',sha256('\n'.join(reference).encode()).hexdigest())


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('runs',type=Path,nargs='?',default=HERE/'runs')
    verify(parser.parse_args().runs)

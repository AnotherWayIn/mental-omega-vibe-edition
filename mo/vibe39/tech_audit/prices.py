# SPDX-License-Identifier: GPL-3.0-or-later
"""Home technology prices for the supplied Standard rules."""
from collections import Counter
import csv

if __package__:
    from .reference import GAME, ORDERS, parse
else:
    from reference import GAME, ORDERS, parse


def prices(rows):
    rules=parse(GAME/'rulesmd.ini')
    plant=rules['NAINDP']
    assert plant['FACTORYPLANT']=='YES' and plant['TECHLEVEL']=='9'
    assert {plant[x+'COSTBONUS'] for x in ('UNITS','AIRCRAFT')}=={'0.75'}
    assert {plant[x+'COSTBONUS'] for x in ('BUILDINGS','INFANTRY','DEFENSES')}=={'1'}
    with (ORDERS/'Orders.tsv').open(newline='',encoding='utf-8') as stream:
        orders={(r['Country'],r['ID']):r for r in csv.DictReader(stream,delimiter='\t') if r['ID']!='REJU'}
    assert len(rows)==len(orders)==677
    assert orders.keys()=={(r['faction'],r['id']) for r in rows}
    eligible={r['faction'] for r in rows if r['id']=='NAINDP' and r['level']==9 and not r['supers']}
    assert eligible=={'Russia','Latin Confederation','China'}
    result={}
    discounted=Counter()
    for key,entry in orders.items():
        country,item=key
        kind=entry['Category']
        section=rules[item]
        base=int(section['COST'])
        assert base>0
        fields={'price':base}
        if country in eligible:
            if kind in ('vehicle','aircraft'):
                fields['plantPrice']=base*3//4
            elif 'FREEUNIT' in section:
                # The refinery's listed price already includes its miner.
                # Only that component gets the vehicle discount.
                assert item=='NAREFN' and section['FREEUNIT']=='HARV'
                included=int(rules[section['FREEUNIT']]['COST'])
                fields['plantPrice']=base-included+included*3//4
            if 'plantPrice' in fields:
                discounted[kind]+=1
        # The reference game bought its refinery before its Industrial
        # Plant, then purchased units after the plant came online.
        built=(country in eligible and
               int(entry['Order tick'])>int(orders[country,'NAINDP']['Delivery tick']))
        expected=fields.get('plantPrice',base) if built else base
        assert expected==int(entry['Price']),(key,entry['Price'],expected)
        result[key]=fields
    assert discounted=={'vehicle':54,'aircraft':6,'building':3}
    return result,orders

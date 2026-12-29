# SPDX-License-Identifier: GPL-3.0-or-later
"""Retain a short, local breakdown of the existing game checksums for desync reports."""
from pathlib import Path

def integrate(change):
    src='src/queue.cpp'
    text=Path('vendor/ra2-decomp',src).read_text(encoding='latin1')
    marker='void __fastcall Print_CRCs(EventClass *ev);'
    change(src, marker, marker+r'''
// Snapshots of the original running checksum. No extra random draws,
// calculations on objects, network traffic or changes to the save format.
struct MOFrameParts {
    int tick;
    unsigned soldiers, vehicles, buildings, houses, layers, logic, total;
};
static MOFrameParts moParts[256];
static void MO_ReportMismatch(int tick, unsigned peer, unsigned local) {
    fprintf(stderr,"mo-sync: state mismatch reported at %d, compared %d, local %08x, peer %08x\n",
            Frame,tick,local,peer);
    for (int t=tick>15 ? tick-15 : 0; t<=tick; ++t) {
        const auto &p=moParts[t&255];
        if (p.tick==t) fprintf(stderr,"mo-sync: %d infantry %08x units %08x buildings %08x houses %08x layers %08x logic %08x total %08x\n",
            t,p.soldiers,p.vehicles,p.buildings,p.houses,p.layers,p.logic,p.total);
    }
    fflush(stderr);
}''','keep a local history of the simulation components leading up to a mismatch.')
    marker='if (DAT_00B04474[index] != DoList[j].Data.FrameInfo.CRC) {'
    change(src,marker,marker+'''
                            MO_ReportMismatch(Frame-DoList[j].Data.FrameInfo.Delay,
                                              DoList[j].Data.FrameInfo.CRC,DAT_00B04474[index]);''',
        'record the actual delayed comparison tick before the normal sync dump and stop.')
    a=text.index('void Compute_Game_CRC(void)\n{')
    b=text.index('\n}',a)
    old=text[a:b]
    new=old.replace('DAT_00AC51FC = 0;', '''MOFrameParts &moFrame=moParts[Frame&255];
    moFrame.tick=Frame;
    DAT_00AC51FC = 0;''')
    for marker,field in [('Units.Count()', 'soldiers'),('Buildings.Count()', 'vehicles'),
                         ('Houses.Count()', 'buildings'), ('LAYER_COUNT','houses'), ('Logic.Count()', 'layers')]:
        anchor='for (i = 0; i < '+marker+'; i++)'
        assert new.count(anchor)==1
        new=new.replace(anchor,'moFrame.'+field+'=DAT_00AC51FC;\n\t'+anchor)
    anchor='Add_CRC(&DAT_00AC51FC, Scen->RandomNumber());'
    assert new.count(anchor)==1
    new=new.replace(anchor, 'moFrame.logic=DAT_00AC51FC;\n\t'+anchor+'\n\tmoFrame.total=DAT_00AC51FC;')
    change(src,old,new,'sample the existing accumulator at category boundaries without modifying lockstep.')

    # The sender executes full events locally. On a compressed run, the
    # receiver reconstructs all fields except Whom from only the first one.
    anchor='(OutList.First().Data.MegaMission.Target == prevevent.Data.MegaMission.Target) &&'
    change(src,anchor,anchor+'''
                    OutList.First().Data.MegaMission.IsPlanningEvent == prevevent.Data.MegaMission.IsPlanningEvent &&
                    ((!OutList.First().Data.MegaMission.Follow.Is_Valid() && !prevevent.Data.MegaMission.Follow.Is_Valid()) ||
                     (OutList.First().Data.MegaMission.Follow.Is_Valid() &&
                      OutList.First().Data.MegaMission.Follow == prevevent.Data.MegaMission.Follow)) &&''',
        'keep planned orders and follow targets distinct when sending unit group commands.')
    line=next(s for s in text.splitlines() if '"TXT_OUT_OF_SYNC"' in s)
    label=line[line.index('StringTable::'):line.index('), StringTable::')+1]
    change(src,label,'L"The games fell out of sync. This match cannot continue. A sync report was saved."',
           'distinguish divergent game states from a temporary loss of connectivity.')

    # The vendor Build_Number stub returns zero on macOS. Populate the
    # existing join check with the edition number, keeping the packet layout.
    edition=Path('platform/sdl/mo_edition.hpp').read_text()
    build=int(edition.split('#define MO_EDITION_BUILD "')[1].split('"')[0])
    lobby='src/netdlg2.cpp'
    for a in ('packet.PlayerInfo.BuildNumber = Build_Number();',
              'if (Session.GPacket.PlayerInfo.BuildNumber != Build_Number()) { match = false; }'):
        change(lobby,a,a.replace('Build_Number()',str(build)+'u'),
               'use the native edition build in the existing multiplayer compatibility check.')
    lobby_text=Path('vendor/ra2-decomp',lobby).read_text(encoding='latin1')
    label=next(s.strip() for s in lobby_text.splitlines() if 'item = StringTable::LoadString("TXT_MISMATCH"' in s)
    change(lobby,label,'item = L"Game versions or data differ. Use build '+str(build)+' on both Macs.";','explain how to fix a rejected game version or data mismatch.')

# SPDX-License-Identifier: GPL-3.0-or-later
"""Reduce delay between a player's order and its scheduled lockstep tick."""


def integrate(change):
    # Map filenames in the bundled catalog are often longer than 8.3.
    # Use the session's real field lengths so unchanged lobby settings
    # don't look new to the host every time it compares them.
    for name,field,limit in (('file_name','ScenarioFileName',13),
                             ('digest','ScenarioDigest',32)):
        var='_last_scenario_'+name
        change('src/netshare.cpp',f'static char {var}[{limit+1}];',
               f'static char {var}[sizeof(Session.{field})];',
               'keep a full-length local copy of the selected scenario '+name+'.')
        change('src/netshare.cpp',f'{var}[{limit}] = 0;',f'{var}[sizeof({var})-1] = 0;',
               'compare the complete scenario '+name+' during lobby refresh.')
    # On a clean connection the simulation keeps at least three send intervals
    # of orders queued. Five ticks per send at 20 Hz means 750–950 ms before
    # execution. Keep multiple sends in flight and let the existing timing
    # exchange raise MaxAhead on a slower link.
    change('src/netdlg2.cpp', 'Session.FrameSendRate = 5;', '''
            Session.FrameSendRate = Session.CommProtocol==COMM_PROTOCOL_MULTI_E_COMP && !getenv("MO_CNCNET_PAIR")
                    ? (Session.Options.GameSpeed<=1 ? 3 : 2) : 5;''',
           'send local orders more often on both peers while retaining adaptive queue headroom.')
    marker='Session.FrameSendRate = Data.Timing.FrameSendRate;'
    change('src/event.cpp', marker, marker+'''
            if (getenv("MO_LAN_TIMING") && Session.Type==GAME_IPX)
                fprintf(stderr,"mo-network: tick %d send %d ahead %d target %d\\n",::Frame,
                        int(Session.FrameSendRate),int(Session.MaxAhead),int(Session.DesiredFrameRate));''',
           'record the negotiated send interval and input delay during local diagnostics.')

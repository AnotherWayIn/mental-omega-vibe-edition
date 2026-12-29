# SPDX-License-Identifier: GPL-3.0-or-later
"""Give the finished local high-speed view to Metal before the next AI update."""
def integrate(change):
    anchor='drag_select_aborted = false;\n\n\tif (Session.Record || Session.Play)'
    change('src/mainloop.cpp',anchor,'''#if defined(__APPLE__)
    if (!Session.Play && (Session.Type==GAME_NORMAL || Session.Type==GAME_SKIRMISH)) {
        extern void MO_QueueFastView();
        MO_QueueFastView();
    }
#endif
    '''+anchor,'submit a completed tactical view while the engine is running local logic.')

    # An outstanding voice line can hold the outcome for 120 clock ticks.
    # Continue servicing the already-rendered frame during that wait. Keep
    # the voice, the original time limit and all network callbacks intact.
    for decision in ('IsToWin && BorrowedTime.Value() == 0 && (Session.Type != 0 || Blockage <= 0)',
                     'IsToLose && BorrowedTime.Value() == 0'):
        anchor = ('if ('+decision+') {\n'
                  '\t\tCDTimerClass<SystemTimerClass> speech_wait(120);\n'
                  '\t\twhile (FUN_007529E0() && speech_wait.Value() != 0)\n\t\t\tCall_Back();')
        change('src/house.cpp', anchor, anchor.rsplit('\n',1)[0]+''' {
#if defined(__APPLE__)
            extern void MO_CadencePoll();
            MO_CadencePoll();
#endif
            Call_Back();
        }''','present the final view on time while the end-of-game voice line plays.')

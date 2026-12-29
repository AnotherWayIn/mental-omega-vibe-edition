# SPDX-License-Identifier: GPL-3.0-or-later
"""Keep a two-player Tailscale battle at the existing lockstep barrier during an outage."""

def integrate(change):
    def patch(old,new,reason):
        change('src/queue.cpp',old,new,reason)
    marker='static void __fastcall Queue_AI_Multiplayer(void)\n{'
    patch(marker,'''extern "C" int mo_ping_available(void);
extern "C" void mo_recovery_frame(int frame,unsigned crc);
extern "C" int mo_recovery_poll(void);
extern "C" void mo_recovery_finish(void);
static bool MO_Private_Match() {
    return Session.Type==GAME_IPX && mo_ping_available()!=0;
}
'''+marker,'use the private peer socket only in a Tailscale game.')
    marker='DAT_00B04474[Frame & 255] = DAT_00AC51FC;'
    patch(marker,marker+'''
    if (MO_Private_Match()) mo_recovery_frame(Frame,DAT_00AC51FC);''',
          'keep the 256 most recent simulation checksums beside the existing reliable command queue.')
    marker='int reconnect_dlg = 0;'
    patch(marker,marker+'''
    const bool moPaired=!first_time && MO_Private_Match() && net->Num_Connections()==1;
    if (moPaired) {
        // The Mac system timer counts in 16 ms ticks. Retry twice a second.
        resend_delta=31;
        dialog_time=188;
        timeout=18750;
        mo_recovery_finish();
    }''','keep the live world and pending orders for up to five minutes of interrupted connectivity.')
    marker='int fresh = reconnect_dlg == 0;'
    patch(marker,marker+r'''
            if (moPaired && fresh) {
                if (getenv("RA2_NATIVE_NET_LOG"))
                    fprintf(stderr,"mo-recovery paused frame %d sent %d remote %d of %d\n",Frame,my_sent,their[0].recv,their[0].sent);
                // A long suspend may expire both timers in one pass. Give
                // the reactivated interface time to exchange pending packets.
                if (timeout_timer.Value()<625) timeout_timer=625;
            }''','let a woken Mac attempt recovery before evaluating a stale timeout.')
    marker='new_time = timeout_timer->Value() / 60;'
    patch(marker,'''new_time = MO_Private_Match() && reconn ? (timeout_timer->Value()*16+999)/1000 : timeout_timer->Value()/60;''',
          'show seconds remaining on the connection countdown.')
    marker='if (reconn) {\n\t\t\t\t\tint oldest = 0x7FFFFFFF;'
    patch(marker,'''if (reconn && MO_Private_Match()) {
                    _DrawMessage(-1,L"Reconnecting over Tailscale",list);
                    _DrawMessage(-1,L"Keep both games open.",list);
                    _DrawMessage(-1,L"Play resumes when both Macs are in sync.",list);
                    _DrawMessage(-1,L"Check Wi-Fi and Tailscale on both Macs.",list);
                } else '''+marker,'explain automatic recovery on the in-game connection screen.')
    marker='case 0x640:\n\t\t\t\t\tPropose_Kick_Player(window, 0);'
    patch('switch (LOWORD(wparam)) {\n\t\t\t\t'+marker,'''if (MO_Private_Match() && LOWORD(wparam)>=0x640 && LOWORD(wparam)<=0x647) return TRUE;
            switch (LOWORD(wparam)) {
                '''+marker,'prevent dropping a paired player while restoring the match. Leave Game remains available.')
    marker='if (timeout_timer.Value() == 0) {\n\t\t\tif (first_time) {'
    patch(marker,'''if (timeout_timer.Value() == 0) {
            if (first_time || moPaired) {''','end a timed-out private match instead of silently continuing it with a missing player.')
    marker='if (Can_Advance(net, Session.MaxAhead, their, &frame_stall, &count_stall)) {\n\t\t\t\tbreak;\n\t\t\t}'
    patch(marker,r'''const int moReady=moPaired && reconnect_dlg ? mo_recovery_poll() : 1;
            if (moReady<0) {
                Close_Reconnect_Dialog();
                mo_recovery_finish();
                return RC_SCENARIO_MISMATCH;
            }
            if (Can_Advance(net, Session.MaxAhead, their, &frame_stall, &count_stall)) {
                if (moReady) {
                    if (moPaired && reconnect_dlg) {
                        net->Reset_Response_Time(true);
                        mo_recovery_finish();
                        if (getenv("RA2_NATIVE_NET_LOG"))
                            fprintf(stderr,"mo-recovery resumed frame %d sent %d remote %d of %d\n",Frame,my_sent,their[0].recv,their[0].sent);
                    }
                    break;
                }
                // Frame and order counts caught up, still waiting for the
                // other Mac to confirm a common frame on the current path.
                Call_Back();
                continue;
            }''','require the original frame and command gates plus a verified common simulation frame before resuming.')
    patch('Session.ConnectionStats[frame_stall].CommandCountStalls++;',
          'Session.ConnectionStats[count_stall].CommandCountStalls++;',
          'use the player missing commands even when all frame reports arrived.')

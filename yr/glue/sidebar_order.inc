// SPDX-License-Identifier: GPL-3.0-or-later
// A paid mobile waiting for its exit is suspended. A repeat can therefore
// arrive as a no-op resume. Keep late clicks in order behind the ordinary
// automatic PLACE without changing the simulation, build rate or LAN format.
struct MO_FactoryClicks {
    int object;
    int count;
    // Non-negative values are mobile type IDs. A pause has no type ID
    // of its own and must stay between the clicks that surround it.
    enum { Pause = -1 };
    int orders[MAX_EVENTS];
};

static MO_FactoryClicks MO_Clicks[4];
static unsigned MO_Waiting;

static int MO_FactorySlot(RTTIType kind, bool naval)
{
    if (kind == RTTI_INFANTRYTYPE) return 0;
    if (kind == RTTI_UNITTYPE) return naval ? 2 : 1;
    if (kind == RTTI_AIRCRAFTTYPE) return 3;
    return -1;
}

static void MO_ResetOrders()
{
    MO_Waiting = 0;
}

static bool MO_LocalProduction()
{
    return Session.Type == GAME_NORMAL || Session.Type == GAME_SKIRMISH;
}

static MO_FactoryClicks &MO_Defer(int slot, int object)
{
    MO_FactoryClicks &held = MO_Clicks[slot];
    if (!(MO_Waiting & (1u << slot)) || held.object != object) {
        held.object = object;
        held.count = 0;
        MO_Waiting |= 1u << slot;
    }
    return held;
}

// In solo play the normal queue can take orders immediately, right through
// the final multi-tick production step. Only an ignored resume of an already
// paid unit re-links that unit to the same local sidebar slot. Capture it
// for the next automatic exit. Each Shift copy is already one command.
static void MO_RecoverRepeat(FactoryClass *factory, RTTIType kind, int id)
{
    if (!MO_LocalProduction() || Session.Play || !factory || !factory->Has_Completed()) return;
    auto *active = factory->Get_Object();
    if (!active || active->Owner() != PlayerPtr->HeapID) return;
    auto *type = active->Techno_Type_Class();
    const int slot = MO_FactorySlot(kind, type->Naval);
    if (slot < 0 || type != Fetch_Techno_Type(kind, id)) return;
    auto &held = MO_Defer(slot, active->Fetch_ID());
    if (held.count < MAX_EVENTS - 1) held.orders[held.count++] = id;
}

// A pause sent before the protected interval is already ordered ahead
// of the next purchase. Forward the click unchanged so it resumes exactly
// once, even if the pause has not yet reached the local simulation.
static bool MO_PauseInFlight(EventClass const &click, bool latest = false)
{
    const auto matches = [&click, latest](EventClass const &event) {
        if (event.Type != EventClass::SUSPEND && !(latest && (event.Type == EventClass::PRODUCE ||
            event.Type == EventClass::ABANDON || event.Type == EventClass::ABANDON_ALL))) return false;
        return event.ID == click.ID && event.Data.Specific.Type == click.Data.Specific.Type &&
            event.Data.Specific.ID == click.Data.Specific.ID &&
            bool(event.Data.Specific.IsNaval) == bool(click.Data.Specific.IsNaval);
    };
    // OutList contains the most recent local actions. For an explicit
    // Shift cancellation, a newer resume or removal supersedes the pause.
    for (int i = int(OutList.Count) - 1; i >= 0; --i) {
        if (matches(OutList[i])) return OutList[i].Type == EventClass::SUSPEND;
    }
    for (int j = int(DoList.Count) - 1; j >= 0; --j) {
        const auto &event = DoList[j];
        if (!event.IsExecuted && event.Frame >= Frame && matches(event))
            return event.Type == EventClass::SUSPEND;
    }
    return false;
}

// In a LAN match a subsequent type must not overtake a repeat while it is
// in flight. Stage the entire tail for this factory at the end of the build.
// Other factories and unrelated commands still dispatch normally.
static int MO_Destination(EventClass const &event, int &object)
{
    const auto &order = event.Data.Specific;
    const int slot = MO_FactorySlot(order.Type, order.IsNaval);
    if (slot < 0 || Session.Play || (MO_LocalProduction() && event.Type == EventClass::PRODUCE))
        return -1;
    auto *factory = PlayerPtr->Fetch_Factory(order.Type, order.IsNaval, 0);
    auto *active = factory ? factory->Get_Object() : NULL;
    if (!active) return -1;
    // The paid object stops building a tick before the automatic exit.
    // A different purchase on that tick still belongs behind the repeat.
    if (!(MO_Waiting & (1u << slot)) || MO_Clicks[slot].object != active->Fetch_ID()) {
        if (!factory->Is_Building() || factory->Is_On_Hold()) return -1;
        if (active->Techno_Type_Class() != Fetch_Techno_Type(order.Type, order.ID)) return -1;
        // Earliest possible final tick. Include rounding at both ends of
        // the send window. A pending TIMING increase can move a packet
        // behind another MaxAhead plus a send interval and its alignment.
        int ticks = 1 + (FactoryClass::STEP_COUNT - 1 - factory->Completion()) * factory->Build_Rate();
        int window = 1;
        if (!MO_LocalProduction()) {
            const int rate = Session.FrameSendRate > 1 ? Session.FrameSendRate : 1;
            window += Session.MaxAhead + 2 * (rate - 1);
            // Normal IPX matches generate timing updates every 256
            // ticks (queue.cpp). Widen only while one can be in flight.
            // Pre-calculated or non-IPX schedules retain the wide bound.
            if (Session.Type != GAME_IPX || Session.PrecalcMaxAhead ||
                Session.PrecalcDesiredFrameRate || (Frame & 255) <= window)
                window += Session.MaxAhead + 2 * rate;
        }
        if (ticks > window || (!MO_LocalProduction() && MO_PauseInFlight(event)))
            return -1;
    }
    object = active->Fetch_ID();
    return slot;
}

// Reserve the whole mouse gesture before any sound, training flag, or
// progress indicator. Do not turn a Shift order into a partial purchase
// when a large movement command has used the last few outgoing slots.
static bool MO_CanPurchase(RTTIType kind, int id, bool naval)
{
    const int copies = Yr_ProductionCopies();
    if (!MO_Waiting && OutList.Count + copies <= MAX_EVENTS) return true;
    int object = -1;
    const int slot = MO_Destination(EventClass(PlayerPtr->HeapID, EventClass::PRODUCE, kind, id, naval), object);
    if (slot < 0) return OutList.Count + copies <= MAX_EVENTS;
    const auto &held = MO_Clicks[slot];
    return !(MO_Waiting & (1u << slot)) || held.object != object || held.count + copies < MAX_EVENTS;
}

static bool MO_SubmitOrder(EventClass const &event)
{
    int object = -1;
    const int slot = MO_Destination(event, object);
    if (slot < 0) return OutList.Add(event);
    auto &held = MO_Defer(slot, object);
    // Reserve one event for either the exit or a temporary resume.
    if (held.count >= MAX_EVENTS - 1) return false;
    if (event.Type == EventClass::SUSPEND) {
        if (!OutList.Add(event)) return false;
        held.orders[held.count++] = MO_FactoryClicks::Pause;
    } else {
        held.orders[held.count++] = event.Data.Specific.ID;
    }
    return true;
}

static MO_FactoryClicks *MO_PendingOrders(TechnoClass *object)
{
    if (!MO_Waiting || Session.Play || !object || object->Owner() != PlayerPtr->HeapID) return NULL;
    auto *type = object->Techno_Type_Class();
    const int slot = MO_FactorySlot(type->Fetch_RTTI(), type->Naval);
    if (slot < 0 || !(MO_Waiting & (1u << slot))) return NULL;
    if (MO_Clicks[slot].object == object->Fetch_ID()) return &MO_Clicks[slot];
    MO_Waiting &= ~(1u << slot);
    return NULL;
}

// A quick Shift-right-click after a pause can precede its confirmation.
// Send the cancellation and the orders that survive it together, even if
// SUSPEND and ABANDON_ALL will execute in the same packet. No pause from
// the abandoned type should be transferred to the next unit.
static int MO_CancelAfterPause(FactoryClass *factory, TechnoTypeClass const *type, bool all)
{
    if (!all || !factory || !type || !factory->Is_Building() || MO_LocalProduction() || Session.Play) return 0;
    const RTTIType kind = type->Fetch_RTTI();
    const int slot = MO_FactorySlot(kind, type->Naval);
    if (slot < 0) return 0;
    auto *active = factory->Get_Object();
    if (!active || active->Owner() != PlayerPtr->HeapID || active->Techno_Type_Class() != type) return 0;
    const int id = type->Fetch_Heap_ID();
    EventClass cancel(PlayerPtr->HeapID, EventClass::ABANDON_ALL, kind, id, type->Naval);
    if (!MO_PauseInFlight(cancel, true)) return 0;
    auto *held = MO_PendingOrders(active);
    int necessary = 1;
    if (held) {
        bool paused = false;
        for (int i = 0; i < held->count; ++i) {
            const int job = held->orders[i];
            if (job == MO_FactoryClicks::Pause) paused = true;
            else if (job == id) paused = false;
            else ++necessary;
        }
        // A deferred same-type purchase after the pause is a resume.
        if (!paused) return 0;
    }
    if (OutList.Count + necessary > MAX_EVENTS || !OutList.Add(cancel)) return -1;
    if (held) {
        for (int j = 0; j < held->count; ++j) {
            const int job = held->orders[j];
            if (job != id && job != MO_FactoryClicks::Pause)
                OutList.Add(EventClass(PlayerPtr->HeapID, EventClass::PRODUCE, kind, job, type->Naval));
        }
        MO_Waiting &= ~(1u << slot);
    }
    return 1;
}

// A paid unit may be awaiting automatic placement while its next order
// is still local. Cancelling that unpaid order must not refund the paid
// original. The real factory queue precedes our tail on a single removal.
static bool MO_CancelWaiting(FactoryClass *factory, TechnoTypeClass const *type, bool all)
{
    if (!MO_Waiting || !factory || !type) return false;
    const int slot = MO_FactorySlot(type->Fetch_RTTI(), type->Naval);
    if (slot < 0) return false;
    auto *active = factory->Get_Object();
    auto *held = MO_PendingOrders(active);
    if (held != &MO_Clicks[slot]) return false;
    const bool queued = factory->Is_Queued(type);
    if (queued && !all) return false;
    const int id = type->Fetch_Heap_ID();
    // A right click can arrive on the first paused poll before sidebar
    // AI flushes a staged pause. Only the original job owns that pause.
    bool cancelActive = active->Techno_Type_Class() == type;
    if (cancelActive && !all) {
        for (int j = 0; j < held->count; ++j) {
            if (held->orders[j] == id) { cancelActive = false; break; }
        }
    }
    // If an engine command is also needed, never apply only half of a
    // cancellation. The caller gives normal rejection feedback.
    if ((queued || cancelActive) && OutList.Count >= MAX_EVENTS) return false;
    int keep = 0;
    bool removed = false;
    for (int i = 0; i < held->count; ++i) {
        const int order = held->orders[i];
        if (cancelActive && order == MO_FactoryClicks::Pause) continue;
        if (order == id && (!removed || all)) removed = true;
        else held->orders[keep++] = order;
    }
    held->count = keep;
    if (!keep) MO_Waiting &= ~(1u << slot);
    // Shift cancellation still needs the normal command for real jobs.
    return removed && !queued && !cancelActive;
}

// Leave Has_Changed() untouched until the entire release fits. Otherwise
// large movement orders can take the last slot away from a purchase.
static bool MO_CanDispatch(FactoryClass *factory, int extra)
{
    if ((!OutList.Count && !extra) || !factory->Has_Completed()) return true;
    auto *object = factory->Get_Object();
    if (!object || object->Fetch_RTTI() == RTTI_BUILDING) return true;
    auto *held = MO_PendingOrders(object);
    return OutList.Count + 1 + extra + (held ? held->count : 0) <= MAX_EVENTS;
}

static bool MO_CanDispatch(FactoryClass *factory)
{
    return MO_CanDispatch(factory, 0);
}

static void MO_FlushOrders(FactoryClass *factory, bool released)
{
    if (!MO_Waiting || !factory) return;
    if (!released && !factory->Is_On_Hold() && !factory->Is_Suspended()) return;
    auto *object = factory->Get_Object();
    auto *held = MO_PendingOrders(object);
    if (!held) return;
    auto *tech = object->Techno_Type_Class();
    const RTTIType kind = tech->Fetch_RTTI();
    const int slot = MO_FactorySlot(kind, tech->Naval);
    const bool paused = !released && factory->Is_Suspended();
    if (paused && factory->Has_Completed()) return;
    // A lack of credits can stop progress just before the player's
    // pause executes. Wait for that pause so the first queued repeat
    // cannot be mistaken for a resume. Ordinary money stalls still flush.
    if (!released && !paused && factory->Is_On_Hold()) {
        for (int i = 0; i < held->count; ++i) {
            if (held->orders[i] == MO_FactoryClicks::Pause) {
                if (MO_PauseInFlight(EventClass(PlayerPtr->HeapID, EventClass::PRODUCE,
                    kind, tech->Fetch_Heap_ID(), tech->Naval))) return;
                break;
            }
        }
    }
    // A pause already applied to the original needs no replay if it
    // came first. If purchases preceded it, dispatch a temporary resume,
    // those purchases and their pause together, with no build tick between.
    // Later clicks keep their order, including a fast click to resume.
    const int start = paused && held->count && held->orders[0] == MO_FactoryClicks::Pause ? 1 : 0;
    bool restore = false;
    if (paused && !start) {
        // Only our own deferred pause warrants a temporary resume. An
        // external interruption must never generate a second purchase.
        for (int i = 1; i < held->count; ++i) {
            if (held->orders[i] == MO_FactoryClicks::Pause) { restore = true; break; }
        }
    }
    if (OutList.Count + held->count - start + restore > MAX_EVENTS) return;
    const int id = tech->Fetch_Heap_ID();
    if (restore) OutList.Add(EventClass(PlayerPtr->HeapID, EventClass::PRODUCE, kind, id, tech->Naval));
    for (int i = start; i < held->count; ++i) {
        int next = held->orders[i];
        if (next == MO_FactoryClicks::Pause)
            OutList.Add(EventClass(PlayerPtr->HeapID, EventClass::SUSPEND, kind, id, tech->Naval));
        else
            OutList.Add(EventClass(PlayerPtr->HeapID, EventClass::PRODUCE, kind, next, tech->Naval));
    }

    MO_Waiting &= ~(1u << slot);
}

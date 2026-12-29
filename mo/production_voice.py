# SPDX-License-Identifier: GPL-3.0-or-later
"""Keep the announcements for available production and completed units independent."""


def integrate(change):
    # Update_Buildables checks prerequisites before adding an option. Recalc also
    # checks for a compatible factory. A type without one used to be announced,
    # added and immediately removed on every refresh, including factory exits.
    change('src/sidebar.cpp', '''if (!ScenarioInit && type != RTTI_SPECIAL) {
			VoxClass::Play("EVA_NewConstructionOptions");
		}''', r'''if (type != RTTI_SPECIAL) {
			TechnoTypeClass const *choice = Fetch_Techno_Type(type, id);
			if (!choice || !PlayerPtr || !choice->Who_Can_Build_Me(true, false, false, PlayerPtr))
				return false;
			if (!ScenarioInit) {
				if (getenv("MO_EVA_LOG")) fprintf(stderr, "mo-eva f%d add %s\n", Frame, choice->Name());
				VoxClass::Play("EVA_NewConstructionOptions");
			}
		}''', 'use the sidebar retention check before adding or announcing a new production option.')

    change('src/house.cpp', '''if (RadarEventClass::Create(RADAREVENT_UNIT_PRODUCED, builder->Center_Coord().As_Cell())) {
								VoxClass::Play("EVA_UnitReady", -1, -1);
							}''', r'''// Nearby radar markers coalesce even for separate factory exits.
							bool marked = RadarEventClass::Create(RADAREVENT_UNIT_PRODUCED, builder->Center_Coord().As_Cell());
							if (getenv("MO_EVA_LOG")) fprintf(stderr, "mo-eva f%d produced %s radar=%d\n", Frame, tech->Techno_Type_Class()->Name(), (int)marked);
							VoxClass::Play("EVA_UnitReady", 1, -1); // QUEUE at the configured priority''',
           'announce successful local factory exits even when the previous radar marker is still active.')

    change('src/sidebar.cpp', 'VoxClass::Play("EVA_ConstructionComplete");',
           r'''if (getenv("MO_EVA_LOG")) fprintf(stderr, "mo-eva f%d constructed %s tab=%d\n", Frame, pending->Techno_Type_Class()->Name(), ID);
							VoxClass::Play("EVA_ConstructionComplete", 1, -1);''',
           'queue structure and defence completions once, when they become ready for placement.')

    # The player can have four mobile queues (infantry, vehicle, ship, plane)
    # and two structure queues (construction, defence). Keep a burst from
    # all of them, without accumulating an unlimited backlog during dialogue.
    change('src/vox.cpp', 'if (vox != DAT_00B1D4C4) {',
           '''int completionLimit = 0;
		if (a == 1) {
			if (!strcmpi(vox->Name, "EVA_UnitReady")) completionLimit = 4;
			if (!strcmpi(vox->Name, "EVA_ConstructionComplete")) completionLimit = 2;
		}
		if (vox != DAT_00B1D4C4 || completionLimit) {''',
           'allow consecutive production messages while the same line is playing.')
    change('src/vox.cpp', 'if (!found || found->Type != a) {',
           '''bool enqueue = !found || found->Type != a;
			if (!enqueue && completionLimit) {
				int pending = 0;
				for (VoxNode *n = found; n; n = (VoxNode *)n->FUN_004073E0()) {
					if (n->Vox == vox) ++pending;
				}
				enqueue = pending < completionLimit;
			}
			if (enqueue) {''',
           'retain simultaneous factory completions while preserving speech priority and interruption rules.')

    old = 'PlayIndex(FindVox(name), a, b);'
    change('src/vox.cpp', old, r'''if (getenv("MO_EVA_LOG")) fprintf(stderr, "mo-eva f%d request %s\n", Frame, name);
		''' + old, 'trace named EVA requests separately from successful playback.')
    old = 'if (AudioStreamerPlayWAV(DAT_00B1D4CC, name, 1)) {'
    change('src/vox.cpp', old, old + r'''
			if (getenv("MO_EVA_LOG")) fprintf(stderr, "mo-eva f%d play %s %s\n", Frame, vox->Name, name);''',
           'report the voice file only after the audio streamer accepted playback.')

    # Resolve the selected building before placement can turn it into a wall
    # overlay or attach it to the host of an upgrade.
    old = 'builder->Transmit_Message(RADIO_HELLO, tech);'
    change('src/house.cpp', old, '''extern int MO_BuildingSlam(int,int);
					int slam = Rule->BuildingSlam;
					if (PlayerPtr == this && tech->Fetch_RTTI() == RTTI_BUILDING)
						slam = MO_BuildingSlam(tech->Techno_Type_Class()->Fetch_Heap_ID(), slam);
					''' + old, 'resolve the placement effect from the completed structure before conversion.')
    change('src/house.cpp', 'VocClass::PlayGlobal(Rule->BuildingSlam, 1.0f, 0x2000);',
           'VocClass::PlayGlobal(slam, 1.0f, 0x2000);', 'respect building placement cues and silent mission overrides.')

    # soundmd.ini defines a second, positional layer for some factory exits
    # and a placement effect for buildings. Their samples are in audio01,
    # distinct from the base sound archive and from the EVA voice streams.
    change('hdr/audbag.h', 'unsigned Reserved;', '''unsigned Reserved;
        int BaseSampleCount;
        CCFileClass *ProductionBag;''', 'track the additional production samples without renumbering the base sound bank.')
    bag = 'src/wpaudio/audbag.cpp'
    declaration = 'AudioIDXData * __fastcall AudioIDXData::Create(char const * filename, char const * path)'
    change(bag, declaration, r'''static void MO_AddProductionSamples(AudioIDXData *base)
{
    // All variants of the four CreateSound events, plus BuildingSlam.
    static const char *const names[] = {
        "vcent2crea", "vcycswia", "vmegacrea", "vmegacreb", "vmegacrec", "vsyckcrea",
        "umoplace", "bmakefoehn"
    };
    AudioIDXData *extra = AudioIDXData::Create("audio01", NULL);
    if (!extra) return;
    int bytes = extra->BagFile->Size();
    AudioIDXEntry selected[sizeof(names) / sizeof(names[0])];
    int count = 0;
    for (int i = 0; i < (int)(sizeof(names) / sizeof(names[0])); ++i) {
        if (base->FindSampleIndex(names[i]) >= 0) continue;
        int id = extra->FindSampleIndex(names[i]);
        if (id < 0) continue;
        AudioIDXEntry const &sample = extra->Samples[id];
        if (sample.Offset < 0 || sample.Size <= 0 || bytes < sample.Size || sample.Offset > bytes - sample.Size) continue;
        selected[count++] = sample;
    }
    if (count) {
        AudioIDXEntry *merged = new AudioIDXEntry[base->SampleCount + count];
        memcpy(merged, base->Samples, base->SampleCount * sizeof(*merged));
        memcpy(merged + base->SampleCount, selected, count * sizeof(*merged));
        delete[] base->Samples;
        base->Samples = merged;
        base->SampleCount += count;
        base->ProductionBag = extra->BagFile;
        extra->BagFile = NULL;
    }
    extra->Destroy();
}

''' + declaration, 'load the supplied mod creation and placement samples when available.')
    sort = 'qsort(idx->Samples, idx->SampleCount, sizeof(AudioIDXEntry), (int (__cdecl *)(void const *, void const *))stricmp);'
    change(bag, sort, sort + '''
    idx->BaseSampleCount = idx->SampleCount;
    if (!stricmp(filename, "audio")) MO_AddProductionSamples(idx);''',
           'retain a sorted primary index and append only the missing production effects.')
    change(bag, 'if (Samples) {\n\t\tdelete Samples;\n\t}', '''delete[] Samples;
    delete ProductionBag;''', 'release both audio sources when the sound system shuts down.')
    change(bag, 'bsearch(name, Samples, SampleCount,', 'bsearch(name, Samples, BaseSampleCount,',
           'binary search only the sorted original samples.')
    change(bag, 'return -1;\n}\n\n// FUNCTION: GAMEMD 0x00401600', '''for (int i = BaseSampleCount; i < SampleCount; ++i) {
        if (!stricmp(name, Samples[i].Name)) return i;
    }
    return -1;
}

// FUNCTION: GAMEMD 0x00401600''', 'resolve supplementary creation sounds by name.')
    change(bag, 'CurrentSampleFile = (RawFileClass *)BagFile;',
           'CurrentSampleFile = (RawFileClass *)(index < BaseSampleCount ? BagFile : ProductionBag);',
           'stream each production sample from the bank that owns its offset.')
    change('src/wpaudio/audcache.cpp', '#include "audcache.h"', '#include "audcache.h"\n#include <stdlib.h>\n#include <stdio.h>',
           'include the diagnostic declarations for the production audio cache.')
    change('src/wpaudio/audcache.cpp', 'item->valid = 1;', r'''item->valid = 1;
            if (id >= cache->bag->BaseSampleCount && getenv("MO_EVA_LOG"))
                fprintf(stderr, "mo-audio production sample %s cached %d bytes\n", cache->bag->GetSampleName(id), cache->bag->GetSampleSize(id));''',
           'log the additional sample only after the native playback cache accepts its bytes.')

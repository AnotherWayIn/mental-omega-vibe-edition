// SPDX-License-Identifier: GPL-3.0-or-later
    // Only in the temporary trace host. Keep the data SDL actually accepted
    // including the resource generation it belongs to, even on a reused frame.
    struct VibeSubmission {
        SDL_GPURenderState *pass=nullptr;
        uint64_t generation=0;
        Params bytes{};
        bool matches(SDL_GPURenderState *p,uint64_t g,const Params &expected) const {
            return p && pass==p && generation==g && !memcmp(&bytes,&expected,sizeof(bytes));
        }
    } vibeBase,vibeField,vibeRoof;
    bool vibeUpload(SDL_GPURenderState *pass,Uint32 slot,const Params *data,Uint32 size) {
        if (!SDL_SetGPURenderStateFragmentUniforms(pass,slot,data,size)) return false;
        static const bool observe=getenv("MO_FROZEN_DRAW")!=nullptr;
        if (observe) {
            auto &record=pass==state ? vibeBase : pass==atlas.fieldState ? vibeField : vibeRoof;
            record.pass=nullptr;
            if (slot==0 && data && size==sizeof(Params)) {
                memcpy(&record.bytes,data,size);
                record.pass=pass;
                record.generation=atlas.generation;
            }
        }
        return true;
    }
    // A normal region submits the current field followed by the roof, a
    // sidebar-only region submits just the field. Count successful draws.
    struct VibeWatch {
        SDL_GPURenderState *first=nullptr,*second=nullptr;
        int count=0;
        bool valid=true;
        void note(SDL_GPURenderState *pass,bool ok) {
            if (!first) return;
            valid=valid && ok && count<2 && pass==(count==0 ? first : second);
            ++count;
        }
        bool done() const { return valid && count==(second ? 2 : 1); }
    } vibeWatch;

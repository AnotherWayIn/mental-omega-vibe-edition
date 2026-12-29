// SPDX-License-Identifier: GPL-3.0-or-later
// From mo/release100: clang++ -std=c++17 -O3 ../graphics19/pack.cpp -lcompression -o pack
// ./pack actors.sjf painted.src [vehicles.src]
// ./pack --verify actors.sjf [painted.src [vehicles.src]]
#include <compression.h>
#include <fcntl.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>
#include <algorithm>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <memory>
#include <set>
#include <stdexcept>
#include <string>
#include <vector>

using namespace std;
using Bytes = vector<uint8_t>;
constexpr uint32_t voxel = 0x80000000u;
constexpr auto format = COMPRESSION_LZ4;
struct Header { char magic[8] = "SJFRM01"; uint32_t count = 0, reserved = 0; };
struct Entry {
    char name[24];
    uint32_t stage;
    uint16_t w,h;
    uint32_t offset,bytes;
    size_t size() const { return size_t(w)*h*4; }
    string key() const { return string(name)+":"+to_string(stage); }
    bool operator<(const Entry &b) const {
        int cmp = memcmp(name,b.name,24);
        return cmp < 0 || (!cmp && stage < b.stage);
    }
    void check() const {
        if (!name[0] || name[23] || !w || !h || size() > 256u*1024*1024)
            throw runtime_error("Missing name or invalid dimensions");
        for (size_t i=strlen(name)+1; i<24; ++i)
            if (name[i]) throw runtime_error("Invalid name padding in "+key());
    }
};
static_assert(sizeof(Header)==16 && sizeof(Entry)==40 && offsetof(Entry,offset)==32);

// Source records can exceed 4 GiB in total. Retain only a pointer to each
// frame while sorting and process a single full-resolution RGBA at a time.
struct Mapping {
    const uint8_t *base;
    size_t size;
    explicit Mapping(const string &name) {
        int fd = open(name.c_str(),O_RDONLY);
        if (fd<0) throw runtime_error("Cannot open "+name);
        struct stat st{};
        if (fstat(fd,&st) || st.st_size<=0) {
            close(fd);
            throw runtime_error("Empty or unreadable "+name);
        }
        size = st.st_size;
        base = static_cast<const uint8_t *>(mmap(nullptr,size,PROT_READ,MAP_PRIVATE,fd,0));
        close(fd);
        if (base==MAP_FAILED) throw runtime_error("Unable to map "+name);
    }
    ~Mapping() { munmap(const_cast<uint8_t *>(base),size); }
    Mapping(const Mapping &) = delete;
};

struct Frame { Entry info; const uint8_t *rgba; };
struct Sources {
    vector<unique_ptr<Mapping>> files;
    vector<Frame> frames;
    void add(const string &name, bool isVoxel) {
        files.emplace_back(make_unique<Mapping>(name));
        const auto &file = *files.back();
        for (size_t pos=0; pos<file.size; ) {
            if (file.size-pos<32) throw runtime_error("Short record in "+name);
            Entry e{};
            memcpy(&e,file.base+pos,32);
            pos += 32;
            e.check();
            if (e.stage & voxel || file.size-pos<e.size()) throw runtime_error("Bad source "+e.key());
            if (isVoxel) e.stage |= voxel;
            frames.push_back({e,file.base+pos});
            pos += e.size();
        }
    }
    void order() {
        sort(frames.begin(),frames.end(),[](const auto &a,const auto &b){return a.info<b.info;});
        for (size_t i=1;i<frames.size();++i)
            if (!(frames[i-1].info < frames[i].info))
                throw runtime_error("Duplicate source key "+frames[i].info.key());
    }
};

static void premultiply(const Frame &f, Bytes &out) {
    out.resize(f.info.size());
    for (size_t i=0;i<out.size();i+=4) {
        unsigned a = f.rgba[i+3];
        for (int k=0;k<3;++k) out[i+k] = (unsigned(f.rgba[i+k])*a+127)/255;
        out[i+3] = a;
    }
}

static void pack(const string &name,const vector<Frame> &frames) {
    Header header;
    size_t pos = sizeof(Header)+frames.size()*sizeof(Entry);
    if (frames.empty() || pos>UINT32_MAX) throw runtime_error("Invalid directory size");
    header.count = uint32_t(frames.size());
    vector<Entry> directory;
    Bytes raw, encoded, scratch(compression_encode_scratch_buffer_size(format));
    ofstream out(name,ios::binary|ios::trunc);
    out.exceptions(ios::failbit|ios::badbit);
    out.seekp(pos);
    for (const auto &f : frames) {
        Entry e = f.info;
        premultiply(f,raw);
        encoded.resize(raw.size()+raw.size()/128+65536);
        size_t n = compression_encode_buffer(encoded.data(),encoded.size(),raw.data(),raw.size(),
                                             scratch.data(),format);
        if (!n || pos+n>UINT32_MAX) throw runtime_error("LZ4 failed or pack exceeds 4 GiB at "+e.key());
        e.offset = uint32_t(pos);
        e.bytes = uint32_t(n);
        directory.push_back(e);
        out.write(reinterpret_cast<const char *>(encoded.data()),n);
        pos += n;
    }
    out.seekp(0);
    out.write(reinterpret_cast<const char *>(&header),sizeof header);
    out.write(reinterpret_cast<const char *>(directory.data()),directory.size()*sizeof(Entry));
    out.close();
}

static void verify(const string &name,const vector<Frame> &frames,bool compare) {
    Mapping file(name);
    Header header, expected;
    if (file.size<sizeof header) throw runtime_error("Short header");
    memcpy(&header,file.base,sizeof header);
    size_t pos = sizeof header + size_t(header.count)*sizeof(Entry);
    if (memcmp(header.magic,expected.magic,8) || header.reserved || !header.count || pos>file.size)
        throw runtime_error("Bad pack header");
    if (!frames.empty() && header.count!=frames.size())
        throw runtime_error("Record count mismatch, expected "+to_string(frames.size())+
                            ", found "+to_string(header.count));
    Bytes decoded, expectedBytes, scratch(compression_decode_scratch_buffer_size(format));
    size_t counts[2]{}, raw=0, empty=0;
    set<string> images[2], visible[2];
    Entry previous{};
    for (size_t i=0;i<header.count;++i) {
        Entry e;
        memcpy(&e,file.base+sizeof header+i*sizeof e,sizeof e);
        e.check();
        if (!(previous<e) || e.offset!=pos || !e.bytes || e.bytes>file.size-pos)
            throw runtime_error("Invalid ordering or payload extent at "+e.key());
        if (!frames.empty() && memcmp(&frames[i].info,&e,32))
            throw runtime_error("Missing or mismatched source frame "+frames[i].info.key());
        // Allow an extra byte to distinguish an oversized decode from an exact fit.
        decoded.resize(e.size()+1);
        auto n = compression_decode_buffer(decoded.data(),decoded.size(),file.base+pos,e.bytes,
                                           scratch.data(),format);
        if (n!=e.size()) throw runtime_error("Wrong LZ4 output size "+e.key());
        if (compare) {
            premultiply(frames[i],expectedBytes);
            if (memcmp(expectedBytes.data(),decoded.data(),n))
                throw runtime_error("Pixel mismatch "+e.key());
        }
        bool ink=false;
        for (size_t p=3;p<n;p+=4) if (decoded[p]) {ink=true;break;}
        int kind = !!(e.stage & voxel);
        ++counts[kind];
        images[kind].insert(e.name);
        if (ink) visible[kind].insert(e.name);
        else if (++empty<=10) printf("Transparent %s\n",e.key().c_str());
        previous=e;
        raw += n;
        pos += e.bytes;
    }
    if (pos!=file.size) throw runtime_error("Trailing data in pack");
    for (int kind=0;kind<2;++kind) {
        printf("%s %zu images, %zu records, %zu empty images\n",kind?"VXL":"SHP",
               images[kind].size(),counts[kind],images[kind].size()-visible[kind].size());
        for (const auto &image:images[kind])
            if (!visible[kind].count(image)) printf("Empty image %s\n",image.c_str());
    }
    printf("%u frames, %zu transparent, %zu raw RGBA bytes, %zu packed bytes. %s\n",
           header.count,empty,raw,pos,frames.empty()?"No source comparison.":
           compare?"No missing frames or pixel mismatches.":"All input frame headers present.");
}

int main(int argc,char **argv) {
    const bool check = argc>1 && string(argv[1])=="--verify";
    int first = check ? 2:1;
    if (argc<first+(check?1:2) || argc>first+3) {
        fprintf(stderr,"Usage: pack [--verify] actors.sjf [painted.src [vehicles.src]]\n");
        return 2;
    }
    string name=argv[first], tmp=name+".part";
    try {
        auto start=chrono::steady_clock::now();
        Sources sources;
        for (int i=first+1;i<argc;++i) sources.add(argv[i],i==first+2);
        sources.order();
        if (!check) pack(tmp,sources.frames);
        verify(check?name:tmp,sources.frames,check && !sources.frames.empty());
        if (!check && rename(tmp.c_str(),name.c_str())) throw runtime_error("Cannot publish pack");
        printf("PASS %s in %.2f s\n",name.c_str(),chrono::duration<double>(chrono::steady_clock::now()-start).count());
    } catch (const exception &error) {
        fprintf(stderr,"Pack error: %s\n",error.what());
        return 1;
    }
}

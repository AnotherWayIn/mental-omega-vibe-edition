// SPDX-License-Identifier: GPL-3.0-or-later
// Run via save_test.py. Exercise the real storage implementation and path
// overlay. Inject errors only in this test translation unit, at real I/O calls.
#include <cerrno>
#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <iterator>
#include <unistd.h>

#define CHECK(expr) do { if (!(expr)) { \
    std::cerr << "save_test.cpp line " << __LINE__ << " failed " #expr << '\n'; \
    std::exit(1); \
} } while (0)

enum class Fault { none, create, write, flush, sync, close, publish, fullOnWrite, fullOnSync };
static Fault fault;
static unsigned writes, closes, renames;
static FILE *writer;

static bool fail_once(Fault at, int error = EIO)
{
    if (fault != at) return false;
    fault = Fault::none;
    errno = error;
    return true;
}
static int test_mkstemp(char *path) { return fail_once(Fault::create) ? -1 : mkstemp(path); }
static size_t test_fwrite(const void *p, size_t size, size_t n, FILE *f)
{
    ++writes;
    writer = f;
    if (fail_once(Fault::fullOnWrite, ENOSPC)) return 0;
    return fwrite(p, size, fail_once(Fault::write) ? n / 2 : n, f);
}
static int test_fflush(FILE *f) { return fail_once(Fault::flush) ? EOF : fflush(f); }
static int test_fsync(int fd)
{
    // Buffered writes may succeed before the filesystem reports a full disk.
    if (fail_once(Fault::fullOnSync, ENOSPC) || fail_once(Fault::sync)) return -1;
    return fsync(fd);
}
static int test_fclose(FILE *f)
{
    if (f != writer) return fclose(f);
    ++closes;
    writer = nullptr;
    int result = fclose(f);
    return fail_once(Fault::close) ? EOF : result;
}
static int test_rename(const char *from, const char *to)
{
    ++renames;
    CHECK(writer == nullptr);
    CHECK(std::filesystem::path(from).parent_path() == std::filesystem::path(to).parent_path());
    return fail_once(Fault::publish) ? -1 : rename(from, to);
}

#define mkstemp test_mkstemp
#define fwrite test_fwrite
#define fflush test_fflush
#define fsync test_fsync
#define fclose test_fclose
#define rename test_rename
#include "../../port/src/storage.cpp"
#undef mkstemp
#undef fwrite
#undef fflush
#undef fsync
#undef fclose
#undef rename

// No engine, app or user data. Fail if an unimplemented import is reached.
void ra2port::progress_count(const char *, const char *) { CHECK(false); }
static int loads;
extern "C" {
int ra2port_original_save_mode, ra2port_original_write_mode;
const unsigned ra2port_original_layout_count = 1;
void ra2port_original_load_begins() { ++loads; }
HRESULT CoCreateInstance(const GUID *, IUnknownPort *, DWORD, const GUID *, void **) { return E_NOTIMPL; }
}

namespace fs = std::filesystem;
using Bytes = std::vector<uint8_t>;
static const GUID props_id = { 0x190, 1, 2, {} };
static const PropSpec prop = {1, 42};
static const wstr slot = ascii_w("Saves\\Mission.SAV");
static const fs::path disk = "overlay/Saves/Mission.SAV";

static Bytes read_bytes(const fs::path &path)
{
    std::ifstream f(path, std::ios::binary);
    CHECK(f.good());
    return {std::istreambuf_iterator<char>(f), std::istreambuf_iterator<char>()};
}

static void check_disk(const Bytes &expected)
{
    CHECK(fs::is_empty("data"));
    CHECK(fs::exists(disk) == !expected.empty());
    if (!expected.empty()) CHECK(read_bytes(disk) == expected);
    for (const auto &entry : fs::recursive_directory_iterator("overlay"))
        CHECK(entry.is_directory() || entry.path() == disk);
    CHECK(!writer && writes == closes);
}

static Storage *create(const wstr &name = slot, DWORD mode = 0x1012)
{
    void *p = nullptr;
    CHECK(StgCreateDocfile(name.c_str(), mode, 0, &p) == S_OK && p);
    return static_cast<Storage *>(p);
}

static void put(Storage *s, const char *name, const Bytes &bytes)
{
    void *p = nullptr;
    CHECK(s->CreateStream(ascii_w(name).c_str(), 0x1012, 0, 0, &p) == S_OK);
    auto *stream = static_cast<Stream *>(p);
    ULONG n;
    CHECK(stream->Write(bytes.data(), bytes.size(), &n) == S_OK && n == bytes.size());
    CHECK(stream->Commit(0) == S_OK && stream->Release() == 0);
}

static void get(Storage *s, const char *name, const Bytes &expected)
{
    void *p = nullptr;
    CHECK(s->OpenStream(ascii_w(name).c_str(), nullptr, 0x10, 0, &p) == S_OK);
    auto *stream = static_cast<Stream *>(p);
    Bytes bytes(expected.size() + 1);
    ULONG n;
    CHECK(stream->Read(bytes.data(), bytes.size(), &n) == S_FALSE && n == expected.size());
    bytes.resize(n);
    CHECK(bytes == expected && stream->Release() == 0);
}

static PropertyStorage *metadata(Storage *s, int value)
{
    void *p = nullptr;
    CHECK(s->QueryInterface(&IID_IPropertySetStorage, &p) == S_OK);
    auto *sets = static_cast<PropertySetStorage *>(p);
    CHECK(sets->Create(props_id, nullptr, 0, 0x1012, &p) == S_OK);
    sets->Release();
    auto *properties = static_cast<PropertyStorage *>(p);
    PropVariant v{};
    v.vt = VT_I4;
    v.lVal = value;
    CHECK(properties->WriteMultiple(1, &prop, &v, 0) == S_OK);
    CHECK(properties->Commit(0) == S_OK);
    return properties;
}

static Storage *stage(uint8_t tag)
{
    Storage *s = create();
    metadata(s, tag)->Release();
    put(s, "Scenario Description", {tag, 0, 0, 0});
    put(s, "CONTENTS", Bytes(8193, tag)); // CFB regular stream plus several mini streams
    put(s, "MO Routes", Bytes(135, tag));
    put(s, "MO Foundations", {1, 0, 0, 0});
    put(s, "MO Ore", Bytes(71, tag));
    return s;
}

static void roundtrip(uint8_t tag, bool legacy)
{
    const Bytes before = read_bytes(disk);
    CHECK(ra2port_port_written_compound(disk.c_str()) == !legacy);
    if (legacy) CHECK(!memcmp(before.data(), "RA2NSTG2", 8));
    for (DWORD mode : {0x12, 0x20}) { // Get_Savefile_Info and Load_Game
        void *p = nullptr;
        CHECK(StgOpenStorage(ascii_w("saves\\MISSION.sav").c_str(), nullptr, mode, nullptr, 0, &p) == S_OK);
        auto *s = static_cast<Storage *>(p);
        CHECK(ra2port_original_save_mode == !legacy && ra2port_port_save_version == (legacy ? 2 : 0));
        int prior_loads = loads;
        get(s, "Scenario Description", {tag, 0, 0, 0});
        CHECK(loads == prior_loads);
        if (mode == 0x20) {
            get(s, "CONTENTS", Bytes(8193, tag));
            CHECK(loads == prior_loads + !legacy);
            get(s, "MO Routes", Bytes(135, tag));
            get(s, "MO Foundations", {1, 0, 0, 0});
            get(s, "MO Ore", Bytes(71, tag));
        }
        // Only the old container includes property sets. CFB uses summary streams.
        CHECK(s->props.Open(props_id, 0x12, &p) == (legacy ? S_OK : STG_E_FILENOTFOUND));
        if (legacy) {
            auto *ps = static_cast<PropertyStorage *>(p);
            PropVariant v{};
            CHECK(ps->ReadMultiple(1, &prop, &v) == S_OK && v.vt == VT_I4 && v.lVal == tag);
            ps->Release();
        }
        CHECK(s->DestroyElement(ascii_w("MO Ore").c_str()) == S_OK);
        CHECK(s->Commit(0) == S_OK && s->Release() == 0);
        CHECK(!ra2port_original_save_mode && !ra2port_port_save_version);
        check_disk(before); // Sessions opened for read/summary never write back.
    }
}

static void failures(const Bytes &old)
{
    unsigned started = writes;
    Storage *s = create();
    auto *ps = metadata(s, 17);
    put(s, "CONTENTS", {0xff}); // interrupted Put_All
    CHECK(s->Release() == 1);
    CHECK(ps->Release() == 0); // last reference may belong to the property set
    CHECK(writes == started && !ra2port_original_write_mode);
    check_disk(old);
    CHECK(stage('X')->Release() == 0); // late failure before the root Commit
    CHECK(writes == started);
    check_disk(old);

    for (Fault error : {Fault::create, Fault::write, Fault::flush, Fault::sync, Fault::close,
                        Fault::publish, Fault::fullOnWrite, Fault::fullOnSync}) {
        s = stage('Z');
        auto *last = metadata(s, 'Z');
        fault = error;
        CHECK(s->Commit(0) == E_FAIL);
        CHECK(fault == Fault::none); // a retry on Release would now succeed
        check_disk(old);
        started = writes;
        CHECK(s->Release() == 1 && last->Release() == 0);
        CHECK(writes == started && !ra2port_original_write_mode);
        check_disk(old);
    }
}

static void exercise(bool legacy)
{
    CHECK(setenv("RA2_NATIVE_TEST_PORT_SAVE", legacy ? "1" : "0", 1) == 0);
    failures({});
    Storage *s = stage('A');
    check_disk({});
    CHECK(s->Commit(0) == S_OK);
    const Bytes first = read_bytes(disk);
    CHECK(s->Release() == 0 && !ra2port_original_write_mode);
    roundtrip('A', legacy);
    failures(first);
    roundtrip('A', legacy);
    s = stage('B');
    check_disk(first);
    unsigned published = renames;
    CHECK(s->Commit(0) == S_OK && renames == published + 1);
    CHECK(read_bytes(disk) != first);
    put(s, "CONTENTS", {0xff}); // post-commit edits need another explicit commit
    CHECK(s->Release() == 0 && renames == published + 1);
    roundtrip('B', legacy);
    std::cout << (legacy ? "RA2NSTG2" : "CFB")
              << " save, load, overwrite, full disk, rollback and late release passed\n";
}

static void guards()
{
    void *p = nullptr;
    CHECK(StgCreateDocfile(slot.c_str(), 0x12, 0, &p) == STG_E_FILEALREADYEXISTS && !p);
    const Bytes before = read_bytes(disk);
    Storage *s = create();
    put(s, "CONTENTS", Bytes(8 * 1024 * 1024, 0x41)); // exceeds the writer's FAT capacity
    CHECK(s->Commit(0) == E_FAIL && s->Release() == 0);
    check_disk(before);

    // Simulate an original save appearing while a port save is being written.
    s = stage('C');
    Bytes original = before;
    size_t mark = (1 + le32(original.data() + 48)) * 512 + 96;
    CHECK(mark + 4 <= original.size() && le32(original.data() + mark) == kPortMark);
    memset(original.data() + mark, 0, 4);
    std::ofstream(disk, std::ios::binary).write(reinterpret_cast<const char *>(original.data()), original.size());
    CHECK(s->Commit(0) == E_FAIL && s->Release() == 0);
    CHECK(StgCreateDocfile(slot.c_str(), 0x1012, 0, &p) == STG_E_ACCESSDENIED && !p);
    check_disk(original);

    CHECK(fs::remove(disk));
    auto *first = create(slot, 0x12);
    auto *other = create(slot, 0x12);
    put(first, "CONTENTS", Bytes(5097, 'D'));
    put(other, "CONTENTS", Bytes(5097, 'E'));
    CHECK(first->Commit(0) == S_OK && first->Release() == 0);
    const Bytes winner = read_bytes(disk);
    CHECK(other->Commit(0) == E_FAIL && other->Release() == 0);
    check_disk(winner);
    std::cout << "Oversize, original protection and exclusive creation passed\n";
}

static void first_nested_save()
{
    CHECK(setenv("RA2_NATIVE_TEST_PORT_SAVE", "0", 1) == 0);
    CHECK(!fs::exists("overlay/Saves"));
    auto *first = stage('N');
    CHECK(first->Commit(0) == S_OK && first->Release() == 0);
    char path[1024];
    host_path("saves\\mission.sav", path, sizeof path);
    CHECK(!host_path_missing() && path == fs::absolute(disk));
    roundtrip('N', false);
    const Bytes bytes = read_bytes(disk);
    // An existing folder must retain its spelling. Resolving it for write
    // already refreshed the overlay root. Only the data root needs relisting.
    host_path_write("SAVES\\MISSION.sav", path, sizeof path);
    CHECK(path == fs::absolute(disk));
    unsigned long listings = fs_op_count(FS_LIST);
    host_path("another.sav", path, sizeof path);
    CHECK(host_path_missing() == 2 && fs_op_count(FS_LIST) == listings + 1);
    check_disk(bytes);
    CHECK(fs::remove(disk));
    std::cout << "First nested save reload and existing directory cache passed\n";
}

int main()
{
    CHECK(fs::create_directory("data") && fs::create_directory("overlay"));
    set_data_dir(fs::absolute("data").c_str());
    set_write_dir(fs::absolute("overlay").c_str());
    first_nested_save();
    exercise(true);
    CHECK(fs::remove(disk));
    exercise(false);
    guards();
}

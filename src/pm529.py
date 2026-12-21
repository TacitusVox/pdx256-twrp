# SPDX-License-Identifier: GPL-3.0-or-later
"""Source overlays for TeamWin 14.1 on the XQ-FS72 .265 recovery trial.

The manager is a real TWPartitionManager. It owns a private, worker-local
catalog of real TWPartitions. Only the seven R5.1f rows have a parser entry.
Ordinary fstab side effects and general kernel mounts are absent here.
The external backend alone can construct a checked, read-only slot A map.
"""
from hashlib import sha256
from pathlib import Path
import stat
import port526 as base

SOURCE_HASHES = {
    'partitionmanager.cpp': 'd50a547e2d88a49d6d40d13d4d40cc3a7c919af1c06707b2c70766669e5831bb',
    'partition.cpp': 'b915300d76358ec2b41b3cb8c50fd5a0f735cd03c6cf3ecfd6389ce3e0795d94',
    'partitions.hpp': '8767be3d579a1765de8ac478ded6befd8913524faaa962b8ef5a90fe6b9f1f59',
    'twrp-functions.cpp': '784d79045db13cb503e944e58f2f34dc9e27a64ea880885da04a7b6f0a310466',
}
OVERLAY_HASHES = {'partitions.hpp': 'fb47ca5074515eb4dd69c26e3719ea34d9734bacd23a6b7dc6153e6c8c329542', 'partition.cpp': '16a79aa214984db6bca01649a7203e838d12ea5b63a559c2598c940f53a666b2', 'partitionmanager.cpp': 'f6023016532a5c7d1fe1630c693c7f55129aca69071476bc79e4f8704e41eba1'}
MARKER = 'PDX529 TeamWin manager'
TW_HEADER = '909a42fada1f681a5b7805f520e3347ac4851e308a82fc0bc3e2693bbc2ad48d'
FSTAB_SHA256 = '212af244ee64033720381d13ae9a0d729d14c15198211b0e58be3ecdda8f5cd5'
FSTAB = b"""# Recovery fstab v2. No userdata, metadata, misc or physical flash targets.
# ro,noload requests no journal replay. TWRP can still act beyond this list.
system       /system       ext4 ro,noload wait,slotselect,avb=vbmeta_system,logical
system_ext   /system_ext   ext4 ro,noload wait,slotselect,avb=vbmeta_system,logical
product      /product      ext4 ro,noload wait,slotselect,avb=vbmeta_system,logical
vendor       /vendor       ext4 ro,noload wait,slotselect,avb=vbmeta,logical
vendor_dlkm  /vendor_dlkm  ext4 ro,noload wait,slotselect,avb=vbmeta,logical
system_dlkm  /system_dlkm  ext4 ro,noload wait,slotselect,avb=vbmeta,logical
odm          /odm          ext4 ro,noload wait,slotselect,avb=vbmeta,logical
"""
_NAMES = ('system','system_ext','product','vendor','vendor_dlkm','system_dlkm','odm')
_PREFIX = '// Changes 2026-12-20, PDX256 R5.29. Read-only TeamWin partition trial. GPL-3.0-or-later.\n'
_HEADER = """
// Cross-translation-unit hooks. Never receive or return a kernel path.
bool pdx529_parsing(const TWPartition*, const char*) noexcept;
bool pdx529_attach(TWPartition*) noexcept;
bool pdx529_verify(TWPartition*) noexcept;
bool pdx529_release(TWPartition*) noexcept;
"""

# The driver uses the actual upstream classes. No alterations to class layout.
_MANAGER = r"""
namespace {
constexpr const char* pdx529_names[] = { ___NAMES___ };
constexpr const char* pdx529_rows[] = {
___ROWS___
};
constexpr unsigned pdx529_count = 7;
static_assert(sizeof(pdx529_rows) / sizeof(*pdx529_rows) == pdx529_count, "fstab");
static_assert(sizeof(pdx529_names) / sizeof(*pdx529_names) == pdx529_count, "names");
}

// Only this worker holds the selected row and the one-shot read-only callbacks.
// The global TeamWin PartitionManager and all other objects are never authorized.
class Pdx529Scope final {
public:
    TWPartition rows[pdx529_count];
    TWPartitionManager manager;
    const pdx::TwOps* ops = nullptr;
    unsigned parsing = pdx529_count;
    unsigned index = pdx529_count;
    enum class Phase { empty, loading, failed, ready, attach, running, verify, release, done };
    Phase phase = Phase::empty;
    bool mounted = false;

    Pdx529Scope() = default;
    Pdx529Scope(const Pdx529Scope&) = delete;
    Pdx529Scope& operator=(const Pdx529Scope&) = delete;

    bool check(unsigned selected = pdx529_count) {
        if (manager.Fstab_Processed() != 7 || manager.Get_Active_Slot_Suffix() != "_a") return false;
        std::vector<PartitionList> entries;
        entries.reserve(pdx529_count);
        manager.Get_Partition_List("mount", &entries);
        if (entries.size() != pdx529_count || manager.Find_Partition_By_Path("/data") ||
            manager.Find_Partition_By_Path("/metadata") ||
            manager.Find_Partition_By_Block_Device("misc")) return false;
        for (unsigned i = 0; i < pdx529_count; ++i) {
            TWPartition* p = &rows[i];
            const std::string id = pdx529_names[i];
            const std::string path = "/" + id;
            const std::string canonical = i == 0 ? "/system_root" : path;
            if (entries[i].selected != static_cast<unsigned>(selected == i) ||
                entries[i].Mount_Point != canonical || entries[i].Display_Name != id ||
                manager.Find_Partition_By_Path(canonical) != p ||
                manager.Find_Partition_By_Path(path + "/etc") != p ||
                manager.Find_Partition_By_Block_Device(id) != p ||
                manager.Find_Partition_By_Block_Device(id + "_a") != p ||
                manager.Find_Partition_By_Block_Device(id + "_b") ||
                !p->Is_Read_Only() || !p->Is_SlotSelect() || !p->Get_Super_Status() ||
                p->Get_Display_Name() != id || p->Get_Mount_Point() != canonical ||
                p->Current_File_System != "ext4" || p->Fstab_File_System != "ext4" ||
                p->Mount_Options != "noload" || p->Mount_Flags != 0 ||
                p->Can_Be_Wiped || p->Can_Be_Backed_Up || p->Can_Flash_Img ||
                p->Wipe_Available_in_GUI || p->Is_Storage || p->Is_Settings_Storage ||
                p->Is_SubPartition || p->Has_SubPartition || p->Removable ||
                !p->Symlink_Mount_Point.empty() || !p->Alternate_Block_Device.empty())
                return false;
        }
        return true;
    }

    bool ready() {
        if (phase == Phase::empty) {
            phase = Phase::loading;
            const bool ok = manager.Process_Fstab("PDX529 TeamWin manager",false,false) && check();
            phase = ok ? Phase::ready : Phase::failed;
        }
        return phase == Phase::ready && !ops && !mounted && check();
    }

    bool target(const TWPartition* p) const {
        return ops && index < pdx529_count && p == &rows[index];
    }
};

static Pdx529Scope& pdx529_scope() {
    static thread_local Pdx529Scope instance;
    return instance;
}

bool pdx529_parsing(const TWPartition* p, const char* line) noexcept {
    auto& s = pdx529_scope();
    return s.phase == Pdx529Scope::Phase::loading && s.parsing < pdx529_count &&
           p == &s.rows[s.parsing] && line == pdx529_rows[s.parsing];
}

bool pdx529_attach(TWPartition* p) noexcept {
    auto& s = pdx529_scope();
    if (!s.target(p) || s.phase != Pdx529Scope::Phase::attach || s.mounted) return false;
    s.phase = Pdx529Scope::Phase::running;
    s.mounted = s.ops->mount(s.ops->ctx,s.index);
    s.phase = s.mounted ? Pdx529Scope::Phase::verify : Pdx529Scope::Phase::done;
    return s.mounted;
}

bool pdx529_verify(TWPartition* p) noexcept {
    auto& s = pdx529_scope();
    if (!s.target(p) || !s.mounted) return false;
    if (s.phase == Pdx529Scope::Phase::release) return true; // list after the live check
    if (s.phase != Pdx529Scope::Phase::verify) return false;
    s.phase = Pdx529Scope::Phase::running;
    const bool ok = s.ops->mounted(s.ops->ctx,s.index);
    s.phase = Pdx529Scope::Phase::release;
    return ok;
}

bool pdx529_release(TWPartition* p) noexcept {
    auto& s = pdx529_scope();
    if (!s.target(p) || !s.mounted || s.phase != Pdx529Scope::Phase::release) return false;
    s.phase = Pdx529Scope::Phase::running;
    const bool ok = s.ops->unmount(s.ops->ctx,s.index);
    s.mounted = !ok;
    s.phase = Pdx529Scope::Phase::done;
    return ok;
}

namespace pdx {
bool twCatalog() noexcept {
    return pdx529_scope().ready();
}
TwResult twTrial(unsigned index, const TwOps& ops) noexcept {
    TwResult result{};
    if (index >= pdx529_count || !ops.mount || !ops.mounted || !ops.unmount) return result;
    auto& s = pdx529_scope();
    if (!s.ready()) return result;
    auto& m = s.manager;
    const std::string path = s.rows[index].Get_Mount_Point();
    result.listed = true;
    s.index = index;
    s.ops = &ops;
    s.phase = Pdx529Scope::Phase::attach;
    result.dispatched = m.Mount_By_Path(path,false);
    if (result.dispatched) {
        result.mounted = m.Is_Mounted_By_Path(path) && s.check(index);
        // Always route cleanup after a successful mount, even on a failed probe.
        result.released = m.UnMount_By_Path(path,false) && !m.Is_Mounted_By_Path(path) && s.check();
    }
    s.index = pdx529_count;
    s.ops = nullptr;
    s.phase = !s.mounted && s.phase == Pdx529Scope::Phase::done
              ? Pdx529Scope::Phase::ready : Pdx529Scope::Phase::failed;
    return result;
}
} // namespace pdx
"""

_LOAD = r"""
    auto& s = pdx529_scope();
    if (this != &s.manager || s.phase != Pdx529Scope::Phase::loading ||
        Fstab_Filename != "PDX529 TeamWin manager" || Display_Error || recovery_mode ||
        Fstab_Processed()) return false;
    // This is a logical-name lookup for the already validated slot-A map.
    // Never call Set_Active_Slot, a boot-control service or a metadata writer.
    Active_Slot_Display = "A";
    Partitions.reserve(pdx529_count);
    for (unsigned i = 0; i < pdx529_count; ++i) {
        TWPartition* p = &s.rows[i];
        s.parsing = i;
        const bool ok = p->Process_Fstab_Line(pdx529_rows[i],false,nullptr);
        s.parsing = pdx529_count;
        if (!ok || p->Primary_Block_Device != pdx529_names[i] ||
            p->Mount_Point != std::string("/") + pdx529_names[i] ||
            Find_Partition_By_Path(p->Mount_Point) ||
            Find_Partition_By_Block_Device(p->Primary_Block_Device)) return false;
        if (p->Mount_Point == "/system") p->Mount_Point = Get_Android_Root_Path();
        p->Actual_Block_Device = p->Primary_Block_Device + Get_Active_Slot_Suffix();
        p->Can_Be_Mounted = true;
        Add_Partition(p);
    }
    return Fstab_Processed() == 7;"""

def _manager(s,header):
    r = base._replace
    s = base._body(s,'TWPartitionManager::TWPartitionManager(void)', """
    mtp_was_enabled = false;
    mtp_write_fd = -1;
    uevent_pfd.fd = -1;
    stop_backup.set_value(0);""")
    s = base._body(s, 'int TWPartitionManager::Process_Fstab(', _LOAD)
    s = s.replace('\tif (Local_Path == "/tmp" || Local_Path == "/")\n\t\treturn true;',
          '\tif (Local_Path == "/tmp" || Local_Path == "/") return false;', 1)
    lines = FSTAB.decode('ascii').splitlines()[2:]
    if len(lines)!=7 or sha256(FSTAB).hexdigest()!=FSTAB_SHA256:
        raise ValueError('R5.29 fstab mismatch')
    for i,line in enumerate(lines):
        name = _NAMES[i]
        vb='vbmeta_system' if i<3 else 'vbmeta'
        if line.split()!=[name,'/'+name,'ext4','ro,noload','wait,slotselect,avb='+vb+',logical']:
            raise ValueError('Unexpected R5.29 fstab row')
    impl = r(_MANAGER, '___NAMES___', ','.join('"'+n+'"' for n in _NAMES))
    impl = r(impl,'___ROWS___',',\n'.join('    "' + line + '"' for line in lines))
    marker='int TWPartitionManager::Process_Fstab('
    return r(s,marker,header+impl+'\n'+marker)

def _part(s):
    r = base._replace
    s = r(s, next(l for l in s.splitlines() if l.startswith('static int auto_index = 0;')), '')
    s = base._body(s, 'bool TWPartition::Is_Mounted(void)', '\n    return pdx529_verify(this);')
    s = base._body(s, 'bool TWPartition::Mount(bool Display_Error)',
                   '\n    return !Display_Error && Can_Be_Mounted && Mount_Read_Only && pdx529_attach(this);')
    s = base._body(s, 'bool TWPartition::UnMount(bool Display_Error)',
                   '\n    return !Display_Error && pdx529_release(this);')
    s = base._body(s, 'void TWPartition::Apply_TW_Flag(', """
    (void)str;
    if (flag == TWFLAG_SLOTSELECT) SlotSelect = val;
    if (flag == TWFLAG_LOGICAL) Is_Super = val;""")
    s = r(s,'char *options = strdup(str);','char *options = strdup(str);\n\tif (!options) return;')
    # Keep TeamWin's line split, column dispatch, FS and TW flag parsers.
    # Drop every call to device resolution, path creation, defaults and setup.
    begin = s.index('bool TWPartition::Process_Fstab_Line(')
    body = s.index('{',begin)+1
    end = s.index('\n}',body)
    core = s[body:s.index('\n\t// override block devices',body)]
    core = r(core, '\tTWPartition *additional_entry = NULL;\n\tstd::map<string, Flags_Map>::iterator it;', '')
    core = base._cut(core,'\t\t\tif (fstab_version == 2 && Is_Super == false)', '\t\t\tBackup_Path =')
    core = base._cut(core,'\t\t\tif (Fstab_File_System == "mtd"', '\t\t\titem_index++;',
                     '\t\t\tPrimary_Block_Device = ptr;\n')
    core = base._cut(core,'\t\t\t\t\tif (additional_entry)', '\t\t\t\t} else {')
    core = base._cut(core,"\t\t\t} else if (*ptr == '/')", '\n\t\t}\n\t\twhile (index',
                     '\t\t\t} else { return false; }')
    pre = """
    if (Display_Error || twrp_flags || !pdx529_parsing(this,fstab_line)) return false;"""
    post = """
    if (item_index != 5 || fstab_version != 2 || Current_File_System != "ext4" ||
        !Is_File_System(Current_File_System) || !Mount_Read_Only || Mount_Options != "noload" ||
        Mount_Flags) return false;
    Process_TW_Flags(twflags,false,2);
    Save_FS_Flags(Current_File_System,Mount_Flags,Mount_Options);
    return Is_Super && SlotSelect;"""
    return s[:body]+pre+core+post+s[end:]

def _transform(raw,header):
    if set(raw)!=set(SOURCE_HASHES) or any(sha256(raw[n]).hexdigest()!=h for n,h in SOURCE_HASHES.items()):
        raise ValueError('Unexpected R5.29 manager source')
    if sha256(header).hexdigest()!=TW_HEADER:
        raise ValueError('R5.29 manager interface differs')
    api=base._replace(header.decode(),'#pragma once\n','')
    s=raw['partitions.hpp'].decode()
    s=base._replace(s,'extern TWPartitionManager PartitionManager;',_HEADER+'\nextern TWPartitionManager PartitionManager;')
    s=base._replace(s,'friend class TWPartitionManager;', 'friend class Pdx529Scope;\nfriend class TWPartitionManager;')
    code={'partitions.hpp':s,'partition.cpp':_part(raw['partition.cpp'].decode()),
          'partitionmanager.cpp':_manager(raw['partitionmanager.cpp'].decode(),api)}
    return {k:(_PREFIX+v).encode() for k,v in code.items()}

def build_overlay(source):
    root = Path(source)
    def read(p):
        info=p.lstat()
        if p.parent.is_symlink() or not stat.S_ISREG(info.st_mode) or not 0<info.st_size<1024*1024:
            raise ValueError('R5.29 manager input path')
        return p.read_bytes()
    result=_transform({n:read(root/n) for n in SOURCE_HASHES},
                      read(Path(__file__).resolve().parent/'native/twmanager.h'))
    if {n:sha256(b).hexdigest() for n,b in result.items()}!=OVERLAY_HASHES:
        raise ValueError('R5.29 manager overlay mismatch')
    return result

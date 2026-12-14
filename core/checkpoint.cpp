#include "core/checkpoint.hpp"
#include "author/io.hpp"
#include <algorithm>
#include <cerrno>
#include <stdexcept>
#include <string_view>
#include <system_error>
#include <utility>
#if defined(__linux__)
#include <fcntl.h>
#include <sys/file.h>
#include <sys/stat.h>
#include <unistd.h>
#endif

namespace pixel::checkpoint {
namespace {
constexpr int version=1;
constexpr std::size_t limit=2*1024*1024;
Json point(Point p){return {p.x,p.y};}
Json box(Box b){return {b.x,b.y,b.w,b.h};}
constexpr char kind[]="mossrail/native-headless-checkpoint";
[[noreturn]] void fault(std::string_view code,std::string_view message) {
    throw std::runtime_error(std::string(code)+": "+std::string(message));
}

#if defined(__linux__)
[[noreturn]] void io(std::string_view message) {
    const int error=errno;
    fault("MR_SAVE_IO",std::string(message)+": "+std::system_category().message(error));
}

struct File {
    int fd;
    explicit File(int f) : fd(f) {}
    ~File(){if(fd>=0)::close(fd);}
    int release(){return std::exchange(fd,-1);}
};

bool exists(int dir, const std::string& name) {
    struct stat info{};
    if (::fstatat(dir,name.c_str(),&info,AT_SYMLINK_NOFOLLOW)==0) return true;
    if (errno==ENOENT) return false;
    io("inspect slot");
}

std::optional<std::string> read(int dir,const std::string& name) {
    // A FIFO, device or symlink is not a meaningful snapshot. Never follow it.
    struct stat entry{};
    if(::fstatat(dir,name.c_str(),&entry,AT_SYMLINK_NOFOLLOW)!=0){
        if(errno==ENOENT)return {};
        io("inspect checkpoint");
    }
    if (!S_ISREG(entry.st_mode)) fault("MR_SAVE_UNSAFE","checkpoint is not a regular file");
    File in(::openat(dir,name.c_str(),O_RDONLY|O_NOFOLLOW|O_NONBLOCK|O_CLOEXEC));
    if (in.fd<0) io("open checkpoint");
    struct stat info{};
    if(::fstat(in.fd,&info)!=0)io("inspect open checkpoint");
    if(!S_ISREG(info.st_mode)||info.st_nlink!=1) fault("MR_SAVE_UNSAFE","checkpoint is not a private regular file");
    if (info.st_size<0 || static_cast<uintmax_t>(info.st_size)>limit) return std::string{};
    std::string bytes;
    bytes.reserve(static_cast<std::size_t>(info.st_size));
    char buffer[8192];
    for(;;) {
        const auto n=::read(in.fd,buffer,sizeof(buffer));
        if(n==0)break;
        if(n<0) {if(errno==EINTR)continue; io("read checkpoint");}
        bytes.append(buffer,static_cast<size_t>(n));
        if(bytes.size()>limit)return std::string{};
    }
    return bytes;
}

void atomicWrite(int dir,const std::string& name, std::string_view data) {
    std::string temp;
    int fd=-1;
    for(int i=0;i<128;++i){
        temp="."+name+".tmp-"+std::to_string(::getpid())+"-"+std::to_string(i);
        fd=::openat(dir,temp.c_str(),O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW|O_CLOEXEC,0600);
        if(fd>=0)break;
        if(errno!=EEXIST)io("create temporary checkpoint");
    }
    if(fd<0)fault("MR_SAVE_IO","temporary checkpoint names exhausted");
    File out(fd);
    try {
        while(!data.empty()){
            const auto n=::write(out.fd,data.data(),data.size());
            if(n<0){if(errno==EINTR)continue;io("write checkpoint");}
            if(n==0)fault("MR_SAVE_IO","short write");
            data.remove_prefix(static_cast<std::size_t>(n));
        }
        if(::fsync(out.fd)!=0)io("sync checkpoint");
        if(::renameat(dir,temp.c_str(),dir,name.c_str())!=0)io("publish checkpoint");
        if(::fsync(dir)!=0)io("sync checkpoint directory");
    } catch(...) {
        ::unlinkat(dir,temp.c_str(),0);
        throw;
    }
}

std::optional<Json> decode(const std::optional<std::string>& bytes) {
    if(!bytes||bytes->empty())return {};
    // Bound nesting before allocating a DOM, including malicious local files.
    bool quoted=false,escaped=false;
    int depth=0;
    for(char c:*bytes){
        if(quoted){
            if(escaped)escaped=false;
            else if(c=='\\')escaped=true;
            else if(c=='"')quoted=false;
        } else if(c=='"')quoted=true;
        else if((c=='{'||c=='[')&&++depth>16)return {};
        else if((c=='}'||c==']')&&--depth<0)return {};
    }
    try {
        const auto envelope=Json::parse(*bytes);
        if(!envelope.is_object()||envelope.size()!=2||!envelope.contains("payload")||
           !envelope.at("payload").is_object()||envelope.at("sha256")!=author::hash(envelope.at("payload").dump()))
            return {};
        return envelope.at("payload");
    } catch(const Json::exception&){return {};}
}
#endif
}

std::string projectSignature(const Project& p) {
    // Canonical compatibility signature of the headless gameplay model.
    // Art/audio-only changes don't invalidate a slot.
    const auto actor=[&](const Actor& a) {
        return Json::array({a.id,point(a.at),box(p.sprites.at(a.sprite).hitbox),a.dialogue});
    };
    const auto& r=p.rules;
    Json data{{"genre",static_cast<int>(p.genre)},{"seed",p.seed},{"map",p.map},{"player",actor(p.player)},
              {"player_filter",{p.playerLayer,p.playerMask}},{"ink",p.ink},
              {"palette_size",p.palette.colors.size()},
              {"rules",{r.speed,r.gravity,r.jump,r.terminal,r.coyote,r.buffer,r.lookAhead,r.fov}},
              {"goal",point(p.destination)},{"npcs",Json::array()},{"platforms",Json::array()},
              {"colliders",Json::array()},{"loot",Json::array()},{"loot_positions",Json::array()}};
    for(const auto& npc:p.actors)data["npcs"].push_back(actor(npc));
    for(const auto& a:p.platforms)data["platforms"].push_back({a.id,box(a.bounds),point(a.travel),a.period});
    for(const auto& a:p.staticColliders)data["colliders"].push_back({a.id,box(a.bounds),a.layer,a.mask});
    if (!p.areaVolumes.empty()) {
        data["area_volumes"]=Json::array();
        for (const auto& a:p.areaVolumes)data["area_volumes"].push_back({a.id,box(a.bounds)});
    }
    if (const auto& fx=p.sceneEffects;fx.active())
        data["scene_effects"]={{"origin",{fx.origin.x,fx.origin.y}},{"color",{fx.color.r,fx.color.g,fx.color.b}},
            {"radius",fx.radius},{"power",fx.power},{"level",fx.level},{"rate",fx.rate},{"midi",fx.midi},
            {"loop_ticks",fx.loopTicks},{"light",fx.light},{"particles",fx.particles},{"audio",fx.audio}};
    for(const auto& a:p.loot)data["loot"].push_back({a.id,a.weight,a.color});
    for(auto a:p.lootAt)data["loot_positions"].push_back(point(a));
    return author::hash(data.dump());
}

Slot::Slot(const std::filesystem::path& root,const std::string& slot,const Project& project) : name(slot) {
#if defined(__linux__)
    const auto alnum=[](char c){return (c>='a'&&c<='z')||(c>='A'&&c<='Z')||(c>='0'&&c<='9');};
    if(name.empty()||name.size()>48||!alnum(name.front())||
       !std::all_of(name.begin(),name.end(),[&](char c){return alnum(c)||c=='-'||c=='_';}))
        fault("MR_SAVE_SLOT","use 1 to 48 ASCII letters, digits, underscores or hyphens; start with a letter or digit");
    signature=projectSignature(project);
    // Caller chooses a local directory; filesystem operations after opening it
    // are anchored to that same directory descriptor and cannot leave it.
    if(!std::filesystem::exists(root)) {
        std::error_code ec;
        std::filesystem::create_directories(root,ec);
        if(ec)fault("MR_SAVE_IO","cannot create save directory: "+ec.message());
    }
    // A trailing slash makes O_NOFOLLOW apply after the slash, so normalize it.
    auto anchored=root;
    while(anchored!=anchored.root_path()&&anchored.filename().empty())anchored=anchored.parent_path();
    File dir(::open(anchored.c_str(),O_RDONLY|O_DIRECTORY|O_NOFOLLOW|O_CLOEXEC));
    if(dir.fd<0)io("open save directory");
    File guard(::openat(dir.fd,(name+".lock").c_str(),O_WRONLY|O_CREAT|O_NOFOLLOW|O_CLOEXEC|O_NONBLOCK,0600));
    if(guard.fd<0)io("open slot lock");
    struct stat lockInfo{};
    if(::fstat(guard.fd,&lockInfo)!=0)io("inspect slot lock");
    if(!S_ISREG(lockInfo.st_mode)||lockInfo.st_nlink!=1)fault("MR_SAVE_UNSAFE","slot lock is not a private regular file");
    if(::flock(guard.fd,LOCK_EX|LOCK_NB)!=0){
        if(errno==EWOULDBLOCK)fault("MR_SAVE_BUSY","another process owns this slot");
        io("lock slot");
    }
    directory=dir.release(); lock=guard.release();
#else
    (void)root;(void)project;
    fault("MR_SAVE_UNAVAILABLE","native checkpoint storage requires Linux");
#endif
}
Slot::~Slot() {
#if defined(__linux__)
    if(lock>=0)::close(lock);
    if(directory>=0)::close(directory);
#endif
}
void Slot::requireVacant() const {
#if defined(__linux__)
    if(exists(directory,name+".save.json")||exists(directory,name+".bak.json"))
        fault("MR_SAVE_EXISTS","slot is occupied; resume it or use another slot");
#endif
}
Restore Slot::load() {
#if defined(__linux__)
    auto bytes=read(directory,name+".save.json");
    auto payload=decode(bytes);
    bool backup=false;
    if(!payload){
        auto backupBytes=read(directory,name+".bak.json");
        if(!bytes&&!backupBytes)fault("MR_SAVE_MISSING","slot does not exist");
        bytes=std::move(backupBytes);
        payload=decode(bytes);
        if(!payload)fault("MR_SAVE_CORRUPT","neither the primary nor its backup passed integrity checks");
        backup=true;
    }
    const auto formatVersion=payload->value("version",Json{});
    if(payload->value("format",Json{})!=kind||!formatVersion.is_number_integer()||formatVersion!=version)
        fault("MR_SAVE_VERSION","checkpoint format or version is unsupported");
    if(payload->value("project_sha256",Json{})!=signature)
        fault("MR_SAVE_PROJECT","checkpoint belongs to a different gameplay project");
    if(payload->size()!=4||!payload->contains("state"))fault("MR_SAVE_CORRUPT","checkpoint payload is malformed");
    previous=std::move(bytes);
    return {std::move(payload->at("state")),backup};
#else
    fault("MR_SAVE_UNAVAILABLE","native checkpoint storage requires Linux");
#endif
}
void Slot::save(const Json& state) {
#if defined(__linux__)
    Json payload{{"format",kind},{"version",version},{"project_sha256",signature},{"state",state}};
    auto bytes=Json{{"sha256",author::hash(payload.dump())},{"payload",std::move(payload)}}.dump()+"\n";
    if(bytes.size()>limit)fault("MR_SAVE_LIMIT","checkpoint is too large");
    if(previous)atomicWrite(directory,name+".bak.json",*previous);
    atomicWrite(directory,name+".save.json",bytes);
    previous=std::move(bytes);
#else
    (void)state;
    fault("MR_SAVE_UNAVAILABLE","native checkpoint storage requires Linux");
#endif
}
}

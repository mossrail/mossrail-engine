#include "parsers/project_manifest.hpp"
#include "parsers/data.hpp"
#include <algorithm>
#include <set>
#include <stdexcept>
#include <string>
#include <vector>

namespace pixel::project_manifest {
namespace {
using Path=std::filesystem::path;
constexpr std::string_view manifestFile="mossrail.toml";
constexpr std::size_t maxManifest=16*1024;
[[noreturn]] void fault(std::string_view code,std::string_view note){
    throw std::runtime_error(std::string(code)+": "+std::string(note));
}
std::string lowercase(std::string_view input) {
    std::string result(input);
    for(char& c:result)if(c>='A'&&c<='Z')c=static_cast<char>(c-'A'+'a');
    return result;
}
std::vector<std::string> split(std::string_view relative) {
    std::vector<std::string> parts;
    if(relative.size()>8192)fault("MR_PROJECT_PATH","relative path is too long");
    while(true){
        const auto slash=relative.find('/');
        const auto part=relative.substr(0,slash);
        if(part.empty()||part.size()>255||part.front()=='.'||parts.size()==32||
           std::ranges::any_of(part,[](unsigned char c){return c<32||c==127||c=='\\'||c==':';}))
            fault("MR_PROJECT_PATH","expected safe project-relative components without hidden, dot or parent paths");
        const auto folded=lowercase(part);
        if(folded=="secrets.json"||folded=="credentials.json"||
           folded.ends_with(".pem")||folded.ends_with(".key")||folded.ends_with(".p12")||
           folded.ends_with(".jks")||folded.ends_with(".keystore")||folded.ends_with(".env"))
            fault("MR_PROJECT_PATH","private files are not project sources");
        parts.emplace_back(part);
        if(slash==std::string_view::npos)break;
        relative.remove_prefix(slash+1);
    }
    return parts;
}
std::filesystem::file_status entryStatus(const Path& path) {
    std::error_code error;
    const auto s=std::filesystem::symlink_status(path,error);
    if(error&&s.type()!=std::filesystem::file_type::not_found)
        fault("MR_PROJECT_IO","cannot inspect project path");
    return s;
}
Path realRoot(const Path& requested) {
    const auto absolute=std::filesystem::absolute(requested.empty()?Path("."):requested);
    auto result=absolute.root_path();
    for(const auto& part:absolute.relative_path()){
        if(part.empty()||part==".")continue;
        if(part==".."){result=result.parent_path();continue;}
        result/=part;
        if(!std::filesystem::is_directory(entryStatus(result)))
            fault("MR_PROJECT_PATH","manifest root must be a real directory without symbolic links");
    }
    return result;
}
bool projectId(std::string_view id){
    const auto letter=[](char c){return c>='a'&&c<='z';};
    return !id.empty()&&id.size()<=64&&letter(id.front())&&std::ranges::all_of(id,[&](char c){
        return letter(c)||(c>='0'&&c<='9')||c=='-'||c=='_';
    });
}
Source openManifest(const Path& requested) {
    const auto root=realRoot(requested);
    const auto file=strictFile(root,manifestFile);
    if(std::filesystem::file_size(file)>maxManifest)
        fault("MR_PROJECT_LIMIT","mossrail.toml exceeds 16 KiB");
    Json doc;
    try { doc=readData(file); }
    catch(const std::exception&) { fault("MR_PROJECT_MANIFEST","invalid TOML metadata"); }
    if(!doc.is_object()||doc.size()!=4||doc.value("schema",Json{})!="mossrail.project/v1"||
       !doc.contains("id")||!doc["id"].is_string()||!projectId(doc["id"].get_ref<const std::string&>())||
       !doc.contains("entry")||!doc["entry"].is_string()||!doc.contains("legacy_roots")||
       !doc["legacy_roots"].is_array()||doc["legacy_roots"].size()>3)
        fault("MR_PROJECT_MANIFEST","v1 requires schema, id, entry and legacy_roots");
    std::set<std::string> known;
    for(const auto& legacy:doc["legacy_roots"]){
        if(!legacy.is_string()||(legacy!="music"&&legacy!="sfx"&&legacy!="sprites")||
           !known.insert(legacy.get<std::string>()).second)
            fault("MR_PROJECT_MANIFEST","legacy_roots must contain unique known names");
    }
    const auto& entry=doc["entry"].get_ref<const std::string&>();
    const auto parts=split(entry);
    if(entry!="project.json"&&entry!="project.toml"&&
       (parts.size()<2||(parts.front()!="scenes"&&parts.front()!="settings"&&parts.front()!="data")||
        (!parts.back().ends_with(".json")&&!parts.back().ends_with(".toml"))))
        fault("MR_PROJECT_ENTRY","entry must be project.json, project.toml or JSON/TOML in scenes, settings or data");
    const auto resolvedEntry=strictFile(root,entry);
    return {SourceRoot{root,true},resolvedEntry};
}
}

std::filesystem::path strictFile(const Path& root,std::string_view relative) {
    auto file=root;
    const auto parts=split(relative);
    for(std::size_t i=0;i<parts.size();++i){
        file/=parts[i];
        const auto type=entryStatus(file);
        if(i+1==parts.size()? !std::filesystem::is_regular_file(type): !std::filesystem::is_directory(type))
            fault("MR_PROJECT_PATH","entry and assets must be real regular files and pass through real project directories");
    }
    std::error_code error;
    if(std::filesystem::hard_link_count(file,error)!=1||error)
        fault("MR_PROJECT_PATH","entry and assets must not be shared through hard links");
    return file;
}

Source resolve(const Path& input) {
    if(input.filename()==manifestFile)return openManifest(input.parent_path());
    if(std::filesystem::is_directory(input)){
        if(std::filesystem::exists(entryStatus(input/manifestFile)))return openManifest(input);
        // The directory is explicit; the filename selected inside it is not.
        // A present but invalid default entry must not switch formats.
        const auto root=std::filesystem::canonical(input);
        const auto entry=std::filesystem::exists(entryStatus(root/"project.json"))?
            "project.json":"project.toml";
        const auto selected = strictFile(root,entry);
        return {{root,false},selected};
    }
    return {{input.parent_path(),false},input};
}
}

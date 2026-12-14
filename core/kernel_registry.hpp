#pragma once
#include "parsers/data.hpp"
#include <algorithm>
#include <initializer_list>
#include <map>
#include <stdexcept>
#include <string>
#include <string_view>
#include <vector>
namespace pixel::kernel {
class Registry {
    using Rows=std::map<std::string,Json,std::less<>>;
    static constexpr auto schema="mossrail.kernel-registry/v1";
    static constexpr std::size_t rowLimit=128,fieldLimit=32;
    Rows types_,components_,systems_;
    static void need(bool ok,const char* message) {
        if(!ok) throw std::runtime_error(std::string("MR_KERNEL_REGISTRY: ")+message);
    }
    static bool alpha(char c) {
        return (c>='a'&&c<='z')||(c>='A'&&c<='Z');
    }
    static bool identifier(std::string_view s) {
        return !s.empty()&&s.size()<=64&&alpha(s.front())&&
            std::all_of(s.begin(),s.end(),[](char c){return alpha(c)||(c>='0'&&c<='9')||c=='_'||c=='-'||c=='.';});
    }
    static void exact(const Json& data,std::initializer_list<const char*> keys) {
        need(data.is_object()&&data.size()==keys.size(),"incorrect record fields");
        for(const auto* key:keys) need(data.contains(key),"missing record field");
    }
    static std::string text(const Json& item) {
        need(item.is_string(),"expected identifier string");
        auto& v=item.get_ref<const std::string&>();
        need(identifier(v),"invalid persistent identifier");
        return v;
    }
    void unique(const Rows& rows,const std::string& id,const std::string& name) const {
        need(identifier(id)&&identifier(name),"invalid name or id");
        need(rows.size()<rowLimit,"registry budget exhausted");
        need(!types_.contains(id)&&!components_.contains(id)&&!systems_.contains(id),"duplicate persistent ID");
        for(const auto& [other,entry]:rows) { (void)other; need(entry.at("name")!=name,"duplicate name"); }
    }
    static std::vector<std::string> access(const Json& v) {
        need(v.is_array()&&v.size()<=fieldLimit,"invalid component access list");
        std::vector<std::string> out;
        for(const auto& item:v)out.push_back(text(item));
        return out;
    }
    void checkAccess(std::vector<std::string>& ids) const {
        need(ids.size()<=fieldLimit,"component access limit");
        std::sort(ids.begin(),ids.end());
        need(std::adjacent_find(ids.begin(),ids.end())==ids.end(),"duplicate access");
        for(const auto& id:ids) need(components_.contains(id),"unknown component");
    }
    static Json rows(const Rows& data) {
        auto out=Json::array();
        for(const auto& entry:data)out.push_back(entry.second);
        return out;
    }
public:
    void addType(std::string id,std::string name,Json fields) {
        unique(types_,id,name);
        need(fields.is_object()&&fields.size()<=fieldLimit,"invalid reflected fields");
        for(const auto& [key,val]:fields.items())
            need(identifier(key)&&(val=="boolean"||val=="integer"||val=="number"||val=="string"),"unknown reflected type");
        types_.emplace(id,Json{{"id",id},{"name",std::move(name)},{"fields",std::move(fields)}});
    }
    void addComponent(std::string id,std::string name,std::string type) {
        unique(components_,id,name);
        need(types_.contains(type),"undefined type");
        components_.emplace(id,Json{{"id",id},{"name",std::move(name)},{"type",std::move(type)}});
    }
    void addSystem(std::string id,std::string name,std::vector<std::string> reads,std::vector<std::string> writes) {
        unique(systems_,id,name);checkAccess(reads);checkAccess(writes);
        systems_.emplace(id,Json{{"id",id},{"name",std::move(name)},{"reads",std::move(reads)},{"writes",std::move(writes)}});
    }
    Json inspect(std::string_view id) const {
        if(auto it=types_.find(id);it!=types_.end())return {{"kind","type"},{"entry",it->second}};
        if(auto it=components_.find(id);it!=components_.end())return {{"kind","component"},{"entry",it->second}};
        if(auto it=systems_.find(id);it!=systems_.end())return {{"kind","system"},{"entry",it->second}};
        need(false,"unknown persistent ID");
        return nullptr;
    }
    Json snapshot() const {
        return {{"schema",schema},{"types",rows(types_)},{"components",rows(components_)},{"systems",rows(systems_)}};
    }
    void recover(const Json& input) {
        exact(input,{"schema","types","components","systems"});
        need(input.at("schema")==schema,"unsupported registry schema");
        for(const char* section:{"types","components","systems"})
            need(input.at(section).is_array()&&input.at(section).size()<=rowLimit,"oversized registry section");
        Registry candidate;
        for(const auto& e:input.at("types")) {
            exact(e,{"id","name","fields"});candidate.addType(text(e["id"]),text(e["name"]),e["fields"]);
        }
        for(const auto& e:input.at("components")) {
            exact(e,{"id","name","type"});candidate.addComponent(text(e["id"]),text(e["name"]),text(e["type"]));
        }
        for(const auto& e:input.at("systems")) {
            exact(e,{"id","name","reads","writes"});candidate.addSystem(text(e["id"]),text(e["name"]),access(e["reads"]),access(e["writes"]));
        }
        types_.swap(candidate.types_);components_.swap(candidate.components_);systems_.swap(candidate.systems_);
    }
};
}

#pragma once
#include "parsers/data.hpp"
#include <map>
#include <set>
#include <stdexcept>
#include <string>
#include <vector>
namespace pixel::kernel {
// Data-only package registry: names resolve to fixed installed owners, never
// to shared libraries or user commands. Data revisions are in ResourceStore.
inline Json moduleOrder(const Json& requested) {
    using Names=std::vector<std::string>;
    const std::map<std::string,Names,std::less<>> installed={
        {"clock",{}},{"registry",{}},{"jobs",{}},{"resources",{"jobs"}},
        {"simulation",{"clock","registry"}},{"presentation",{"clock"}},
        {"data-extension",{"registry","resources"}}
    };
    auto need=[](bool b,const char* text){if(!b)throw std::invalid_argument(std::string("MR_KERNEL_MODULE: ")+text);};
    need(requested.is_array()&&requested.size()>0&&requested.size()<=installed.size(),"invalid module selection");
    std::set<std::string> chosen,ready;
    for(const auto& value:requested){
        need(value.is_string(),"expected installed module identifier");
        const auto name=value.get<std::string>();
        need(installed.contains(name)&&chosen.insert(name).second,"unknown or duplicate installed module");
    }
    for(const auto& name:chosen)
        for(const auto& dep:installed.at(name)) need(chosen.contains(dep),"dependency missing from selected graph");
    auto order=Json::array();
    while(ready.size()!=chosen.size()) {
        bool moved=false;
        for(const auto& name:chosen) {
            if(ready.contains(name))continue;
            bool done=true;
            for(const auto& dep:installed.at(name))done&=ready.contains(dep);
            if(!done)continue;
            ready.insert(name);
            order.push_back({{"module",name},{"depends",installed.at(name)},
                             {"kind",name=="data-extension"?"declarative-extension":"native-module"}});
            moved=true;
        }
        need(moved,"dependency cycle");
    }
    return order;
}
}

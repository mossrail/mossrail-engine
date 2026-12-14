#include "core/localization_native.hpp"
#include <cmath>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <string_view>

namespace {
using namespace pixel::localization;
using pixel::Json;
void check(bool ok,std::string_view message){
    if(!ok)throw std::runtime_error(std::string(message));
}
template<class F> void rejects(F call,std::string_view message){
    try{call();}catch(const std::exception&){return;}
    throw std::runtime_error(std::string(message));
}
}

int main(int argc,char** argv) try {
    if(argc!=3)throw std::runtime_error("usage: localization_native_test WEB_EXPORT NATIVE_EXPORT");
    const auto l=Catalog::load(argv[1]);
    check(l.select("PT-br")=="pt-BR","canonical");
    check(l.select("zh-TW-u-nu-hanidec")=="zh-Hant","script fallback traditional");
    check(l.select("zh-CN")=="zh-Hans","script fallback simplified");
    check(l.select("sr-Latn-RS")=="sr-Latn","explicit script");
    check(l.select("zz-9")=="pt-BR","malformed fallback");
    check(l.select("en-xa")=="en-XA","pseudo tag");
    check(l.rightToLeft("AR")&&l.rightToLeft("sr-Arab")&&!l.rightToLeft("sr-Latn"),"bidi metadata");
    const auto utc=l.resolve("en","regionalOnly",{{"name",std::string("Ada")}});
    check(utc.locale=="en-GB"&&utc.text=="Welcome Ada","regional key fallback");
    const auto miss=l.resolve("en-CA","not_defined");
    check(!miss.locale&&miss.text=="not_defined","missing key");
    const auto args=l.resolve("en","hello");
    check(args.text=="Hello {name} {site}"&&args.missingArguments==std::vector<std::string>({"name","site"}),"missing placeholder");
    auto pseudo=l.resolve("en-XA","hello",{{"name",std::string("{v}")}});
    check(pseudo.locale=="pt-BR"&&pseudo.text=="［ÔÔlá {v}］","pseudo preserves inserted data");
    check(l.resolve("ja","script").text=="こんにちは","Japanese UTF-8");
    check(l.resolve("ar","seeds",{{"count",0.}}).text=="zero","Arabic zero");
    check(l.resolve("ar","seeds",{{"count",2.}}).text=="two","Arabic two");
    check(l.resolve("ar","seeds",{{"count",5.}}).text=="few ٥","Arabic few and digits");
    check(l.resolve("ar-u-nu-latn","seeds",{{"count",15.}}).text=="many 15","Arabic many and explicit digits style");
    check(l.resolve("ru","seeds",{{"count",22.}}).text=="few 22","Russian few");
    check(l.resolve("ru","seeds",{{"count",11.}}).text=="many 11","Russian many");
    check(l.resolve("pt-BR","seeds",{{"count",1.5}}).text=="one 1,5","Portuguese numeric preset");
    const auto noCount=l.resolve("ar","seeds");
    check(noCount.text=="other {count}"&&noCount.missingArguments==std::vector<std::string>({"count"}),"missing count");
    check(l.asset("ar","intro")=="audio/ar/intro.ogg"&&l.asset("en","intro")=="media/base.webm","localized asset");
    check(!l.asset("en","not_defined"),"missing asset");
    const auto audit=l.audit("en");
    check(audit.missing==std::vector<std::string>({"seeds","warn"}),"audit missing");
    check(audit.extra==std::vector<std::string>({"extra"}),"audit extra");
    check(audit.placeholderMismatch==std::vector<std::string>({"hello"}),"audit mismatch");
    // Canonical round trip and validation.
    const auto doc=l.document();
    check(Catalog::parse(doc).document()==doc,"roundtrip");
    for (const auto* bad:{"../secret","/file","http://x","x/%2e%2e/y","x\\file","a//b","./file","dir/ file","dir/file\x7f"}){
        auto j=doc;j["assets"]["ar"]["intro"]=bad;
        rejects([&]{(void)Catalog::parse(j);},"unsafe localized path accepted");
    }
    for(auto version: {0,2,3}){
        auto j=doc;j["version"]=version;
        rejects([&]{(void)Catalog::parse(j);},"unknown version accepted");
    }
    for(int mode=0;mode<4;++mode){
        auto j=doc;
        if(mode==0)j["locales"]["en-xa"]=Json::object();
        if(mode==1)j["locales"]["PT-br"]=Json::object();
        if(mode==2)j["locales"]["pt-BR"]["seeds"]={{"one","one"}};
        if(mode==3)j["assets"]["it"]={{"intro","audio/it.ogg"}};
        rejects([&]{(void)Catalog::parse(j);},"invalid localization structure accepted");
    }
    rejects([&]{(void)l.resolve("pt","hello",{{"name",std::string(300000,'a')}});},"output limit ignored");
    const auto malformed=std::filesystem::path(argv[2]).parent_path()/"bad.locales.json";
    {std::ofstream file(malformed);file<<R"({"version":1,"fallback":"pt-BR","fallback":"en","locales":{}})";}
    rejects([&]{(void)Catalog::load(malformed);},"duplicate file key accepted");
    {std::ofstream file(malformed,std::ios::binary);file<<"{\"version\":1,\"fallback\":\"pt-BR\",\"locales\":{\"pt-BR\":{\"k\":\""<<char(0xff)<<"\"}}}";}
    rejects([&]{(void)Catalog::load(malformed);},"invalid UTF-8 accepted");
    std::ofstream native(argv[2]);native<<doc.dump(2)<<'\n';native.close();
    check(native.good(),"write roundtrip");
    std::cout<<"Native localization: canonical fallback, RTL metadata, plurals, UTF-8, audit, resource bounds and deterministic round trip\n";
} catch(const std::exception& e) {
    std::cerr<<"Native localization test: "<<e.what()<<'\n';
    return 1;
}

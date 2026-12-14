#include "core/localization_native.hpp"
#include <cmath>
#include <iostream>
#include <stdexcept>

namespace pixel {
int localizationMain(int argc,char** argv) {
    constexpr std::string_view usage=
        "engine localization validate CATALOG.json\n"
        "engine localization audit CATALOG.json LOCALE\n"
        "engine localization resolve CATALOG.json LOCALE KEY [ARGS.json]\n"
        "engine localization asset CATALOG.json LOCALE KEY\n";
    if (argc==2||(argc==3&&std::string_view(argv[2])=="--help")) {
        std::cout<<usage;return 0;
    }
    try {
        const std::string_view method=argv[2];
        const bool valid=(method=="validate"&&argc==4)||(method=="audit"&&argc==5)||
                         (method=="resolve"&&(argc==6||argc==7))||(method=="asset"&&argc==6);
        if (!valid) throw std::invalid_argument("Invalid localization arguments. See engine localization --help.");
        const auto c=localization::Catalog::load(argv[3]);
        Json result{{"version",1}};
        if (method=="validate") {
            result["valid"]=true;
        } else {
            const std::string_view locale=argv[4];
            if(locale.size()>128)throw std::invalid_argument("Locale tag exceeds the argument limit.");
            result.update(Json{{"selected",c.select(locale)},{"direction",c.rightToLeft(locale)?"rtl":"ltr"}});
            if (method=="audit") {
                const auto a=c.audit(locale);
                result.update(Json{{"missing",a.missing},{"extra",a.extra},{"placeholder_mismatch",a.placeholderMismatch}});
            } else {
                const std::string_view key=argv[5];
                if(key.empty()||key.size()>128)throw std::invalid_argument("Invalid localization key length.");
                if (method=="asset") {
                    const auto found=c.asset(locale,key);
                    result["path"]=found?Json(*found):Json();
                } else {
                    localization::Arguments vars;
                    if (argc==7) {
                        const auto raw=readJson(argv[6]);
                        if(!raw.is_object()||raw.size()>128)
                            throw std::invalid_argument("Arguments must form a JSON object of at most 128 entries.");
                        for(const auto& [name,value]:raw.items()){
                            if(name.empty()||name.size()>128||name.find_first_not_of(
                                "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_")!=std::string::npos)
                                throw std::invalid_argument("Invalid localization argument name.");
                            if(value.is_string()){
                                const auto text=value.get<std::string>();
                                if(text.size()>16384)throw std::invalid_argument("Localization argument text exceeds 16 KiB.");
                                vars.emplace(name,text);
                            } else if (value.is_number()&&std::isfinite(value.get<double>())){
                                vars.emplace(name,value.get<double>());
                            } else throw std::invalid_argument("Localization arguments must be text or finite numbers.");
                        }
                    }
                    const auto m=c.resolve(locale,key,vars);
                    result.update(Json{{"text",m.text},{"locale",m.locale?Json(*m.locale):Json()},
                                       {"missing_arguments",m.missingArguments}});
                }
            }
        }
        std::cout<<result.dump()<<'\n';return 0;
    } catch(const std::exception& e){
        std::cerr<<Json{{"ok",false},{"diagnostics",Json::array({Json{{"code","MR_LOCALIZATION_INPUT"},
            {"severity","error"},{"message",e.what()}}})}}.dump()<<'\n';return 2;
    }
}
}

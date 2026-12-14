#include "core/localization_native.hpp"
#include <algorithm>
#include <array>
#include <charconv>
#include <cmath>
#include <set>
#include <stdexcept>

namespace pixel::localization {
namespace {
constexpr std::string_view pseudoTag="en-XA";
constexpr std::size_t maxText=16384,maxKey=128,maxLocales=128,maxEntries=16384,maxResolved=262144;
constexpr bool alpha(char c){return (c>='a'&&c<='z')||(c>='A'&&c<='Z');}
constexpr bool digit(char c){return c>='0'&&c<='9';}
constexpr bool alnum(char c){return alpha(c)||digit(c);}
constexpr char lower(char c){return (c>='A'&&c<='Z')?char(c+32):c;}
constexpr char upper(char c){return (c>='a'&&c<='z')?char(c-32):c;}
[[noreturn]] void invalid(const char* msg){throw std::invalid_argument(msg);}
std::vector<std::string_view> split(std::string_view s,char separator){
    std::vector<std::string_view> parts;
    for(;;){
        const auto at=s.find(separator);
        parts.push_back(s.substr(0,at));
        if(at==s.npos)return parts;
        s.remove_prefix(at+1);
    }
}
struct Tag{std::string full,base,language,script,region;};
std::optional<Tag> tag(std::string_view input){
    if(input.empty()||input.size()>maxKey)return {};
    const auto parts=split(input,'-');
    if(parts[0].size()<2||parts[0].size()>8||!std::ranges::all_of(parts[0],alpha))return {};
    Tag t;
    t.language=parts[0];
    std::ranges::transform(t.language,t.language.begin(),lower);
    t.base=t.language;
    bool ext=false,inPrivate=false;
    unsigned members=0;
    std::set<char> singletons;
    std::set<std::string> variants;
    for(std::size_t i=1;i<parts.size();++i){
        std::string s(parts[i]);
        if(s.empty()||s.size()>8||!std::ranges::all_of(s,alnum))return {};
        std::ranges::transform(s,s.begin(),lower);
        if(!inPrivate&&s.size()==1){
            if((ext&&members==0)||!singletons.insert(s[0]).second)return {};
            if(!ext)t.full=t.base;
            ext=true;members=0;inPrivate=s=="x";
        }else if(ext){
            ++members;
        }else if(i==1&&s.size()==4&&std::ranges::all_of(s,alpha)){
            s[0]=upper(s[0]);t.script=s;
        }else if(t.region.empty()&&variants.empty()&&
           ((s.size()==2&&std::ranges::all_of(s,alpha))||(s.size()==3&&std::ranges::all_of(s,digit)))){
            std::ranges::transform(s,s.begin(),upper);t.region=s;
        }else if((s.size()>=5||(s.size()==4&&digit(s[0])))&&variants.insert(s).second){
            // Registered variants are treated as opaque.
        }else return {};
        if(ext)t.full+='-'+s;
        else t.base+='-'+s;
    }
    if(ext&&members==0)return {};
    if(!ext)t.full=t.base;
    return t;
}
std::string script(const Tag& t){
    if(!t.script.empty())return t.script;
    const auto& k=t.language;
    if(k=="zh")return t.region=="TW"||t.region=="HK"||t.region=="MO"?"Hant":"Hans";
    if(k=="ar"||k=="fa"||k=="ur"||k=="ps"||k=="sd")return "Arab";
    if(k=="he"||k=="yi")return "Hebr";
    if(k=="dv")return "Thaa";
    if(k=="ru"||k=="uk"||k=="bg"||k=="sr"||k=="mk"||k=="kk")return "Cyrl";
    if(k=="ja")return "Jpan";
    if(k=="ko")return "Kore";
    if(k=="hi"||k=="mr"||k=="ne")return "Deva";
    if(k=="bn")return "Beng";
    if(k=="th")return "Thai";
    if(k=="el")return "Grek";
    return "Latn";
}
bool relative(std::string_view path){
    if(path.size()>512||std::ranges::any_of(path,[](unsigned char c){
        return c<32||c==127||c==':'||c==92||c=='%'||c=='?'||c=='#';
    }))return false;
    for(auto s:split(path,'/'))
        if(s.empty()||s=="."||s==".."||s.front()==' '||s.back()==' ')return false;
    return true;
}
bool category(std::string_view k){
    return k=="zero"||k=="one"||k=="two"||k=="few"||k=="many"||k=="other";
}
void shortText(const Json& value){
    if(!value.is_string()||value.get_ref<const std::string&>().size()>maxText)
        invalid("Localization text must be a bounded UTF-8 string");
}
Json dictionaries(const Json& input,bool media){
    if(!input.is_object()||input.size()>maxLocales)invalid("Invalid localization dictionaries");
    Json j=Json::object();
    for(const auto& [label,dict]:input.items()){
        const auto t=tag(label);
        if(!t||t->full==pseudoTag||j.contains(t->full)||!dict.is_object()||dict.size()>maxEntries)
            invalid("Invalid or duplicate localization language");
        for(const auto& [id,value]:dict.items()){
            if(id.empty()||id.size()>maxKey)invalid("Invalid localization key");
            if(media){
                if(!value.is_string()||!relative(value.get_ref<const std::string&>()))
                    invalid("Localized asset must be a project-relative path");
            }else if(value.is_object()){
                if(!value.contains("other"))invalid("Localization plural requires other");
                for(const auto& [k,phrase]:value.items()){
                    if(!category(k))invalid("Invalid localization plural category");
                    shortText(phrase);
                }
            }else shortText(value);
        }
        j[t->full]=dict;
    }
    return j;
}
std::string_view plural(const Tag& lang,double n){
    const auto& k=lang.language;
    n=std::abs(n);
    const bool whole=n==std::floor(n);
    const auto a=std::fmod(n,10.),b=std::fmod(n,100.);
    if(k=="ja"||k=="zh"||k=="ko")return "other";
    if(k=="ar"){
        if(n==0)return "zero";
        if(n==1)return "one";
        if(n==2)return "two";
        if(whole&&b>=3&&b<=10)return "few";
        if(whole&&b>=11&&b<=99)return "many";
        return "other";
    }
    if(k=="pt"||k=="fr"){
        if(k=="pt"&&lang.region=="PT" ? n==1 : n<2)return "one";
        if(whole&&n>0&&std::fmod(n,1000000.)==0)return "many";
        return "other";
    }
    if(k=="ru"||k=="uk"){
        if(!whole)return "other";
        if(a==1&&b!=11)return "one";
        if(a>=2&&a<=4&&(b<12||b>14))return "few";
        return "many";
    }
    return n==1?"one":"other";
}
template<class Fn> void tokens(std::string_view value,Fn callback){
    std::size_t start=0,last=0;
    for(;;){
        const auto left=value.find('{',start);
        if(left==value.npos)break;
        auto end=left+1;
        while(end<value.size()&&(alnum(value[end])||value[end]=='_'))++end;
        if(end>left+1&&end<value.size()&&value[end]=='}'){
            callback(value.substr(last,left-last),value.substr(left+1,end-left-1));
            last=end+1;start=last;
        }else start=end;
    }
    callback(value.substr(last),std::string_view{});
}
std::string accent(std::string_view text){
    constexpr std::array<std::string_view,10> letters={"á","ë","ï","ô","ü","Á","Ë","Ï","Ô","Ü"};
    std::string out;
    for(char c:text){
        const auto at=std::string_view("aeiouAEIOU").find(c);
        if(at<letters.size()){out+=letters[at];out+=letters[at];}
        else out+=c;
    }
    return out;
}
std::string numeric(double value,const Tag& lang){
    if(!std::isfinite(value))return "null";
    // Portable display preset: no grouping. Shape the decimal digits for Arabic.
    std::array<char,64> bytes{};
    auto [last,ec]=std::to_chars(bytes.data(),bytes.data()+bytes.size(),value);
    if(ec!=std::errc{})invalid("Localization numeric conversion failed");
    auto out=std::string(bytes.data(),last);
    if(lang.language=="pt"||lang.language=="fr"||lang.language=="ru")
        std::replace(out.begin(),out.end(),'.',',');
    const bool ar=lang.language=="ar"&&lang.full.find("-nu-latn")==std::string::npos;
    if(ar){
        constexpr std::array<std::string_view,10> digits={"٠","١","٢","٣","٤","٥","٦","٧","٨","٩"};
        std::string shaped;
        for(char c:out){
            if(digit(c))shaped+=digits[static_cast<std::size_t>(c-'0')];
            else if(c=='.')shaped+="٫";
            else shaped+=c;
        }
        return shaped;
    }
    return out;
}
std::set<std::string> placeholders(const Json& entry){
    std::set<std::string> out;
    auto visit=[&](const Json& form){
        tokens(form.get_ref<const std::string&>(),[&](auto,auto key){if(!key.empty())out.emplace(key);});
    };
    if(entry.is_string())visit(entry);
    else for(const auto& form:entry)visit(form);
    return out;
}
}

Catalog Catalog::load(const std::filesystem::path& path){return parse(readJson(path));}
Catalog Catalog::parse(const Json& json){
    if(!json.is_object()||!json.contains("version")||!json["version"].is_number_integer()||
       json["version"]!=1||!json.contains("fallback")||!json["fallback"].is_string()||
       !json.contains("locales"))invalid("Expected localization catalog version 1");
    Catalog result;
    result.locales_=dictionaries(json["locales"],false);
    result.assets_=dictionaries(json.value("assets",Json::object()),true);
    auto fallback=tag(json["fallback"].get_ref<const std::string&>());
    if(!fallback||!result.locales_.contains(fallback->full))invalid("Unknown localization fallback");
    result.fallback_=fallback->full;
    for(const auto& [key,_]:result.assets_.items())
        if(!result.locales_.contains(key))invalid("Unknown locale in localized asset table");
    return result;
}
std::vector<std::string> Catalog::chain(std::string_view requested)const{
    const auto t=tag(requested);
    if(!t||t->full==pseudoTag)return {fallback_};
    const auto wanted=script(*t);
    std::vector<std::string> out;
    auto push=[&](const std::string& k){
        if(locales_.contains(k)&&std::ranges::find(out,k)==out.end())out.push_back(k);
    };
    auto matches=[&](const std::string& k){const auto a=tag(k);return a->language==t->language&&script(*a)==wanted;};
    push(t->full);push(t->base);push(t->language+'-'+wanted);
    if(matches(t->language))push(t->language);
    if(matches(fallback_))push(fallback_);
    for(const auto& [key,_]:locales_.items())if(matches(key))push(key);
    push(fallback_);
    return out;
}
std::string Catalog::select(std::string_view locale)const{
    const auto t=tag(locale);
    return t&&t->full==pseudoTag?std::string(pseudoTag):chain(locale).front();
}
bool Catalog::rightToLeft(std::string_view locale)const{
    const auto t=tag(locale);
    const auto s=script(t&&t->full!=pseudoTag?*t:*tag(fallback_));
    return s=="Arab"||s=="Hebr"||s=="Thaa"||s=="Nkoo"||s=="Adlm"||s=="Rohg"||s=="Syrc"||s=="Samr"||s=="Mand"||s=="Mend";
}
std::optional<std::string> Catalog::asset(std::string_view locale,std::string_view id)const{
    for(const auto& key:chain(locale)){
        auto found=assets_.find(key);
        if(found!=assets_.end()&&found->contains(id))return found->at(id).get<std::string>();
    }
    return {};
}
Message Catalog::resolve(std::string_view locale,std::string_view id,const Arguments& vars)const{
    for(const auto& key:chain(locale)){
        const auto entry=locales_.at(key).find(id);
        if(entry==locales_.at(key).end())continue;
        const auto t=tag(locale);
        const auto pseudo=t&&t->full==pseudoTag;
        const auto format=t&&!pseudo?*t:*tag(fallback_);
        Message result{"",key,{}};
        auto missing=[&](std::string_view argument){
            if(std::ranges::find(result.missingArguments,argument)==result.missingArguments.end())
                result.missingArguments.emplace_back(argument);
        };
        const Json* phrase=&*entry;
        if(entry->is_object()){
            const auto i=vars.find("count");
            const auto n=i!=vars.end()?std::get_if<double>(&i->second):nullptr;
            const auto valid=n&&std::isfinite(*n);
            if(!valid)missing("count");
            const auto group=valid?plural(*tag(key),*n):"other";
            phrase=&entry->at(entry->contains(group)?group:"other");
        }
        auto append=[&](std::string_view value){
            if(value.size()>maxResolved-result.text.size())invalid("Localized message exceeds runtime output limit");
            result.text+=value;
        };
        if(pseudo)append("［");
        tokens(phrase->get_ref<const std::string&>(),[&](auto literal,auto argument){
            if(pseudo)append(accent(literal));else append(literal);
            if(argument.empty())return;
            const auto value=vars.find(argument);
            if(value==vars.end()){missing(argument);append("{");append(argument);append("}");}
            else if(const auto s=std::get_if<std::string>(&value->second);s)append(*s);
            else append(numeric(std::get<double>(value->second),format));
        });
        if(pseudo)append("］");
        return result;
    }
    return {std::string(id),{},{}};
}
Audit Catalog::audit(std::string_view locale)const{
    const auto chosen=select(locale);
    Audit result{chosen,{},{},{}};
    const auto& base=locales_.at(fallback_);
    const auto& dict=locales_.at(chosen==pseudoTag?fallback_:chosen);
    for(const auto& [key,text]:base.items()){
        if(!dict.contains(key))result.missing.push_back(key);
        else if(placeholders(text)!=placeholders(dict.at(key)))result.placeholderMismatch.push_back(key);
    }
    for(const auto& [key,_]:dict.items())if(!base.contains(key))result.extra.push_back(key);
    return result;
}
Json Catalog::document()const{
    return {{"version",1},{"fallback",fallback_},{"locales",locales_},{"assets",assets_}};
}
}

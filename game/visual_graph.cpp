#include "game/visual_graph.hpp"
#include <algorithm>
#include <array>
#include <fstream>
#include <functional>
#include <limits>
#include <map>
#include <set>
#include <string_view>
#include <utility>
#include <vector>

namespace pixel::game::visual {
Error::Error(std::string code,std::string loc,std::string detail,Json extra)
    :std::runtime_error(code+": "+loc+": "+detail),diagnostic_{{"code",code},{"location",loc},{"message",detail}}{
    diagnostic_.update(extra);
}
namespace {
void fail(std::string code,const std::string& loc,std::string detail,Json extra=Json::object()){
    throw Error(std::move(code),loc,std::move(detail),std::move(extra));
}
using Names=std::vector<std::string>;
Names keys(const Json& obj){
    Names result;
    for(auto it=obj.begin();it!=obj.end();++it)result.push_back(it.key());
    return result;
}
void exact(const Json& data,Names required,const std::string& loc){
    if(!data.is_object()||data.size()!=required.size()||
       !std::all_of(required.begin(),required.end(),[&](const auto& key){return data.contains(key);})){
        std::sort(required.begin(),required.end());
        fail("GRAPH_SCHEMA",loc,"Unexpected or missing fields.",{{"expected",required}});
    }
}
bool letter(char c){return (c>='A'&&c<='Z')||(c>='a'&&c<='z');}
std::string id(const Json& data,const std::string& loc){
    if(data.is_string()){
        const auto& s=data.get_ref<const std::string&>();
        if(!s.empty()&&s.size()<=64&&letter(s.front())&&
           std::all_of(s.begin(),s.end(),[](char c){return letter(c)||(c>='0'&&c<='9')||c=='_'||c=='.'||c=='-';}))
            return s;
    }
    fail("GRAPH_SCHEMA",loc,"Invalid identifier.");
    return {};
}
void map(const Json& data,std::size_t limit,const std::string& loc){
    if(!data.is_object()||data.size()>limit)fail("GRAPH_SCHEMA",loc,"Expected bounded object.");
    for(const auto& key:keys(data))id(key,loc);
}
enum class Type { Bool, Int, Text, Invalid };
const char* label(Type t){
    switch(t){case Type::Bool:return "bool";case Type::Int:return "int";case Type::Text:return "text";default:return nullptr;}
}
Type type(const Json& data){
    if(data=="bool")return Type::Bool;
    if(data=="int")return Type::Int;
    if(data=="text")return Type::Text;
    return Type::Invalid;
}
bool validText(std::string_view s){
    if(s.size()>1024)return false;
    // Strict scalar UTF-8, including in programmatically constructed Json values.
    std::size_t count=0;
    for(std::size_t i=0;i<s.size();){
        if(++count>256)return false;
        const auto first=static_cast<unsigned char>(s[i++]);
        if(first<=0x7f)continue;
        const int tail=(first>=0xc2&&first<=0xdf)?1:(first>=0xe0&&first<=0xef)?2:(first>=0xf0&&first<=0xf4)?3:0;
        if(!tail||s.size()-i<static_cast<std::size_t>(tail))return false;
        const auto second=static_cast<unsigned char>(s[i]);
        if((first==0xe0&&second<0xa0)||(first==0xed&&second>=0xa0)||
           (first==0xf0&&second<0x90)||(first==0xf4&&second>0x8f))return false;
        for(int n=0;n<tail;++n)if((static_cast<unsigned char>(s[i++])&0xc0)!=0x80)return false;
    }
    return true;
}
std::int32_t int32(const Json& data,const std::string& loc){
    if(data.is_number_unsigned()){
        const auto upper=static_cast<std::uint64_t>(std::numeric_limits<std::int32_t>::max());
        if(data.get<std::uint64_t>()<=upper)return data.get<std::int32_t>();
    }else if(data.is_number_integer()){
        const auto n=data.get<std::int64_t>();
        if(n>=std::numeric_limits<std::int32_t>::min()&&n<=std::numeric_limits<std::int32_t>::max())return static_cast<std::int32_t>(n);
    }
    fail("GRAPH_RANGE",loc,"Signed 32-bit integer overflow.");
    return 0;
}
Json typenameOrNull(Type t){const auto s=label(t);return s?Json(s):Json(nullptr);}
Type scalar(const Json& data,const std::string& loc,Type expected=Type::Invalid){
    const auto actual=data.is_boolean()?Type::Bool:data.is_number_integer()?Type::Int:data.is_string()?Type::Text:Type::Invalid;
    if(actual==Type::Invalid||(expected!=Type::Invalid&&expected!=actual))
        fail("GRAPH_TYPE",loc,"Scalar type mismatch.",{{"expected",typenameOrNull(expected)},{"actual",typenameOrNull(actual)}});
    if(actual==Type::Int)int32(data,loc);
    if(actual==Type::Text&&!validText(data.get_ref<const std::string&>()))
        fail("GRAPH_RANGE",loc,"Expected at most 256 Unicode scalar values.");
    return actual;
}
using Eval=std::function<Json(const Json&,const Json&)>;
struct Expression { Type type; Eval eval; };
Expression expression(const Json& data,const Json& vars,const Json& args,const std::string& loc,int level=0){
    if(level>16)fail("GRAPH_LIMIT",loc,"Expression nesting exceeds 16.");
    if(!data.is_object()||data.size()!=1)fail("GRAPH_SCHEMA",loc,"Expected a single expression operator.");
    const auto op=data.begin().key();
    const auto& arg=data.begin().value();
    if(op=="const")return {scalar(arg,loc),[arg](const Json&,const Json&){return arg;}};
    if(op=="var"||op=="arg"){
        const auto key=id(arg,loc);
        const auto& types=op=="var"?vars:args;
        if(!types.contains(key))fail("GRAPH_REFERENCE",loc,"Unknown variable or event argument.",{{"name",key}});
        return {type(types.at(key)),[key,variable=op=="var"](const Json& s,const Json& e){return (variable?s:e).at(key);}};
    }
    if(op=="not"){
        auto in=expression(arg,vars,args,loc+"/not",level+1);
        if(in.type!=Type::Bool)fail("GRAPH_TYPE",loc,"not requires bool.");
        return {Type::Bool,[f=std::move(in.eval)](const Json& s,const Json& e){return !f(s,e).get<bool>();}};
    }
    if(op!="and"&&op!="or"&&op!="eq"&&op!="lt"&&op!="add"&&op!="sub"&&op!="mul")
        fail("GRAPH_OPCODE",loc,"Unknown expression operator.",{{"operator",op}});
    if(!arg.is_array()||arg.size()!=2)fail("GRAPH_SCHEMA",loc,"Expected two operands.");
    auto lhs=expression(arg.at(0),vars,args,loc+"/0",level+1);
    auto rhs=expression(arg.at(1),vars,args,loc+"/1",level+1);
    if(op=="eq"){
        if(lhs.type!=rhs.type)fail("GRAPH_TYPE",loc,"eq requires the same scalar type on both sides.");
        return {Type::Bool,[a=std::move(lhs.eval),b=std::move(rhs.eval)](const Json& s,const Json& e){return a(s,e)==b(s,e);}};
    }
    const auto want=(op=="and"||op=="or")?Type::Bool:Type::Int;
    if(lhs.type!=want||rhs.type!=want)fail("GRAPH_TYPE",loc,op+" requires "+label(want)+" operands.");
    if(op=="and")return {Type::Bool,[a=std::move(lhs.eval),b=std::move(rhs.eval)](const Json& s,const Json& e){return a(s,e).get<bool>()&&b(s,e).get<bool>();}};
    if(op=="or")return {Type::Bool,[a=std::move(lhs.eval),b=std::move(rhs.eval)](const Json& s,const Json& e){return a(s,e).get<bool>()||b(s,e).get<bool>();}};
    if(op=="lt")return {Type::Bool,[a=std::move(lhs.eval),b=std::move(rhs.eval)](const Json& s,const Json& e){return a(s,e).get<std::int64_t>()<b(s,e).get<std::int64_t>();}};
    return {Type::Int,[a=std::move(lhs.eval),b=std::move(rhs.eval),op,loc](const Json& s,const Json& e){
        const auto x=a(s,e).get<std::int64_t>(),y=b(s,e).get<std::int64_t>();
        return int32(op=="add"?x+y:op=="sub"?x-y:x*y,loc);
    }};
}
Eval typed(const Json& data,const Json& vars,const Json& args,const std::string& loc,Type expected){
    auto expr=expression(data,vars,args,loc);
    if(expr.type!=expected)fail("GRAPH_TYPE",loc,"Unexpected expression type.",
                               {{"expected",label(expected)},{"actual",label(expr.type)}});
    return std::move(expr.eval);
}
void signature(const Json& data,const std::string& loc){
    map(data,16,loc);
    for(const auto& value:data)if(type(value)==Type::Invalid)fail("GRAPH_TYPE",loc,"Unknown signal/event field type.");
}
void values(const Json& data,const Json& declaration,const std::string& loc){
    exact(data,keys(declaration),loc);
    for(auto it=declaration.begin();it!=declaration.end();++it)
        scalar(data.at(it.key()),loc+"/"+it.key(),type(it.value()));
}
constexpr int kMaxSteps=10000;
const std::map<std::string,Names> ops{
    {"branch",{"op","condition","then","else"}},{"jump",{"op","next"}},{"set",{"op","var","value","next"}},
    {"emit",{"op","signal","payload","next"}},{"stop",{"op"}}
};
struct Node {
    std::string op, variable;
    Eval expression;
    std::map<std::string,Eval> payload;
    Names edges;
};
struct Event {
    Json args;
    std::string entry;
    std::map<std::string,Node> nodes;
    Names cycles;
};
Event compileEvent(const Json& event,const Json& vars,const Json& signals,const std::string& loc){
    exact(event,{"args","entry","nodes"},loc);
    const auto& args=event.at("args");
    signature(args,loc+"/args");
    auto entry=id(event.at("entry"),loc+"/entry");
    const auto& nodes=event.at("nodes");
    map(nodes,128,loc+"/nodes");
    if(!nodes.contains(entry))fail("GRAPH_REFERENCE",loc+"/entry","Unknown entry node.");
    Event result{args,entry,{},{}};
    for(auto it=nodes.begin();it!=nodes.end();++it){
        const auto key=it.key(),path=loc+"/nodes/"+key;
        const auto& node=it.value();
        if(!node.is_object()||!node.contains("op")||!node.at("op").is_string()||
           !ops.contains(node.at("op").get_ref<const std::string&>()))fail("GRAPH_OPCODE",path,"Unknown node operation.");
        const auto op=node.at("op").get<std::string>();
        exact(node,ops.at(op),path);
        Node compiled;compiled.op=op;
        const auto edges=op=="branch"?Names{"then","else"}:op=="stop"?Names{}:Names{"next"};
        for(const auto& edge:edges){
            const auto target=id(node.at(edge),path+"/"+edge);
            if(!nodes.contains(target))fail("GRAPH_REFERENCE",path,"Unknown flow target.",{{"target",target}});
            compiled.edges.push_back(target);
        }
        if(op=="branch")compiled.expression=typed(node.at("condition"),vars,args,path+"/condition",Type::Bool);
        if(op=="set"){
            compiled.variable=id(node.at("var"),path+"/var");
            if(!vars.contains(compiled.variable))fail("GRAPH_REFERENCE",path+"/var","Unknown variable.",{{"name",compiled.variable}});
            compiled.expression=typed(node.at("value"),vars,args,path+"/value",type(vars.at(compiled.variable)));
        }
        if(op=="emit"){
            compiled.variable=id(node.at("signal"),path+"/signal");
            if(!signals.contains(compiled.variable))fail("GRAPH_REFERENCE",path+"/signal","Unknown signal.",{{"name",compiled.variable}});
            const auto& sig=signals.at(compiled.variable);
            const auto& payload=node.at("payload");
            exact(payload,keys(sig),path+"/payload");
            for(auto j=sig.begin();j!=sig.end();++j)
                compiled.payload.emplace(j.key(),typed(payload.at(j.key()),vars,args,path+"/payload/"+j.key(),type(j.value())));
        }
        result.nodes.emplace(key,std::move(compiled));
    }
    std::set<std::string> seen,active,cycles;
    const std::function<void(const std::string&)> visit=[&](const std::string& key){
        if(active.contains(key))cycles.insert(key);
        if(!seen.insert(key).second)return;
        active.insert(key);
        for(const auto& next:result.nodes.at(key).edges)visit(next);
        active.erase(key);
    };
    visit(entry);
    if(seen.size()!=nodes.size()){
        Names unreachable;for(const auto& key:keys(nodes))if(!seen.contains(key))unreachable.push_back(key);
        fail("GRAPH_UNREACHABLE",loc+"/nodes","Unreachable nodes.",{{"nodes",unreachable}});
    }
    if(std::none_of(result.nodes.begin(),result.nodes.end(),[](const auto& kv){return kv.second.op=="stop";}))
        fail("GRAPH_NO_EXIT",loc+"/nodes","Event requires a reachable stop.");
    result.cycles=Names(cycles.begin(),cycles.end());
    return result;
}
}
struct Graph::Impl {
    Json defaults=Json::object(),types=Json::object(),signals;
    std::map<std::string,Event> events;
};
Graph::Graph(const Json& spec){
    auto compiled=std::make_shared<Impl>();
    exact(spec,{"schema","variables","signals","events"},"/");
    if(!spec.at("schema").is_number_integer()||spec.at("schema")!=1)fail("GRAPH_SCHEMA","/schema","Expected schema 1.");
    const auto& vars=spec.at("variables");map(vars,64,"/variables");
    for(auto it=vars.begin();it!=vars.end();++it){
        const auto loc="/variables/"+it.key();const auto& item=it.value();
        exact(item,{"type","initial"},loc);
        const auto t=type(item.at("type"));
        if(t==Type::Invalid)fail("GRAPH_TYPE",loc,"Unknown variable type.");
        scalar(item.at("initial"),loc+"/initial",t);
        compiled->types[it.key()]=item.at("type");
        compiled->defaults[it.key()]=item.at("initial");
    }
    compiled->signals=spec.at("signals");map(compiled->signals,32,"/signals");
    for(auto it=compiled->signals.begin();it!=compiled->signals.end();++it)signature(it.value(),"/signals/"+it.key());
    const auto& events=spec.at("events");map(events,32,"/events");
    if(events.empty())fail("GRAPH_SCHEMA","/events","Declare at least one event.");
    for(auto it=events.begin();it!=events.end();++it)
        compiled->events.emplace(it.key(),compileEvent(it.value(),compiled->types,compiled->signals,"/events/"+it.key()));
    impl_=std::move(compiled);
}
Json Graph::initial() const {return impl_->defaults;}
Json Graph::inspect() const{
    auto events=Json::object();
    for(const auto& [name,event]:impl_->events)
        events[name]={{"args",event.args},{"entry",event.entry},{"nodes",event.nodes.size()},{"cycle_entries",event.cycles}};
    return {{"variables",impl_->types},{"signals",impl_->signals},{"events",std::move(events)}};
}
Json Graph::run(const Json& inputs,const Json& state,int maxSteps,int traceLimit) const{
    if(maxSteps<1||maxSteps>kMaxSteps)fail("GRAPH_LIMIT","/max_steps","Expected instruction budget 1–10000.");
    if(traceLimit<0||traceLimit>kMaxSteps)fail("GRAPH_LIMIT","/trace_limit","Expected trace size 0–10000.");
    if(!inputs.is_array()||inputs.size()>128)fail("GRAPH_SCHEMA","/inputs","Expected at most 128 event inputs.");
    auto current=state.is_null()?initial():state;
    values(current,impl_->types,"/state");
    Json signals=Json::array(),trace=Json::array();
    int steps=0;
    for(std::size_t i=0;i<inputs.size();++i){
        const auto loc="/inputs/"+std::to_string(i);
        const auto& input=inputs.at(i);
        exact(input,{"event","args"},loc);
        const auto name=id(input.at("event"),loc+"/event");
        if(!impl_->events.contains(name))fail("GRAPH_REFERENCE",loc+"/event","Unknown input event.");
        const auto& event=impl_->events.at(name);
        const auto& args=input.at("args");
        values(args,event.args,loc+"/args");
        auto next=event.entry;
        for(;;){
            if(steps>=maxSteps)fail("GRAPH_BUDGET",loc,"Instruction budget exhausted.",{{"event",name},{"node",next},{"steps",steps}});
            ++steps;
            const auto& node=event.nodes.at(next);
            const auto& op=node.op;
            const bool traced=steps<=traceLimit;
            Json row;
            if(traced)row={{"step",steps},{"event_index",i},{"event",name},{"node",next},{"op",op}};
            std::size_t branch=0;
            if(op=="set"){
                auto value=node.expression(current,args);
                if(traced){row["variable"]=node.variable;row["before"]=current.at(node.variable);row["after"]=value;}
                current.at(node.variable)=std::move(value);
            }else if(op=="emit"){
                auto payload=Json::object();
                for(const auto& [key,fn]:node.payload)payload[key]=fn(current,args);
                if(signals.size()>=256)fail("GRAPH_LIMIT",loc,"Signal budget exhausted.",{{"event",name},{"node",next},{"steps",steps}});
                signals.push_back({{"event_index",i},{"signal",node.variable},{"payload",std::move(payload)}});
                if(traced)row["signal"]=node.variable;
            }else if(op=="branch"){
                const bool condition=node.expression(current,args).get<bool>();
                if(traced)row["condition"]=condition;
                branch=condition?0:1;
            }
            if(traced){
                row["next"]=node.edges.empty()?Json(nullptr):Json(node.edges.at(branch));
                trace.push_back(std::move(row));
            }
            if(node.edges.empty())break;
            next=node.edges.at(branch);
        }
    }
    return {{"state",std::move(current)},{"signals",std::move(signals)},{"steps",steps},
            {"trace_omitted",steps-static_cast<int>(trace.size())},{"trace",std::move(trace)}};
}
Graph load(const std::filesystem::path& path){
    constexpr std::size_t cap=256*1024;
    std::error_code ec;
    const auto loc=path.string();
    if(!std::filesystem::is_regular_file(path,ec))fail("GRAPH_INPUT",loc,"Not a regular file.");
    std::ifstream file(path,std::ios::binary);
    if(!file)fail("GRAPH_INPUT",loc,"Could not read graph file.");
    std::string contents(cap+1,'\0');
    file.read(contents.data(),static_cast<std::streamsize>(contents.size()));
    if(file.bad())fail("GRAPH_INPUT",loc,"Could not read graph file.");
    contents.resize(static_cast<std::size_t>(file.gcount()));
    if(contents.size()>cap)fail("GRAPH_LIMIT",loc,"Input file exceeds 256 KiB.");
    std::vector<std::set<std::string>> objectKeys;
    const Json::parser_callback_t inspect=[&](int depth,Json::parse_event_t ev,Json& value){
        using Ev=Json::parse_event_t;
        if(depth>64)fail("GRAPH_LIMIT",loc,"JSON document exceeds parser nesting limit.");
        if(ev==Ev::object_start)objectKeys.emplace_back();
        else if(ev==Ev::object_end)objectKeys.pop_back();
        else if(ev==Ev::key&&!objectKeys.back().insert(value.get<std::string>()).second)
            fail("GRAPH_INPUT",loc,"Duplicate JSON key.");
        return true;
    };
    try{return Graph(Json::parse(contents,inspect));}
    catch(const Json::exception&){fail("GRAPH_INPUT",loc,"Invalid UTF-8 JSON.");}
    throw std::logic_error("unreachable visual graph parser branch");
}
namespace {
const std::map<std::string,Names> bindings{
    {"interact",{"actor"}},{"coin",{"item"}},{"goal",{}},{"dialogue_end",{}},{"step",{}}
};
}
Session::Session(Graph graph,int maxSteps):graph_(std::move(graph)),maxSteps_(maxSteps){
    if(maxSteps_<1||maxSteps_>kMaxSteps)fail("GRAPH_LIMIT","/max_steps","Expected instruction budget 1–10000.");
    const auto events=graph_.inspect().at("events");
    for(auto it=events.begin();it!=events.end();++it){
        const auto& name=it.key();
        const auto& args=it.value().at("args");
        const auto loc="/events/"+name+"/args";
        if(!bindings.contains(name))fail("GRAPH_NATIVE_BINDING",loc,"Unsupported native event.");
        const auto& fields=bindings.at(name);
        if(args.size()!=fields.size()+1||!args.contains("frame")||args.at("frame")!="int"||
           std::any_of(fields.begin(),fields.end(),[&](const std::string& field){return !args.contains(field)||args.at(field)!="text";}))
            fail("GRAPH_NATIVE_BINDING",loc,"Unsupported native event signature.");
        events_.insert(name);
    }
    reset();
}
void Session::reset(){
    state_=graph_.initial();
    signals_=Json::array();
    totalSignals_=0;
    lastFrame_=-1;
}
void Session::observeFrame(const Json& report){
    constexpr auto loc="/portable_visual_script";
    if(!report.is_object()||!report.contains("frame")||!report.at("frame").is_number_integer()||
       report.at("frame").get<long double>()!=static_cast<long double>(lastFrame_)+1||
       lastFrame_==std::numeric_limits<std::int32_t>::max()||
       !report.contains("events")||!report.at("events").is_array()||report.at("events").size()>128)
        fail("GRAPH_NATIVE_FRAME",loc,"Nonconsecutive or invalid native frame.");
    const int frame=lastFrame_+1;
    auto input=Json::array();
    for(const auto& event:report.at("events")){
        if(!event.is_object()||!event.contains("type")||!event.at("type").is_string())
            fail("GRAPH_NATIVE_FRAME",loc,"Malformed native event.");
        const auto& name=event.at("type").get_ref<const std::string&>();
        if(!events_.contains(name))continue;
        Json args={{"frame",frame}};
        for(const auto& field:bindings.at(name))
            args[field]=event.contains(field)?event.at(field):Json(nullptr);
        input.push_back({{"event",name},{"args",std::move(args)}});
    }
    if(!input.empty()){
        auto result=graph_.run(input,state_,maxSteps_);
        auto emitted=signals_;
        const auto& newSignals=result.at("signals");
        for(auto signal:newSignals){signal["frame"]=frame;emitted.push_back(std::move(signal));}
        if(emitted.size()>32)emitted.erase(emitted.begin(),emitted.begin()+static_cast<std::ptrdiff_t>(emitted.size()-32));
        state_=std::move(result.at("state"));
        signals_=std::move(emitted);
        totalSignals_+=newSignals.size();
    }
    lastFrame_=frame;
}
Json Session::inspect() const{
    return {{"state",state_},{"last_frame",lastFrame_},{"total_signals",totalSignals_},{"recent_signals",signals_}};
}
}

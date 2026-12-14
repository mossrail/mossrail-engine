#include "game/visual_graph.hpp"
#include <fstream>
#include <iostream>
#include <string_view>

int main(int argc,char** argv){
    using namespace pixel::game::visual;
    if(argc<3||argc>4)return 64;
    try{
        const auto graph=load(argv[1]);
        const std::string_view mode=argv[2];
        if(mode=="inspect")std::cout<<graph.inspect().dump()<<'\n';
        else if(mode=="run"){
            auto request=pixel::Json::parse(std::cin);
            std::cout<<graph.run(request.at("inputs"),request.value("state",pixel::Json(nullptr)),
                                 request.value("max_steps",1024),request.value("trace_limit",0)).dump()<<'\n';
        }else if(mode=="session"){
            Session player(graph,argc==4?std::stoi(argv[3]):1024);
            std::string row;
            while(std::getline(std::cin,row)){
                auto input=pixel::Json::parse(row);
                try{
                    if(input.is_string()&&input=="reset")player.reset();
                    else player.observeFrame(input);
                    std::cout<<player.inspect().dump()<<'\n';
                }catch(const Error& e){
                    std::cout<<pixel::Json{{"diagnostic",e.diagnostic()},{"preserved",player.inspect()}}.dump()<<'\n';
                }
            }
        }else return 64;
    }catch(const Error& e){std::cout<<e.diagnostic().dump()<<'\n';return 2;}
    return 0;
}

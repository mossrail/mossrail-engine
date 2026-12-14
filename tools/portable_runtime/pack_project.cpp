#include "project_codec.hpp"
#include <fstream>
#include <iostream>

int main(int argc,char** argv) {
    if(argc!=3) { std::cerr<<"usage: pack_project PROJECT OUTPUT.inc\n"; return 2; }
    try {
        pixel::Project p=pixel::loadProject(argv[1]);
        pixel::portable_runtime::Writer writer;
        uint32_t version=pixel::portable_runtime::snapshotVersion;
        writer(version,p);
        if(writer.bytes.size() > 8u*1024*1024) { std::cerr<<"portable snapshot exceeds 8 MiB\n"; return 1; }
        std::ofstream out(argv[2]); out.exceptions(std::ios::badbit|std::ios::failbit);
        for(size_t i=0;i<writer.bytes.size();++i)
            out<<int(writer.bytes[i])<<','<<((i+1)%28?' ':'\n');
        out<<'\n';
        out.close();
        std::cout<<p.seed<<'\n';
    } catch(const std::exception& e) { std::cerr<<e.what()<<'\n'; return 1; }
}

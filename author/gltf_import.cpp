#include "author/gltf_import.hpp"
#include <algorithm>
#include <array>
#include <bit>
#include <cmath>
#include <map>
#include <optional>
#include <span>

namespace pixel::author {
namespace {
constexpr size_t capacity=16*1024*1024;
constexpr size_t jsonLimit=1024*1024;
constexpr size_t elementLimit=4096;
constexpr size_t maxTriangles=384;
constexpr auto emptyArray=[]{return Json::array();};
constexpr std::string_view base64="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";

[[noreturn]] void fail(std::string message,std::string pointer){throw Error(std::move(message),std::move(pointer));}
uint32_t little(std::span<const uint8_t> bytes,size_t at,size_t count=4) {
    uint32_t v=0;
    for(size_t i=0;i<count;++i) v|=uint32_t(bytes[at+i])<<(8*i);
    return v;
}
size_t number(const Json& j,size_t min,size_t max,const std::string& p) {
    return size_t(integer(j,int(min),int(max),p));
}
size_t member(const Json& j,const char* field,size_t max,const std::string& p,size_t fallback=0) {
    if(!j.contains(field)) return fallback;
    return number(j[field],0,max,p+"/"+field);
}
size_t indexOf(const Json& arr,const Json& index,const std::string& p) {
    if(!arr.is_array()||arr.empty()) fail("accessor references an absent array",p);
    return number(index,0,arr.size()-1,p);
}
void object(const Json& j,const std::string& p){if(!j.is_object())fail("expected object",p);}
Json array(const Json& j,const char* field,size_t lim,const std::string& p="") {
    if(!j.contains(field))return emptyArray();
    const auto& a=j[field];list(a,0,lim,p+"/"+field);
    return a;
}
struct Document {Json model; Bytes bin; bool glb=false,hasBin=false;};
Json parseJson(std::span<const uint8_t> src) {
    if(src.size()>jsonLimit)fail("JSON budget exceeded","/");
    // The library does not limit recursive parse depth. Bound it before invoking
    // it, accounting for escaped strings; leave syntax validation to the parser.
    bool quoted=false,escaped=false;int depth=0;
    for(uint8_t c:src){
        if(quoted){
            if(escaped)escaped=false;
            else if(c=='\\')escaped=true;
            else if(c=='"')quoted=false;
        }else if(c=='"')quoted=true;
        else if(c=='{'||c=='['){ if(++depth>48) fail("JSON nesting budget exceeded","/"); }
        else if(c=='}'||c==']'){ if(--depth<0) fail("invalid JSON structure","/"); }
    }
    try {
        auto j=Json::parse(src.begin(),src.end());
        object(j,"/");return j;
    }catch(const Json::exception&){fail("invalid glTF JSON","/");}
}
Document source(std::span<const uint8_t> src) {
    if(src.size()<4||little(src,0)!=0x46546c67) return {parseJson(src),{},false,false};
    if(src.size()<20||little(src,4)!=2||little(src,8)!=src.size())
        fail("invalid GLB 2.0 header or declared length","/glb/header");
    Document result;result.glb=true;
    size_t at=12, chunks=0;bool jsonSeen=false;
    while(at<src.size()){
        if(src.size()-at<8||++chunks>16)fail("invalid or excessive GLB chunks","/glb/chunks");
        size_t length=little(src,at);uint32_t type=little(src,at+4);at+=8;
        if(length%4||length>src.size()-at)fail("invalid GLB chunk bounds","/glb/chunks");
        auto chunk=src.subspan(at,length);at+=length;
        if(chunks==1&&type!=0x4e4f534a)fail("first GLB chunk must be JSON","/glb/chunks");
        if(type==0x4e4f534a){
            if(jsonSeen)fail("multiple JSON chunks","/glb/chunks");
            result.model=parseJson(chunk);jsonSeen=true;
        }else if(type==0x004e4942){
            if(result.hasBin||chunks!=2)fail("BIN chunk must be unique and follow JSON","/glb/chunks");
            result.hasBin=true;result.bin.assign(chunk.begin(),chunk.end());
        }
    }
    if(!jsonSeen)fail("missing GLB JSON chunk","/glb/chunks");
    return result;
}
Bytes decode(std::string_view code,size_t expected,const std::string& p) {
    if(code.size()%4||code.size()>(expected+2)/3*4)fail("invalid base64 size",p);
    Bytes bytes;bytes.reserve(expected);
    for(size_t i=0;i<code.size();i+=4) {
        unsigned b[4]{};unsigned pad=0;
        for(size_t j=0;j<4;++j){
            if(code[i+j]=='='){
                if(j<2||i+4!=code.size())fail("invalid base64 padding",p);
                ++pad;
            }else{
                auto pos=base64.find(code[i+j]);
                if(pad||pos==std::string_view::npos)fail("invalid base64 alphabet",p);
                b[j]=unsigned(pos);
            }
        }
        if((pad==2&&(b[1]&15))||(pad==1&&(b[2]&3)))fail("invalid base64 padding bits",p);
        bytes.push_back(uint8_t(b[0]<<2|b[1]>>4));
        if(pad<2)bytes.push_back(uint8_t(b[1]<<4|b[2]>>2));
        if(pad<1)bytes.push_back(uint8_t(b[2]<<6|b[3]));
    }
    if(bytes.size()!=expected)fail("decoded length does not match buffer",p);
    return bytes;
}
struct V {
    double x{},y{},z{};
    Json j() const{return {x,y,z};}
};
V operator-(V a,V b){return {a.x-b.x,a.y-b.y,a.z-b.z};}
V operator*(V a,double b){return {a.x*b,a.y*b,a.z*b};}
double length(V a){return std::hypot(a.x,a.y,a.z);}
using Mat=std::array<double,16>;
constexpr Mat identity{1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1};
Mat mul(const Mat& a,const Mat& b){
    Mat r{};
    for(int i=0;i<4;++i)
        for(int j=0;j<4;++j)
            for(int k=0;k<4;++k)r[i*4+j]+=a[k*4+j]*b[i*4+k];
    for(double x:r)if(!std::isfinite(x)||std::abs(x)>1e12)fail("composed transform outside bounds","/nodes");
    return r;
}
V point3(const Json& j,const std::string& p,double bound) {
    list(j,3,3,p);
    return {real(j[0],-bound,bound,p),real(j[1],-bound,bound,p),real(j[2],-bound,bound,p)};
}
Mat transform(const Json& n,const std::string& p) {
    if(n.contains("matrix")){
        if(n.contains("translation")||n.contains("rotation")||n.contains("scale"))fail("matrix and TRS are mutually exclusive",p);
        const auto& j=n["matrix"];list(j,16,16,p+"/matrix");
        Mat m{};for(size_t i=0;i<m.size();++i)m[i]=real(j[i],-1e8,1e8,p+"/matrix");
        if(std::abs(m[3])+std::abs(m[7])+std::abs(m[11])+std::abs(m[15]-1)>1e-10)
            fail("matrix must be affine",p+"/matrix");
        return m;
    }
    V t=n.contains("translation")?point3(n["translation"],p+"/translation",1e8):V{};
    V s=n.contains("scale")?point3(n["scale"],p+"/scale",1e6):V{1,1,1};
    Mat r=identity;
    if(n.contains("rotation")){
        const auto& q=n["rotation"];list(q,4,4,p+"/rotation");
        double x=real(q[0],-1.001,1.001,p+"/rotation"),y=real(q[1],-1.001,1.001,p+"/rotation"),
            z=real(q[2],-1.001,1.001,p+"/rotation"),w=real(q[3],-1.001,1.001,p+"/rotation");
        auto d=std::sqrt(x*x+y*y+z*z+w*w);
        if(std::abs(d-1)>.001)fail("rotation must be a unit quaternion",p+"/rotation");
        x/=d;y/=d;z/=d;w/=d;
        r={1-2*(y*y+z*z),2*(x*y+z*w),2*(x*z-y*w),0,
           2*(x*y-z*w),1-2*(x*x+z*z),2*(y*z+x*w),0,
           2*(x*z+y*w),2*(y*z-x*w),1-2*(x*x+y*y),0,0,0,0,1};
    }
    const double scale[]{s.x,s.y,s.z};
    for(int i=0;i<3;++i)for(int j=0;j<3;++j)r[i*4+j]*=scale[i];
    r[12]=t.x;r[13]=t.y;r[14]=t.z;
    return r;
}
V apply(const Mat& m,V a,const std::string& p) {
    const V r={a.x*m[0]+a.y*m[4]+a.z*m[8]+m[12],a.x*m[1]+a.y*m[5]+a.z*m[9]+m[13],
               a.x*m[2]+a.y*m[6]+a.z*m[10]+m[14]};
    if(!std::isfinite(length(r))||length(r)>1e12)fail("transformed POSITION outside bounds",p);
    return r;
}
double determinant(const Mat& m){
    return m[0]*(m[5]*m[10]-m[6]*m[9])+m[1]*(m[6]*m[8]-m[4]*m[10])+m[2]*(m[4]*m[9]-m[5]*m[8]);
}
std::array<std::string,3> ramp(std::array<double,3> rgb) {
    auto srgb=[](double c){return c<=.0031308?12.92*c:1.055*std::pow(c,1/2.4)-.055;};
    std::array<std::string,3> out;
    static const double level[]={.55,.82,1};
    for(int i=0;i<3;++i){
        out[i]="#";
        for(auto c:rgb){
            unsigned v=unsigned(std::clamp(std::lround(srgb(c*level[i])*255),0L,255L));
            out[i]+="0123456789abcdef"[v>>4];out[i]+="0123456789abcdef"[v&15];
        }
    }
    return out;
}
enum class Attribute { Position,Index,Texcoord };
struct Access {std::span<const uint8_t> bytes;size_t start{},stride{},count{},size{};};
struct Mesh {
    std::vector<V> vertices;std::vector<std::array<size_t,3>> triangles;
    std::vector<std::array<double,2>> texcoords;
    std::string material,texture;
    std::array<double,3> rgb{1,1,1};
};
struct Model {
    const Json& j;
    Json nodes,meshes,materials,views,accessors,sceneList,textureList,samplers,images;
    const Path directory;
    std::vector<Bytes> buffers;
    std::vector<uint8_t> visited;
    std::vector<Mesh> baked;
    Json palette=Json::object(),warnings=Json::array();
    Json maps=Json::object(),imageHashes=Json::object();
    size_t totalTriangles=0,scene=0,texturePixels=0;
    explicit Model(const Document& d,const Path& root)
      :j(d.model),nodes(array(j,"nodes",512)),meshes(array(j,"meshes",128)),materials(array(j,"materials",128)),
       views(array(j,"bufferViews",512)),accessors(array(j,"accessors",512)),sceneList(array(j,"scenes",64)),
       textureList(array(j,"textures",128)),samplers(array(j,"samplers",128)),images(array(j,"images",128)),directory(root),visited(nodes.size()) {
        const auto& asset=required(j,"asset","");object(asset,"/asset");
        if(string(required(asset,"version","/asset"),"/asset/version")!="2.0")
            fail("supported subset is glTF 2.0","/asset/version");
        if(asset.contains("minVersion")&&string(asset["minVersion"],"/asset/minVersion")!="2.0")
            fail("minimum glTF version is unsupported","/asset/minVersion");
        if(!array(j,"extensionsRequired",128).empty())fail("required extensions are unsupported","/extensionsRequired");
        if(!array(j,"animations",128).empty())fail("animation is unsupported by this static importer","/animations");
        if(!array(j,"skins",128).empty())fail("skin is unsupported by this static importer","/skins");
        auto sourceBuffers=array(j,"buffers",8);size_t total=0;
        for(size_t i=0;i<sourceBuffers.size();++i) {
            const auto& b=sourceBuffers[i];const auto p="/buffers/"+std::to_string(i);object(b,p);
            auto size=number(required(b,"byteLength",p),1,capacity,p+"/byteLength");
            if(total+size>capacity)fail("combined buffer budget exceeded",p);
            total+=size;
            Bytes data;
            if(!b.contains("uri")){
                if(i!=0||!d.glb||!d.hasBin||d.bin.size()<size||d.bin.size()-size>3)
                    fail("invalid implicit GLB buffer",p);
                for(size_t i2=size;i2<d.bin.size();++i2)
                    if(d.bin[i2])fail("GLB BIN padding must be zero",p);
                data.assign(d.bin.begin(),d.bin.begin()+size);
            }else{
                if(i==0&&d.hasBin)fail("GLB BIN chunk requires an implicit first buffer",p+"/uri");
                const auto uri=string(b["uri"],p+"/uri");
                constexpr std::string_view oct="data:application/octet-stream;base64,", gltf="data:application/gltf-buffer;base64,";
                if(uri.starts_with(oct))data=decode(std::string_view(uri).substr(oct.size()),size,p+"/uri");
                else if(uri.starts_with(gltf))data=decode(std::string_view(uri).substr(gltf.size()),size,p+"/uri");
                else{
                    if(uri.size()>240||uri.find_first_not_of("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_.-/")!=std::string::npos)
                        fail("buffer URI must be local simple relative path or embedded base64",p+"/uri");
                    try{
                        const auto local=dependencyPath(root,uri);
                        if(!std::filesystem::is_regular_file(local))fail("buffer dependency must be a regular file",p+"/uri");
                        data=readBytes(local,size);
                    }catch(const Error&){fail("invalid, missing, oversized, or out-of-root local buffer",p+"/uri");}
                    if(data.size()!=size)fail("file length does not match buffer byteLength",p);
                }
            }
            buffers.push_back(std::move(data));
        }
        if(d.hasBin&&buffers.empty())fail("GLB BIN chunk is not declared","/buffers");
        if(sceneList.empty())fail("provide a scene with at least one mesh node","/scenes");
        scene=member(j,"scene",sceneList.size()-1,"");
        const auto& selected=sceneList[scene];const auto p="/scenes/"+std::to_string(scene);
        object(selected,p);const auto roots=array(selected,"nodes",512,p);
        for(const auto& rootNode:roots) visit(rootNode,identity,0,p+"/nodes");
        if(baked.empty())fail("selected scene has no supported triangles",p);
        if(j.contains("extensionsUsed")&&!array(j,"extensionsUsed",128).empty())addWarn("Optional extensions were not interpreted.");
    }
    void addWarn(const std::string& w){if(std::find(warnings.begin(),warnings.end(),w)==warnings.end())warnings.push_back(w);}
    Access access(const Json& key,Attribute role,const std::string& p) const {
        const auto& a=accessors[indexOf(accessors,key,p)];
        object(a,"/accessors");
        if(a.contains("sparse"))fail("sparse accessor is unsupported",p);
        if(a.contains("normalized")&&!a["normalized"].is_boolean())fail("normalized accessor flag must be Boolean",p);
        const auto normalized=a.value("normalized",false);
        const auto type=string(required(a,"type",p),p+"/type");
        auto component=number(required(a,"componentType",p),5120,5126,p+"/componentType");
        size_t unit=0,n=1;
        if(role==Attribute::Position && type=="VEC3" && component==5126 && !normalized){unit=4;n=3;}
        else if(role==Attribute::Index && type=="SCALAR" && !normalized &&
               (component==5121||component==5123||component==5125))
            unit=(component==5121?1:component==5123?2:4);
        else if(role==Attribute::Texcoord && type=="VEC2"){
            if(component==5126&&!normalized)unit=4;
            else if(normalized&&(component==5121||component==5123))unit=(component==5121?1:2);
            n=2;
        }
        if(!unit)fail("expected float VEC3 POSITION, unsigned scalar index, or VEC2 float/normalized unsigned TEXCOORD_0",p);
        const auto& v=views[indexOf(views,required(a,"bufferView",p),p+"/bufferView")];
        object(v,"/bufferViews");
        if(buffers.empty())fail("bufferView references a missing buffer",p+"/bufferView");
        const auto index=number(required(v,"buffer",p),0,buffers.size()-1,p+"/buffer");
        const size_t count=number(required(a,"count",p),1,elementLimit,p+"/count"),
            viewLength=number(required(v,"byteLength",p),1,capacity,p+"/byteLength"),
            viewStart=member(v,"byteOffset",capacity,p),
            accessorStart=member(a,"byteOffset",capacity,p),
            stride=member(v,"byteStride",252,p,unit*n);
        if((v.contains("byteStride")&&(role==Attribute::Index||stride<4||stride%4))||
           stride<unit*n||accessorStart%unit||(viewStart+accessorStart)%unit||
           (role!=Attribute::Index&&(accessorStart%4||stride%4)))
            fail("incompatible offset, alignment or stride",p);
        if(viewStart+viewLength>buffers[index].size()||accessorStart+(count-1)*stride+unit*n>viewLength)
            fail("accessor or bufferView exceeds declared bounds",p);
        return {buffers[index],viewStart+accessorStart,stride,count,unit};
    }
    Bytes pngBytes(const Json& image,const std::string& p) const {
        constexpr size_t limit=512*1024;
        object(image,p);
        if(image.contains("mimeType")&&image["mimeType"]!="image/png")
            fail("base-color texture requires PNG; JPEG/KTX are not supported",p+"/mimeType");
        if(image.contains("uri")==image.contains("bufferView"))
            fail("texture image requires either URI or bufferView",p);
        if(image.contains("bufferView")){
            if(!image.contains("mimeType"))fail("embedded texture must declare image/png",p+"/mimeType");
            const auto& view=views[indexOf(views,image["bufferView"],p+"/bufferView")];
            object(view,p+"/bufferView");
            if(view.contains("byteStride"))fail("texture bufferView must not define a stride",p+"/bufferView");
            if(buffers.empty())fail("texture has no buffer",p+"/bufferView");
            const auto& src=buffers[number(required(view,"buffer",p),0,buffers.size()-1,p+"/buffer")];
            const auto at=member(view,"byteOffset",capacity,p);
            const auto n=number(required(view,"byteLength",p),1,limit,p+"/byteLength");
            if(at+n>src.size())fail("texture bufferView exceeds buffer",p+"/bufferView");
            return Bytes(src.begin()+at,src.begin()+at+n);
        }
        const auto uri=string(image["uri"],p+"/uri");
        constexpr std::string_view prefix="data:image/png;base64,";
        if(uri.starts_with(prefix)){
            const auto payload=std::string_view(uri).substr(prefix.size());
            if(payload.size()<4||payload.size()>(limit+2)/3*4||payload.size()%4)
                fail("texture data URI outside budget",p+"/uri");
            const auto expected=payload.size()/4*3-(payload.ends_with("==")?2:payload.ends_with("=")?1:0);
            if(expected>limit)fail("texture data URI outside budget",p+"/uri");
            return decode(payload,expected,p+"/uri");
        }
        if(uri.size()>240||uri.find_first_not_of("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_.-/")!=std::string::npos)
            fail("PNG URI must be local simple relative path or embedded base64",p+"/uri");
        try{
            const auto local=dependencyPath(directory,uri);
            if(!std::filesystem::is_regular_file(local))fail("texture dependency must be a regular file",p+"/uri");
            return readBytes(local,limit);
        }catch(const Error&){fail("invalid, missing, oversized, or out-of-root PNG texture",p+"/uri");}
    }
    std::string texture(const Json& info,const std::string& p) {
        object(info,p);
        if(member(info,"texCoord",4096,p)!=0)fail("only TEXCOORD_0 is supported for base-color",p+"/texCoord");
        if(info.contains("extensions"))fail("texture coordinate extensions are not supported",p+"/extensions");
        const auto idx=indexOf(textureList,required(info,"index",p),p+"/index");
        const auto texname="texture_"+std::to_string(idx);
        if(maps.contains(texname))return texname;
        if(maps.size()>=16)fail("texture count exceeds 16",p);
        const auto& tex=textureList[idx];object(tex,p);
        const auto imgIndex=indexOf(images,required(tex,"source",p),p+"/source");
        const auto imagePath="/images/"+std::to_string(imgIndex);
        auto bytes=pngBytes(images[imgIndex],imagePath);
        constexpr std::array<uint8_t,8> tag{137,80,78,71,13,10,26,10};
        if(bytes.size()<33||!std::equal(tag.begin(),tag.end(),bytes.begin())||
           std::string_view(reinterpret_cast<const char*>(bytes.data()+12),4)!="IHDR")
           fail("base-color texture needs a valid PNG",imagePath);
        auto big=[&](size_t at){return uint32_t(bytes[at])<<24|uint32_t(bytes[at+1])<<16|
                                      uint32_t(bytes[at+2])<<8|bytes[at+3];};
        const auto w=big(16),h=big(20);
        if(w==0||h==0||w>256||h>256||(texturePixels+=size_t(w)*h)>256*256*2)
            fail("texture budget exceeded: up to 256×256 per image",imagePath);
        Image bitmap=decodePng(bytes);
        std::string pixels;pixels.reserve(bitmap.pixels.size()*6);
        constexpr std::string_view digits="0123456789abcdef";
        for(auto p2:bitmap.pixels)for(auto c:{p2.r,p2.g,p2.b}){
            pixels+=digits[c>>4];pixels+=digits[c&15];
        }
        auto wrap=[&](const Json& samp,const char* key){
            switch(member(samp,key,33749,p,10497)){
                case 10497:return "repeat";
                case 33071:return "clamp";
                case 33648:return "mirror";
            }
            fail("unknown glTF sampler wrapping mode",p+"/"+key);
        };
        Json samp=Json::object();
        if(tex.contains("sampler")){
            samp=samplers[indexOf(samplers,tex["sampler"],p+"/sampler")];
            object(samp,p+"/sampler");
            const auto mag=member(samp,"magFilter",9987,p,9728), min=member(samp,"minFilter",9987,p,9728);
            if((mag!=9728&&mag!=9729)||(min!=9728&&min!=9729&&(min<9984||min>9987)))
                fail("invalid glTF sampler filter",p+"/sampler");
            if(mag!=9728||min!=9728)addWarn("Texture filters are rendered as nearest-neighbor in pixel maquettes.");
        }
        maps[texname]={{"size",{w,h}},{"rgb8",std::move(pixels)},{"wrap_s",wrap(samp,"wrapS")},{"wrap_t",wrap(samp,"wrapT")}};
        imageHashes[texname]=hash(bytes);
        return texname;
    }
    void material(const Json& q,Mesh& b,bool hasUv,const std::string& p) {
        std::string name="base";std::array<double,3> rgb{1,1,1};
        if(q.contains("material")){
            const auto index=number(q["material"],0,materials.empty()?0:materials.size()-1,p+"/material");
            const auto& m=materials[indexOf(materials,index,p+"/material")];object(m,"/materials");
            name="material_"+std::to_string(index);
            if(m.contains("alphaMode")&&m["alphaMode"]!="OPAQUE")
                fail("transparent or cut-out material is unsupported",p+"/material/alphaMode");
            if(m.contains("pbrMetallicRoughness")){
                const auto& a=m["pbrMetallicRoughness"];object(a,p+"/pbrMetallicRoughness");
                if(a.contains("baseColorTexture")){
                    if(!hasUv)addWarn("Textures are not sampled without TEXCOORD_0; baseColorFactor is used.");
                    else b.texture=texture(a["baseColorTexture"],p+"/material/baseColorTexture");
                }
                if(a.contains("baseColorFactor")){
                    const auto& j2=a["baseColorFactor"];list(j2,4,4,p+"/baseColorFactor");
                    for(size_t i=0;i<4;++i){
                        const auto v=real(j2[i],0,1,p+"/baseColorFactor");
                        if(i<3)rgb[i]=v;
                    }
                }
            }
        }
        if(!palette.contains(name)){
            if(palette.size()>=32)fail("material budget exceeded",p);
            palette[name]=ramp(rgb);
        }
        b.material=name;b.rgb=rgb;
    }
    void primitive(const Json& q,const Mat& mat,const std::string& p) {
        object(q,p);
        if(q.contains("targets"))fail("morph targets are unsupported",p+"/targets");
        if(member(q,"mode",6,p,4)!=4)fail("only TRIANGLES mode is supported",p+"/mode");
        if(baked.size()>=32)fail("mesh primitive budget exceeded",p);
        const auto& attr=required(q,"attributes",p);object(attr,p+"/attributes");
        auto pos=access(required(attr,"POSITION",p+"/attributes"),Attribute::Position,p+"/attributes/POSITION");
        if(attr.contains("COLOR_0"))addWarn("Vertex colors are not used; baseColorFactor is used.");
        std::optional<Access> indices;
        if(q.contains("indices"))indices=access(q["indices"],Attribute::Index,p+"/indices");
        const auto count=indices?indices->count:pos.count;
        if(count%3||totalTriangles+count/3>maxTriangles)
            fail("indices must form full triangles within the 384 triangle budget",p);
        auto readPosition=[&](size_t vertex){
            V xyz{};double* dst[]={&xyz.x,&xyz.y,&xyz.z};
            for(size_t k=0;k<3;++k){
                *dst[k]=std::bit_cast<float>(little(pos.bytes,pos.start+vertex*pos.stride+k*4));
                if(!std::isfinite(*dst[k])||std::abs(*dst[k])>1e8)
                    fail("nonfinite or unsupported POSITION",p+"/attributes/POSITION");
            }
            return apply(mat,xyz,p+"/attributes/POSITION");
        };
        Mesh b;material(q,b,attr.contains("TEXCOORD_0"),p);
        std::optional<Access> uv;
        if(!b.texture.empty()){
            uv=access(attr["TEXCOORD_0"],Attribute::Texcoord,p+"/attributes/TEXCOORD_0");
            if(uv->count!=pos.count)fail("TEXCOORD_0 count must match POSITION",p+"/attributes/TEXCOORD_0");
        }
        auto readUv=[&](size_t vertex){
            std::array<double,2> r{};
            for(size_t i=0;i<2;++i){
                const auto bits=little(uv->bytes,uv->start+vertex*uv->stride+i*uv->size,uv->size);
                r[i]=uv->size==4?double(std::bit_cast<float>(bits)):double(bits)/(uv->size==1?255.:65535.);
                if(!std::isfinite(r[i])||std::abs(r[i])>1024)
                    fail("TEXCOORD_0 outside supported bounds",p+"/attributes/TEXCOORD_0");
            }
            return r;
        };
        std::map<size_t,size_t> mapped;
        const bool mirrored=determinant(mat)<0;
        for(size_t off=0;off<count;off+=3) {
            std::array<size_t,3> tri{};
            for(size_t c=0;c<3;++c){
                auto n=off+c;
                auto i=indices?little(indices->bytes,indices->start+n*indices->stride,indices->size):n;
                if(i>=pos.count)fail("triangle index exceeds POSITION count",p+"/indices");
                auto [it,inserted]=mapped.emplace(i,b.vertices.size());
                if(inserted){
                    if(b.vertices.size()>=256) fail("primitive exceeds 256 referenced vertices",p);
                    b.vertices.push_back(readPosition(i));
                    if(uv)b.texcoords.push_back(readUv(i));
                }
                tri[c]=it->second;
            }
            if(mirrored)std::swap(tri[1],tri[2]);
            b.triangles.push_back(tri);
        }
        baked.push_back(std::move(b));totalTriangles+=count/3;
    }
    void visit(const Json& nodeId,const Mat& parent,size_t depth,const std::string& pp) {
        if(nodes.empty()||depth>=32)fail("node hierarchy missing or exceeds depth budget",pp);
        const auto i=number(nodeId,0,nodes.size()-1,pp);
        const auto& node=nodes[i];const auto p="/nodes/"+std::to_string(i);
        if(visited[i])fail("scene graph contains a cycle or multiple parents",p);
        visited[i]=1;
        object(node,p);
        if(node.contains("skin")||node.contains("weights"))fail("skinned or morphed node is unsupported",p);
        const auto world=mul(parent,transform(node,p));
        if(node.contains("mesh")){
            const auto& m=meshes[indexOf(meshes,node["mesh"],p+"/mesh")];object(m,p+"/mesh");
            if(m.contains("weights"))fail("morph targets are unsupported",p+"/mesh");
            const auto primitives=array(m,"primitives",32,p+"/mesh");
            if(primitives.empty())fail("mesh contains no primitives",p+"/mesh/primitives");
            for(size_t k=0;k<primitives.size();++k)primitive(primitives[k],world,p+"/mesh/primitives/"+std::to_string(k));
        }
        for(const auto& child:array(node,"children",512,p))visit(child,world,depth+1,p+"/children");
    }
    Json finish(){
        const auto first=baked[0].vertices[0];V low=first,high=first;
        for(const auto& m:baked)for(auto a:m.vertices){
            low={std::min(low.x,a.x),std::min(low.y,a.y),std::min(low.z,a.z)};
            high={std::max(high.x,a.x),std::max(high.y,a.y),std::max(high.z,a.z)};
        }
        const V center={(low.x+high.x)/2,(low.y+high.y)/2,(low.z+high.z)/2};
        const auto dims=high-low;
        const auto largest=std::max({dims.x,dims.y,dims.z});
        if(largest<=1e-10)fail("degenerate transformed model bounds","/meshes");
        const double normalization=4/largest;
        Json out=Json::array();
        for(const auto& m:baked){
            std::vector<V> normalized;
            Json verts=Json::array();
            for(auto a:m.vertices){normalized.push_back((a-center)*normalization);verts.push_back(normalized.back().j());}
            for(const auto& t:m.triangles){
                const auto a=normalized[t[1]]-normalized[t[0]],b=normalized[t[2]]-normalized[t[0]];
                if(length({a.y*b.z-a.z*b.y,a.z*b.x-a.x*b.z,a.x*b.y-a.y*b.x})<1e-9)
                    fail("zero-area or excessively thin triangle after scene normalization","/meshes");
            }
            Json entry={{"vertices",std::move(verts)},{"triangles",m.triangles},{"material",m.material}};
            if(!m.texture.empty()){
                entry["texture"]=m.texture;entry["texcoords"]=m.texcoords;entry["base_color"]=m.rgb;
            }
            out.push_back(std::move(entry));
        }
        Json spec={{"version",1},{"size",{96,96}},{"pixels_per_unit",13},{"light",{-.5,.75,.75}},{"materials",palette},
                   {"meshes",out},{"views",Json::array({{{"id","front"},{"yaw",0},{"pitch",0}},
                   {{"id","iso"},{"yaw",35},{"pitch",24}},{{"id","side"},{"yaw",90},{"pitch",0}}})}};
        if(!maps.empty())spec["textures"]=maps;
        return {{"spec",spec},{"scene_index",scene},{"primitive_count",baked.size()},{"triangle_count",totalTriangles},
                {"material_count",palette.size()},{"texture_count",maps.size()},{"texture_hashes",imageHashes},{"source_bounds",{{"min",low.j()},{"max",high.j()}}},
                {"normalization",{{"center",center.j()},{"scale",normalization}}},{"warnings",warnings}};
    }
};
}
Json importGltf(const Path& input,const Path& output) {
    if(!std::filesystem::is_regular_file(input))fail("input must be a regular file","/");
    auto bytes=readBytes(input,capacity+jsonLimit+1024);
    auto file=source(bytes);
    auto model=Model(file,input.parent_path());
    auto report=model.finish();
    auto dependencyHashes=Json::array();
    for(const auto& buffer:model.buffers)dependencyHashes.push_back(hash(buffer));
    report["buffer_hashes"]=std::move(dependencyHashes);
    auto value=report.at("spec").dump(2)+"\n";
    report.erase("spec");
    report["version"]=1;
    report["format"]=file.glb?"glb2":"gltf2";
    report["maquette_hash"]=hash(value);
    report["input_hash"]=hash(bytes);
    atomicFile(output,value);
    return report;
}
}

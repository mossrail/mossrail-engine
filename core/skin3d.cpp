#include "core/skin3d.hpp"
#include <algorithm>
#include <cmath>
#include <map>
#include <stdexcept>
#include <string_view>
#include <utility>

namespace pixel::pose3d {
namespace {
constexpr std::size_t maxVertices=32768, maxTriangles=65536, maxSamples=256;
constexpr std::size_t maxOutputVertices=262144;
[[noreturn]] void fail(std::string why) { throw std::invalid_argument(std::move(why)); }
void fields(const Json& j,std::initializer_list<std::string_view> allowed,std::string_view label) {
    if (!j.is_object()) fail(std::string(label)+" must be an object");
    for (auto it=j.begin();it!=j.end();++it)
        if (std::find(allowed.begin(),allowed.end(),it.key())==allowed.end())
            fail("Unknown "+std::string(label)+" field: "+it.key());
}
void array(const Json& j,std::size_t min,std::size_t max,std::string_view label) {
    if (!j.is_array()||j.size()<min||j.size()>max)
        fail(std::string(label)+" has invalid array size");
}
double number(const Json& j) {
    if (!j.is_number()) fail("Expected a number");
    const auto v=j.get<double>();
    if (!std::isfinite(v)) fail("Number must be finite");
    return v;
}
void finite(Vec3 p) {
    if (!std::isfinite(p.x)||!std::isfinite(p.y)||!std::isfinite(p.z))
        fail("Deformed coordinate overflow");
}
Vec3 point(const Json& j) {
    array(j,3,3,"position");
    return {number(j[0]),number(j[1]),number(j[2])};
}

// Invert the affine linear part using row-scaled partial pivoting.
// World rest transforms may contain shear from nonuniform parent scale.
Mat4 inverseAffine(const Mat4& m) {
    double a[3][6]{};
    double scales[3]{};
    for (int r=0;r<3;++r) {
        for (int c=0;c<3;++c) {
            a[r][c]=m.value[4*c+r];
            scales[r]=std::max(scales[r],std::abs(a[r][c]));
        }
        if (!(scales[r]>0)) fail("Singular bind basis");
        a[r][r+3]=1;
    }
    for (int c=0;c<3;++c) {
        int pivot=c;
        for (int r=c+1;r<3;++r)
            if (std::abs(a[r][c])/scales[r]>std::abs(a[pivot][c])/scales[pivot]) pivot=r;
        if (std::abs(a[pivot][c])/scales[pivot]<1e-12) fail("Singular or ill-conditioned bind basis");
        if (pivot!=c) {
            for (int k=0;k<6;++k) std::swap(a[pivot][k],a[c][k]);
            std::swap(scales[pivot],scales[c]);
        }
        const auto divisor=a[c][c];
        for (double& x:a[c]) x/=divisor;
        for (int r=0;r<3;++r) if (r!=c) {
            const auto factor=a[r][c];
            for (int k=0;k<6;++k) a[r][k]-=factor*a[c][k];
        }
    }
    Mat4 inverse;
    for (int r=0;r<3;++r) {
        for (int c=0;c<3;++c) inverse.value[c*4+r]=a[r][c+3];
        inverse.value[12+r]=-(a[r][3]*m.value[12]+a[r][4]*m.value[13]+a[r][5]*m.value[14]);
    }
    for (const auto x:inverse.value) if (!std::isfinite(x)) fail("Inverse bind matrix overflow");
    return inverse;
}
}

Skin Skin::parse(const Json& j) {
    fields(j,{"version","clip","vertices","triangles"},"skin");
    const auto& version=j.at("version");
    if (!version.is_number_integer()||version!=1) fail("Expected skin format version 1");
    Skin result(pose3d::parse(j.at("clip")));
    const auto& joints=result.clip_.joints();
    std::map<std::string,std::size_t,std::less<>> ids;
    for (std::size_t i=0;i<joints.size();++i) ids.emplace(joints[i].id,i);
    const auto rest=Clip(result.clip_.duration(),false,joints,{}).sample(0);
    result.inverseBind_.resize(joints.size());

    const auto& vertices=j.at("vertices");
    array(vertices,3,maxVertices,"vertices");
    result.vertices_.reserve(vertices.size());
    for (const auto& v:vertices) {
        fields(v,{"position","weights"},"vertex");
        Vertex dst;
        dst.position=point(v.at("position"));
        const auto& weights=v.at("weights");
        array(weights,1,4,"weights");
        double sum=0;
        for (const auto& w:weights) {
            array(w,2,2,"influence");
            if (!w[0].is_string()) fail("Influence joint must be a joint ID");
            const auto id=ids.find(w[0].get_ref<const std::string&>());
            if (id==ids.end()) fail("Influence references unknown joint");
            const auto weight=number(w[1]);
            if (!(weight>0&&weight<=1)) fail("Influence weight must be in (0, 1]");
            for (std::size_t i=0;i<dst.count;++i)
                if (dst.influences[i].joint==id->second) fail("Duplicate joint in vertex influences");
            dst.influences[dst.count++]={id->second,weight};
            sum+=weight;
            auto& inverse=result.inverseBind_[id->second];
            if (!inverse) inverse=inverseAffine(rest.world[id->second]);
        }
        for (std::size_t i=0;i<dst.count;++i) dst.influences[i].weight/=sum;
        result.vertices_.push_back(dst);
    }

    const auto& triangles=j.at("triangles");
    array(triangles,1,maxTriangles,"triangles");
    result.triangles_.reserve(triangles.size());
    for (const auto& t:triangles) {
        array(t,3,3,"triangle");
        std::array<std::size_t,3> dst{};
        for (std::size_t i=0;i<3;++i) {
            if (!t[i].is_number_integer()||t[i]<0||t[i]>=vertices.size()) fail("Triangle index out of range");
            dst[i]=t[i].get<std::size_t>();
        }
        if (dst[0]==dst[1]||dst[1]==dst[2]||dst[0]==dst[2]) fail("Triangle repeats a vertex");
        result.triangles_.push_back(dst);
    }
    return result;
}

std::vector<Vec3> Skin::deform(double seconds) const {
    const auto pose=clip_.sample(seconds);
    std::vector<Mat4> skinning(pose.world.size());
    for (std::size_t i=0;i<skinning.size();++i)
        if (inverseBind_[i]) skinning[i]=compose(pose.world[i],*inverseBind_[i]);
    std::vector<Vec3> out;
    out.reserve(vertices_.size());
    for (const auto& v:vertices_) {
        Vec3 p{};
        for (std::size_t i=0;i<v.count;++i) {
            const auto& w=v.influences[i];
            const auto transformed=transformPoint(skinning[w.joint],v.position);
            p.x+=transformed.x*w.weight;
            p.y+=transformed.y*w.weight;
            p.z+=transformed.z*w.weight;
        }
        finite(p);
        out.push_back(p);
    }
    return out;
}

Json Skin::sampleDocument(const std::vector<double>& seconds) const {
    if (seconds.empty()||seconds.size()>maxSamples||seconds.size()>maxOutputVertices/vertices_.size())
        fail("Skin sample batch exceeds output budget");
    Json samples=Json::array();
    for (double t:seconds) {
        Json vertices=Json::array();
        for (const auto v:deform(t)) vertices.push_back({v.x,v.y,v.z});
        samples.push_back({{"requested_time",t},{"vertices",std::move(vertices)}});
    }
    return {{"version",1},{"method","linear-blend-cpu"},{"triangles",triangles_},{"samples",std::move(samples)}};
}
}

#include "author/rig.hpp"

#include <algorithm>
#include <cmath>
#include <limits>
#include <numbers>
#include <set>
#include <string_view>

namespace pixel::author {
namespace {
constexpr double Rad=std::numbers::pi/180.;
constexpr double PositionLimit=10'000'000.;
constexpr double PoseEpsilon=1e-6;
constexpr std::size_t MaxSamples=32;
struct Local {
    Vec root;
    std::vector<double> angles;
    std::vector<RigPart> parts; // canonical rig part order (not sorted for drawing yet)
};
void requireBlend(bool ok, std::string_view message){
    if(!ok) throw Error(std::string(message),"/blend");
}
Vec rot(Vec v,double deg){
    const auto x=std::cos(deg*Rad),y=std::sin(deg*Rad);
    return {x*v.x-y*v.y,y*v.x+x*v.y};
}
Vec plus(Vec a,Vec b){return {a.x+b.x,a.y+b.y};}
bool same(Vec a,Vec b){return a.x==b.x && a.y==b.y;}
bool location(Vec point){
    return std::isfinite(point.x) && std::isfinite(point.y) &&
           std::abs(point.x)<=PositionLimit && std::abs(point.y)<=PositionLimit;
}
double delta(double a,double b){return std::remainder(b-a,360.);}
bool sameMesh(const std::optional<MeshAttachment>& a,const std::optional<MeshAttachment>& b){
    if(a.has_value()!=b.has_value()) return false;
    if(!a) return true;
    if(a->frame!=b->frame || a->corrective!=b->corrective || a->triangles!=b->triangles ||
       a->vertices.size()!=b->vertices.size()) return false;
    for(std::size_t i=0;i<a->vertices.size();++i){
        if(!same(a->vertices[i].uv,b->vertices[i].uv) || a->vertices[i].weights!=b->vertices[i].weights) return false;
    }
    return true;
}
Local decodePose(const RigPose& pose,const std::vector<Bone>& bones,
                 const std::vector<RigPart>& parts,const std::map<std::string,std::vector<std::string>>& frames){
    requireBlend(!bones.empty() && pose.joints.size()==bones.size() && pose.parts.size()==parts.size() &&
                 pose.contacts.is_array() && pose.contacts.size()<=8 && pose.cursor>=0 && pose.cursor<3600,
                 "Pose does not match the rig dimensions.");
    Local local{pose.joints.front().position,{},{}};
    local.angles.reserve(bones.size());
    for(std::size_t i=0;i<bones.size();++i){
        const auto& t=pose.joints[i];
        const auto& b=bones[i];
        requireBlend(location(t.position) && std::isfinite(t.angle) && std::abs(t.angle)<=360.*bones.size(),
                     "Pose transform is invalid or exceeds blend bounds.");
        double angle=t.angle;
        if(b.parent>=0){
            const auto& parent=pose.joints[b.parent];
            const auto expected=plus(parent.position,rot(b.offset,parent.angle));
            const auto error=std::hypot(expected.x-t.position.x,expected.y-t.position.y);
            requireBlend(error<=PoseEpsilon,"Pose joints do not preserve the rig's fixed offsets.");
            angle-=parent.angle;
        }
        requireBlend(angle>=b.minimum-PoseEpsilon && angle<=b.maximum+PoseEpsilon,
                     "Pose angle does not fit the rig's local limits.");
        local.angles.push_back(std::clamp(angle,b.minimum,b.maximum));
    }
    std::map<std::string_view,const RigPart*,std::less<>> samples;
    for(const auto& p:pose.parts)
        requireBlend(samples.emplace(p.id,&p).second,"Pose has a repeated part.");
    for(const auto& ref:parts){
        const auto it=samples.find(ref.id);
        requireBlend(it!=samples.end(),"Pose has an unknown or absent part.");
        const auto& p=*it->second;
        const auto& choices=frames.at(ref.asset);
        requireBlend(p.asset==ref.asset && p.joint==ref.joint && same(p.offset,ref.offset) &&
                     p.order>=-100 && p.order<=100 && p.squash>=-4 && p.squash<=4 &&
                     (!ref.mesh || p.squash==0) && sameMesh(p.mesh,ref.mesh) &&
                     std::ranges::find(choices,p.frame)!=choices.end(),
                     "Pose part does not match the rig artwork or deformation.");
        auto canonical=ref;
        canonical.frame=p.frame;
        canonical.order=p.order;
        canonical.squash=p.squash;
        local.parts.push_back(std::move(canonical));
    }
    return local;
}

double boundedAngle(double angle,const Bone& bone){
    // Try equivalent rotations first, then choose the nearest circular limit.
    if(angle>=bone.minimum && angle<=bone.maximum) return angle;
    const double normalized=std::remainder(angle,360.);
    double best=std::clamp(angle,bone.minimum,bone.maximum);
    double error=std::numeric_limits<double>::infinity();
    for(const double candidate:{normalized-360.,normalized,normalized+360.}){
        if(candidate>=bone.minimum && candidate<=bone.maximum && std::abs(candidate-angle)<error){
            error=std::abs(candidate-angle);
            best=candidate;
        }
    }
    if(std::isfinite(error)) return best;
    const auto a=std::abs(delta(angle,bone.minimum)), b=std::abs(delta(angle,bone.maximum));
    if(a<b) return bone.minimum;
    if(b<a) return bone.maximum;
    return best;
}
void sortParts(std::vector<RigPart>& parts){std::ranges::stable_sort(parts,{},&RigPart::order);}
RigPose unchanged(const RigPose& pose,std::vector<RigPart> parts){
    sortParts(parts);
    return {pose.joints,std::move(parts),pose.contacts,pose.cursor};
}
RigPose forward(Local local,const std::vector<Bone>& bones,int cursor){
    RigPose pose{std::vector<Transform>(bones.size()),std::move(local.parts),Json::array(),cursor};
    for(std::size_t i=0;i<bones.size();++i){
        const auto& bone=bones[i];
        const auto angle=local.angles[i];
        if(bone.parent<0) pose.joints[i]={local.root,angle};
        else{
            const auto& parent=pose.joints[bone.parent];
            pose.joints[i]={plus(parent.position,rot(bone.offset,parent.angle)),parent.angle+angle};
        }
        requireBlend(location(pose.joints[i].position),"Blended pose joint exceeds coordinate bounds.");
    }
    // Source IK contact evidence belongs only to an unchanged source pose.
    // A derived pose uses freshly rebuilt joint and skin geometry.
    sortParts(pose.parts);
    return pose;
}
bool weightOkay(double weight){return std::isfinite(weight) && weight>=0. && weight<=1.;}
}

RigPose Rig::blend(const std::vector<std::pair<RigPose,double>>& poses) const{
    requireBlend(!poses.empty() && poses.size()<=MaxSamples,"Expected 1–32 weighted rig poses.");
    std::vector<Local> locals;
    locals.reserve(poses.size());
    std::size_t dominant=0, count=0;
    double sum=0.;
    for(std::size_t i=0;i<poses.size();++i){
        const auto& [pose,weight]=poses[i];
        requireBlend(weightOkay(weight),"Each rig blend weight must be within [0,1].");
        if(weight>poses[dominant].second) dominant=i;
        if(weight>0.) ++count;
        sum+=weight;
        locals.push_back(decodePose(pose,bones,parts,poseNames));
    }
    requireBlend(sum>0.,"Rig blend requires positive total weight.");
    auto& strongest=locals[dominant];
    const auto& source=poses[dominant].first;
    if(count==1) return unchanged(source,std::move(strongest.parts));
    Local assembled{{},std::vector<double>(bones.size()),{}};
    for(std::size_t i=0;i<locals.size();++i){
        const auto weight=poses[i].second/sum;
        assembled.root.x+=locals[i].root.x*weight;
        assembled.root.y+=locals[i].root.y*weight;
        for(std::size_t j=0;j<bones.size();++j)
            assembled.angles[j]+=delta(strongest.angles[j],locals[i].angles[j])*weight;
    }
    for(std::size_t j=0;j<bones.size();++j)
        assembled.angles[j]=boundedAngle(strongest.angles[j]+assembled.angles[j],bones[j]);
    assembled.parts=std::move(strongest.parts);
    return forward(std::move(assembled),bones,source.cursor);
}

RigPose Rig::layer(const RigPose& base,const RigPose& over,double weight,
                   const std::vector<std::string>& mask,bool additive) const{
    requireBlend(weightOkay(weight),"Rig layer weight must be within [0,1].");
    requireBlend(mask.size()<=bones.size(),"Rig layer mask exceeds the bone count.");
    std::vector<bool> selected(bones.size(),mask.empty());
    for(const auto& id:mask){
        const auto index=joint(id);
        requireBlend(!selected[index],"Rig layer mask contains a duplicate bone.");
        selected[index]=true;
    }
    auto from=decodePose(base,bones,parts,poseNames);
    auto to=decodePose(over,bones,parts,poseNames);
    if(weight==0.) return unchanged(base,std::move(from.parts));
    if(!additive && weight==1. && std::ranges::all_of(selected,[](bool v){return v;}))
        return unchanged(over,std::move(to.parts));
    if(selected.front()){
        if(additive){
            from.root.x+=(to.root.x-bind.front().x)*weight;
            from.root.y+=(to.root.y-bind.front().y)*weight;
        }else{
            from.root.x=std::lerp(from.root.x,to.root.x,weight);
            from.root.y=std::lerp(from.root.y,to.root.y,weight);
        }
    }
    for(std::size_t i=0;i<bones.size();++i){
        if(!selected[i]) continue;
        const auto& bone=bones[i];
        const auto neutral=std::clamp(0.,bone.minimum,bone.maximum);
        from.angles[i]=boundedAngle(from.angles[i]+delta(additive?neutral:from.angles[i],to.angles[i])*weight,bone);
    }
    if(weight>0.5){
        for(std::size_t i=0;i<from.parts.size();++i)
            if(selected[from.parts[i].joint]) from.parts[i]=std::move(to.parts[i]);
    }
    return forward(std::move(from),bones,weight>0.5?over.cursor:base.cursor);
}
}

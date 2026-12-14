#include "author/rig.hpp"

#include <cmath>
#include <iostream>
#include <limits>
#include <stdexcept>

using namespace pixel::author;

static void expect(bool ok,const char* message){if(!ok) throw std::runtime_error(message);}
static bool near(double a,double b){return std::abs(a-b)<=1e-8;}
static const RigPart& part(const RigPose& pose,std::string_view name){
    for(const auto& p:pose.parts) if(p.id==name) return p;
    throw std::runtime_error("missing rig part");
}
static double distance(const Transform& a,const Transform& b){
    return std::hypot(a.position.x-b.position.x,a.position.y-b.position.y);
}
int main(){
    Rig one("fixtures/workshop/lino.rig.json");
    auto a=one.pose("receive",0,{10,20}), b=one.pose("receive",1,{14,24});
    a.joints[0].angle=170; b.joints[0].angle=-170;
    a.parts[0].squash=-2; b.parts[0].squash=2;
    auto equal=one.blend({{a,.5},{b,.5}});
    expect(near(equal.joints[0].position.x,12) && near(equal.joints[0].position.y,22),
           "root translation not weighted");
    expect(near(std::abs(equal.joints[0].angle),180),"blend used the long angular path");
    expect(equal.parts[0].squash==-2 && equal.cursor==a.cursor,"first dominant tie was not stable");
    auto dominant=one.blend({{a,.2},{b,.6}});
    expect(near(dominant.joints[0].position.x,13) && near(dominant.joints[0].angle,-175) &&
           dominant.parts[0].squash==2,"weights not normalized or dominant pose not used");
    auto additive=one.layer(a,b,.5,{},true);
    expect(near(additive.joints[0].angle,85) && near(additive.joints[0].position.x,17),
           "additive values were not relative to the bind pose");
    expect(one.layer(a,b,1.,{},false).parts[0].squash==2,"full override is not source-identical");

    Rig rig("fixtures/workshop/lino-walk.rig.json");
    auto nearStep=rig.pose("walk",0,{160,117}), farStep=rig.pose("walk",12,{170,117});
    expect(!nearStep.contacts.empty() && !farStep.contacts.empty(),"real IK samples were not observed");
    auto mixed=rig.blend({{nearStep,.3},{farStep,.7}});
    auto masked=rig.layer(nearStep,farStep,.8,{"near-knee","near-toe"},false);
    for(const auto* result:{&mixed,&masked}){
        expect(near(distance(result->joints[0],result->joints[1]),2) &&
               near(distance(result->joints[1],result->joints[2]),5) &&
               near(distance(result->joints[2],result->joints[3]),5),"fixed FK lengths changed");
        expect(result->contacts.empty(),"derived pose asserted stale IK contact observations");
        expect(rig.report(*result)["bones"].size()==7,"derived pose not usable by native rig reporting");
    }
    expect(near(masked.joints[0].position.x,nearStep.joints[0].position.x),"mask moved root outside selected bones");
    expect(near(masked.joints[4].angle,nearStep.joints[4].angle),"unmasked sibling angle changed");
    expect(part(masked,"near-toe").order==part(farStep,"near-toe").order &&
           part(masked,"far-toe").order==part(nearStep,"far-toe").order,"parts ignored bone mask");
    expect(rig.layer(nearStep,farStep,0.,{"near-knee"}).contacts==nearStep.contacts,
           "identity layer lost valid original contact observations");

    auto wrong=nearStep;
    wrong.joints[1].position.x+=1;
    int rejected=0;
    try {rig.blend({{wrong,.5},{nearStep,.5}});} catch(const Error&){++rejected;}
    try {one.blend({{a,0.},{b,0.}});} catch(const Error&){++rejected;}
    try {one.blend({{a,std::numeric_limits<double>::quiet_NaN()}});} catch(const Error&){++rejected;}
    try {rig.layer(nearStep,farStep,.5,{"near-knee","near-knee"});} catch(const Error&){++rejected;}
    try {rig.layer(nearStep,farStep,.5,{"unknown"});} catch(const Error&){++rejected;}
    expect(rejected==5,"invalid weights, mask or topology accepted");
    std::cout<<"Animation blend: shortest angular path, weighted root, native IK samples, FK lengths, masked parts, additive bind and strict inputs.\n";
}

#include "physics/rigid_shape2d_extended.hpp"

#include <algorithm>
#include <cmath>
#include <iostream>
#include <numbers>
#include <stdexcept>

namespace shape = pixel::rigid_shape2d;
using pixel::Vec;

static void expect(bool ok,const char* message){if(!ok)throw std::runtime_error(message);}
static bool near(double a,double b){return std::abs(a-b)<1e-8;}
static shape::Body body(shape::Id id,shape::Shape spec,Vec center={},double angle=0){
    shape::Body ret;ret.id=id;ret.shape=std::move(spec);ret.center=center;ret.angle=angle;return ret;
}
static shape::Shape polygon(std::vector<Vec> vertices){
    shape::Shape out;out.kind=shape::Kind::polygon;out.vertices=std::move(vertices);return out;
}
static shape::Shape circle(double radius){
    shape::Shape out;out.kind=shape::Kind::circle;out.radius=radius;return out;
}
static shape::Shape box(Vec half){
    shape::Shape out;out.kind=shape::Kind::box;out.half=half;return out;
}

int main(){
    auto sq=polygon({{-2,-2},{2,-2},{2,2},{-2,2}});
    shape::validateExtended(sq);
    const auto block=body(1,sq);
    auto sphere=body(2,circle(1),{2.6,0});
    auto contact=shape::extendedCollision(block,sphere);
    expect(contact&&near(contact->normal.x,1)&&near(contact->normal.y,0)&&near(contact->depth,.4)&&
           near(contact->point.x,1.8)&&near(contact->point.y,0),"polygon-circle support contact is wrong");
    const auto reversed=shape::extendedCollision(sphere,block);
    expect(reversed&&near(reversed->normal.x,-1)&&near(reversed->point.x,contact->point.x),
           "ordered normals/contact are not symmetric");
    sphere.center={2.8,2.8};
    expect(!shape::extendedCollision(block,sphere),"circle corner separation ignored the vertex axis");
    sphere.center={2.6,2.6};
    contact=shape::extendedCollision(block,sphere);
    expect(contact&&near(contact->depth,1-std::hypot(.6,.6))&&near(contact->normal.x,std::sqrt(.5)),
           "circle corner penetration is wrong");
    sphere=body(2,circle(.5),{.8,0});
    contact=shape::extendedCollision(block,sphere);
    expect(contact&&near(contact->depth,1.7)&&near(contact->normal.x,1),"contained shape overlap is wrong");
    auto rotated=body(2,box({1,2}),{2.5,0},std::numbers::pi/2);
    contact=shape::extendedCollision(block,rotated);
    expect(contact&&near(contact->depth,1.5)&&near(contact->normal.x,1),
           "rotated box/polygon SAT overlap is wrong");
    std::reverse(sq.vertices.begin(),sq.vertices.end());
    shape::validateExtended(sq);
    const auto clock=shape::extendedCollision(body(1,sq),rotated);
    expect(clock&&near(clock->depth,contact->depth)&&near(clock->point.x,contact->point.x),
           "clockwise and counterclockwise shapes disagree");

    shape::Shape compound;
    compound.kind=shape::Kind::compound;
    shape::ShapePart left,right;
    left.kind=right.kind=shape::Kind::circle;
    left.offset={-.75,0};right.offset={.75,0};
    compound.parts={left,right};
    shape::validateExtended(compound);
    const auto deep=shape::extendedCollision(body(1,compound),body(2,circle(.9),{.5,0}));
    expect(deep&&near(deep->depth,1.65)&&near(deep->normal.x,-1)&&near(deep->point.x,.575),
           "deepest compound piece was not deterministically used");
    const auto turn=shape::extendedCollision(body(1,compound,{},std::numbers::pi/2),
                                             body(2,circle(.9),{0,.5}));
    expect(turn&&near(turn->depth,1.65)&&near(turn->normal.y,-1),"body rotation did not rotate compound offsets");
    expect(near(shape::extendedRadius(compound),1.75),"compound circle outer radius is wrong");
    expect(near(shape::extendedInertia(compound,4),4*(.5+.75*.75)),
           "compound inertia does not share mass by area / translate about origin");

    const auto triangle=polygon({{0,0},{4,0},{0,2}});
    shape::validateExtended(triangle);
    expect(near(shape::extendedRadius(triangle),4)&&near(shape::extendedInertia(triangle,3),10),
           "polygon inertia or radius is wrong");
    shape::ShapePart corner;
    corner.kind=shape::Kind::box;corner.half={1,2};corner.offset={3,0};corner.angle=std::numbers::pi/2;
    compound.parts={corner};
    expect(near(shape::extendedRadius(compound),std::sqrt(26.)), "rotated piece radius is not exact");

    int invalid=0;
    for(const auto& malformed:{
        polygon({{0,0},{2,2},{0,2},{2,0}}),
        polygon({{0,0},{3,0},{1,1},{3,3},{0,3}}),
        polygon({{0,0},{1,0},{2,0},{2,2},{0,2}})
    }){
        try{shape::validateExtended(malformed);}catch(const std::invalid_argument&){++invalid;}
    }
    compound.parts[0].kind=shape::Kind::compound;
    try{shape::validateExtended(compound);}catch(const std::invalid_argument&){++invalid;}
    expect(invalid==4,"malformed convex shape or nested compound accepted");
    std::cout<<"Extended SAT: real support points, corner/containment, true compound rotations, deterministic deepest contact and inertia.\n";
}

#pragma once
#include "core/types.hpp"
#include "parsers/data.hpp"
#include <cstdint>
#include <optional>
#include <string>
#include <vector>

namespace pixel::scene_graph {

// Column-vector convention: x'=a*x+c*y+tx, y'=b*x+d*y+ty.
struct Affine { double a=1,b=0,c=0,d=1,tx=0,ty=0; };
struct Local { Vec position{}; double rotation_degrees{}; Vec scale{1,1}; };
struct Collider2D { Box box; std::uint32_t layer=1,mask=0xffffffffu; };
struct Node { std::string id; std::optional<std::string> parent; Local local; std::optional<Collider2D> collider{}; };

[[nodiscard]] Vec transformPoint(const Affine&, Vec);
[[nodiscard]] Affine fromLocal(const Local&);
[[nodiscard]] Affine compose(const Affine& parent, const Affine& local);
[[nodiscard]] std::vector<Node> parse(const Json&);
// Output order exactly follows input order, even when children precede parents.
[[nodiscard]] std::vector<Affine> resolve(const std::vector<Node>&);
[[nodiscard]] Json resolveDocument(const Json&);
int main(int argc,char** argv);

}

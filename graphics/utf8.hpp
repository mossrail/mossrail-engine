#pragma once
#include <string_view>
#include <string>
#include <vector>

namespace pixel {
std::vector<char32_t> utf8(std::string_view text);
std::string normalizePortuguese(std::string_view text);
std::string_view graphemePrefix(std::string_view text,int count);
int graphemeCount(std::string_view text);
int characterCount(std::string_view text);
std::string_view characterPrefix(std::string_view text,int count);
}

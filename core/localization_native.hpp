#pragma once
#include "parsers/data.hpp"
#include <map>
#include <optional>
#include <string>
#include <string_view>
#include <variant>
#include <vector>

namespace pixel::localization {
using Arguments = std::map<std::string,std::variant<std::string,double>,std::less<>>;
struct Message {
    std::string text;
    std::optional<std::string> locale;
    std::vector<std::string> missingArguments;
};
struct Audit {
    std::string locale;
    std::vector<std::string> missing,extra,placeholderMismatch;
};
class Catalog {
public:
    [[nodiscard]] static Catalog load(const std::filesystem::path&);
    [[nodiscard]] static Catalog parse(const Json&);
    [[nodiscard]] std::string select(std::string_view locale) const;
    [[nodiscard]] Message resolve(std::string_view locale,std::string_view id,const Arguments& vars={}) const;
    [[nodiscard]] std::optional<std::string> asset(std::string_view locale,std::string_view id) const;
    [[nodiscard]] bool rightToLeft(std::string_view locale) const;
    [[nodiscard]] Audit audit(std::string_view locale) const;
    [[nodiscard]] Json document() const;
private:
    Catalog()=default;
    std::string fallback_;
    Json locales_,assets_;
    [[nodiscard]] std::vector<std::string> chain(std::string_view locale) const;
};
}

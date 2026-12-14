#include "audio/audio.hpp"
#include <algorithm>
#include <charconv>
#include <cmath>
#include <sstream>
#include <stdexcept>

namespace pixel {
namespace {
int pitch(char note) {
    constexpr std::string_view letters = "C D EF G A B";
    auto pos = letters.find(note);
    return pos == std::string_view::npos || note == ' ' ? -1 : static_cast<int>(pos);
}
struct Key { int root{}; std::string_view intervals; };
Key key(std::string_view scale) {
    if (scale == "chromatic") return {0, "111111111111"};
    auto space = scale.find(' ');
    if (space < 1 || space > 2) throw std::runtime_error("scale must be chromatic, C major, A minor, etc.");
    int root = pitch(scale.front());
    if (root < 0) throw std::runtime_error("invalid scale tonic");
    if (space == 2) {
        if (scale[1] != '#' && scale[1] != 'b') throw std::runtime_error("invalid scale accidental");
        root += scale[1] == '#' ? 1 : -1;
    }
    auto mode = scale.substr(space + 1);
    if (mode == "major") return {(root + 12) % 12, "101011010101"};
    if (mode == "minor") return {(root + 12) % 12, "101101011010"};
    throw std::runtime_error("scale mode must be major or minor");
}
int number(std::string_view value, int min, int max) {
    int result{};
    auto [pos, err] = std::from_chars(value.data(), value.data() + value.size(), result);
    if (err != std::errc{} || pos != value.data() + value.size() || result < min || result > max)
        throw std::runtime_error("expected integer " + std::to_string(min) + ".." + std::to_string(max));
    return result;
}
int denominator(std::string_view value) {
    int result = number(value, 1, 64);
    if (result & (result - 1)) throw std::runtime_error("duration must be a power of two");
    return result;
}
}

std::vector<Note> parseMml(std::string_view score, std::string_view scale, int channel) {
    Key signature = key(scale);
    std::istringstream file{std::string(score)};
    int tempo = 120, octave = 4, length = 4, volume = 80, lineNumber = 0;
    double sample = 0;
    std::vector<Note> result;
    std::string line;
    while (std::getline(file, line)) {
        ++lineNumber;
        line = line.substr(0, line.find(';'));
        std::istringstream words(line);
        std::string token;
        while (words >> token) {
            try {
                const char command = token.front();
                std::string_view tail(token.data() + 1, token.size() - 1);
                if (command == 't') { tempo = number(tail, 30, 360); continue; }
                if (command == 'o') { octave = number(tail, 0, 8); continue; }
                if (command == 'l') { length = denominator(tail); continue; }
                if (command == 'v') { volume = number(tail, 0, 100); continue; }
                if (token == "<" || token == ">") {
                    octave += token == ">" ? 1 : -1;
                    if (octave < 0 || octave > 8) throw std::runtime_error("octave outside 0..8");
                    continue;
                }
                if (token.find_first_of("[]{}*:") != std::string::npos)
                    throw std::runtime_error("loops and jumps are forbidden in a score");
                bool rest = command == 'r' || command == 'R';
                bool absolute = command >= 'A' && command <= 'G';
                int semitone = pitch(absolute || rest ? command : char(command - 'a' + 'A'));
                if (!rest && semitone < 0) throw std::runtime_error("unknown MML token");
                if (!rest && !tail.empty() && (tail.front() == '#' || tail.front() == '+' || tail.front() == 'b' || tail.front() == '-')) {
                    semitone += (tail.front() == '#' || tail.front() == '+') ? 1 : -1;
                    tail.remove_prefix(1);
                }
                bool dotted = !tail.empty() && tail.back() == '.';
                if (dotted) tail.remove_suffix(1);
                int noteOctave = octave, noteLength = length;
                if (absolute) {
                    auto split = tail.find('/');
                    noteOctave = number(tail.substr(0, split), 0, 8);
                    if (split != std::string_view::npos) noteLength = denominator(tail.substr(split + 1));
                } else if (!tail.empty()) noteLength = denominator(tail);
                int midi = (noteOctave + 1) * 12 + semitone;
                if (!rest && (midi < 12 || midi > 119)) throw std::runtime_error("note outside C0..B8");
                if (!rest && channel != 3 && signature.intervals[(midi - signature.root + 12) % 12] != '1')
                    throw std::runtime_error("note outside scale " + std::string(scale));
                int start = std::lround(sample);
                sample += sampleRate * (240. / tempo) * (dotted ? 1.5 : 1) / noteLength;
                if (sample > 600. * sampleRate) throw std::runtime_error("channel exceeds 600 seconds");
                result.push_back({start, static_cast<int>(std::lround(sample)) - start, rest ? -1 : midi, volume});
            } catch (const std::exception& e) {
                throw std::runtime_error("MML channel " + std::to_string(channel + 1) + " line " +
                    std::to_string(lineNumber) + " token '" + token + "': " + e.what());
            }
        }
    }
    return result;
}
}

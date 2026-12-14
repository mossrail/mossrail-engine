#include "audio/audio.hpp"
#include <algorithm>
#include <cmath>
#if !defined(__wasi__)
#include <fstream>
#endif
#include <stdexcept>

namespace pixel {
#if !defined(__wasi__)
Wave wave(std::string_view name) {
    if (name == "square") return Wave::square;
    if (name == "triangle") return Wave::triangle;
    if (name == "saw") return Wave::saw;
    if (name == "white") return Wave::white;
    if (name == "pink") return Wave::pink;
    throw std::runtime_error("unknown waveform: " + std::string(name));
}

#endif

Voice::Voice(Sfx params, uint32_t seed) : sound(params), rng(seed) {
    duration = std::lround((sound.attack + sound.decay + sound.hold + sound.release) * sampleRate);
}

double Voice::next() {
    double t = double(age) / sampleRate;
    double envelope = sound.sustain;
    if (t < sound.attack) envelope = t / sound.attack;
    else if ((t -= sound.attack) < sound.decay) envelope = std::lerp(1., sound.sustain, t / sound.decay);
    else if ((t -= sound.decay) >= sound.hold && sound.release > 0)
        envelope *= std::max(0., 1 - (t - sound.hold) / sound.release);
    double signal = 0;
    switch (sound.shape) {
    case Wave::square: signal = phase < sound.duty ? 1 : -1; break;
    case Wave::triangle: signal = 1 - 4 * std::abs(phase - .5); break;
    case Wave::saw: signal = 2 * phase - 1; break;
    case Wave::white: signal = (rng.next() >> 8) / 8388607.5 - 1; break;
    case Wave::pink: {
        // Paul Kellet's three-pole approximation to a 1/f power spectrum.
        // Use phase-free filter state in three independent bands.
        double white = (rng.next() >> 8) / 8388607.5 - 1;
        pinkState = .99765 * pinkState + .0990460 * white;
        pinkMid = .96300 * pinkMid + .2965164 * white;
        pinkHigh = .57000 * pinkHigh + 1.0526913 * white;
        signal = (pinkState + pinkMid + pinkHigh + .1848 * white) * .28;
        break;
    }
    }
    phase += std::lerp(sound.from, sound.to, double(age) / std::max(1, duration - 1)) / sampleRate;
    phase -= std::floor(phase);
    ++age;
    return signal * envelope * sound.gain;
}

Mixer::Mixer(const Song& notes, uint32_t seed, bool repeat) : song(notes), rng(seed), loop(repeat) {
    for (const auto& channel : song)
        if (!channel.empty()) length = std::max(length, channel.back().sample + channel.back().length);
    effects.reserve(32);
}
void Mixer::trigger(const Sfx& sound) {
    if (effects.size() == 32) effects.erase(effects.begin());
    effects.emplace_back(sound, rng.next());
}
double Mixer::sample() {
    if (loop && length > 0 && cursor == length) {
        cursor = 0;
        nextNote.fill(0);
        channels = {};
    }
    double mix = 0;
    for (size_t c = 0; c < song.size(); ++c) {
        const auto& notes = song[c];
        if (nextNote[c] < notes.size() && notes[nextNote[c]].sample == cursor) {
            const auto& note = notes[nextNote[c]++];
            channels[c].reset();
            if (note.midi >= 0 && note.volume != 0) {
                constexpr std::array shapes{Wave::square, Wave::square, Wave::triangle, Wave::white};
                Sfx tone;
                tone.shape = shapes[c];
                tone.from = tone.to = 440 * std::exp2((note.midi - 69) / 12.);
                tone.duty = c == 0 ? .25 : .5;
                tone.gain = .18 * note.volume / 100.;
                double time = double(note.length) / sampleRate;
                tone.attack = .003;
                tone.decay = std::min(.08, time * .3);
                tone.release = std::min(.04, time * .25);
                tone.sustain = .65;
                if (c == 3) {
                    int octave = note.midi / 12 - 1;
                    tone.shape = octave <= 2 ? Wave::triangle : octave == 3 ? Wave::pink : Wave::white;
                    tone.from = 145;
                    tone.to = 45;
                    tone.decay = std::min(time * .5, octave <= 2 ? .11 : octave == 3 ? .07 : .035);
                    tone.sustain = .025;
                }
                tone.hold = std::max(0., time - tone.attack - tone.decay - tone.release);
                channels[c].emplace(tone, rng.next());
            }
        }
        auto& voice = channels[c];
        if (voice && voice->age < voice->duration) mix += voice->next();
    }
    for (auto& voice : effects) if (voice.age < voice.duration) mix += voice.next();
    ++cursor;
    return mix;
}
void Mixer::finishFrame() {
    std::erase_if(effects, [](const Voice& voice) { return voice.age >= voice.duration; });
}
void Mixer::frame(std::vector<int16_t>& out) {
    for (int i = 0; i < frameSamples; ++i)
        out.push_back(static_cast<int16_t>(std::lround(std::clamp(sample(), -1., 1.) * 32767)));
    finishFrame();
}
void Mixer::rawFrame(std::span<double,frameSamples> out) {
    for (auto& value : out) value = sample();
    finishFrame();
}

#if !defined(__wasi__)
void writeWav(const std::filesystem::path& path, const std::vector<int16_t>& data) {
    std::ofstream file(path, std::ios::binary);
    if (!file) throw std::runtime_error("cannot open " + path.string());
    auto number = [&](uint32_t value, int n) {
        for (int i = 0; i < n; ++i) file.put(static_cast<char>((value >> (8*i)) & 255));
    };
    uint32_t size = data.size() * 2;
    file.write("RIFF", 4); number(36 + size, 4); file.write("WAVEfmt ", 8);
    number(16, 4); number(1, 2); number(1, 2); number(sampleRate, 4);
    number(sampleRate * 2, 4); number(2, 2); number(16, 2);
    file.write("data", 4); number(size, 4);
    for (int16_t sample : data) number(static_cast<uint16_t>(sample), 2);
    file.close();
    if (!file) throw std::runtime_error("cannot write " + path.string());
}
#endif
}

// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
// The launcher and the window renderer must distinguish an absent setting
// from an explicit "off". Keep the same parser and paths for both readers.
#include <map>
#include <stdio.h>
#include <string.h>
#include <string>
#include <vector>

namespace app {
std::string settings_path();
std::string trim(std::string const &text);
void make_dirs(std::string const &path);

struct Settings {
    std::map<std::string, std::string> values;
    std::string get(const char *key) const
    {
        auto i = values.find(key);
        return i == values.end() ? "" : i->second;
    }
    void load()
    {
        FILE *f = fopen(settings_path().c_str(), "r");
        if (!f) return;
        char line[4096];
        while (fgets(line, sizeof line, f)) {
            size_t n = strlen(line);
            while (n && (line[n - 1] == '\n' || line[n - 1] == '\r')) line[--n] = 0;
            if (!*line || *line == '#') continue;
            char *eq = strchr(line, '=');
            if (!eq) continue;
            *eq = 0;
            values[trim(line)] = trim(eq + 1);     // (spaces around a hand-edited '=' allowed)
        }
        fclose(f);
    }
    void save() const
    {
        std::string path = settings_path();
        size_t slash = path.rfind('/');
        if (slash != std::string::npos) make_dirs(path.substr(0, slash));
        // The file is the player's to edit too (lane P106; docs/PLAYING.md "The settings file"): its
        // comments, blank lines and order are kept, each key's line gets the current value, a key
        // no longer set loses its line and new keys follow at the end.
        std::vector<std::string> out;
        std::map<std::string, bool> written;
        if (FILE *old = fopen(path.c_str(), "r")) {
            char line[4096];
            while (fgets(line, sizeof line, old)) {
                std::string l = line;
                while (!l.empty() && (l.back() == '\n' || l.back() == '\r')) l.pop_back();
                size_t eq = l.find('=');
                if (l.empty() || l[0] == '#' || eq == std::string::npos) { out.push_back(l); continue; }
                std::string key = trim(l.substr(0, eq));
                auto it = values.find(key);
                if (it == values.end() || written[key]) continue;
                out.push_back(key + "=" + it->second);
                written[key] = true;
            }
            fclose(old);
        } else {
            out.push_back("# RA2 settings: key=value lines (docs/PLAYING.md, \"The settings file\"). Edit with the app closed.");
        }
        for (auto const &kv : values)
            if (!written[kv.first]) out.push_back(kv.first + "=" + kv.second);
        std::string tmp = path + ".tmp";
        FILE *f = fopen(tmp.c_str(), "w");
        if (!f) return;
        for (std::string const &l : out) fprintf(f, "%s\n", l.c_str());
        fclose(f);
        rename(tmp.c_str(), path.c_str());
    }
};
} // namespace app

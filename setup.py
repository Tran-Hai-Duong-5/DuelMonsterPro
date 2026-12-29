import os

os.makedirs("src", exist_ok=True)

files = {
    "src/ygopro_bridge.h": """#ifndef YGOPRO_BRIDGE_H
#define YGOPRO_BRIDGE_H

#include <godot_cpp/classes/ref_counted.hpp>
#include <godot_cpp/variant/packed_byte_array.hpp>
#include <godot_cpp/variant/packed_int32_array.hpp>
#include <godot_cpp/variant/string.hpp>
#include <godot_cpp/variant/callable.hpp>
#include <cstdint>

namespace godot {

class YGOProBridge : public RefCounted {
    GDCLASS(YGOProBridge, RefCounted)

private:
    intptr_t pduel = 0;
    Callable script_reader_cb;
    Callable card_reader_cb;
    Callable message_handler_cb;

    static YGOProBridge* active_instance;

    static uint8_t* static_script_reader(const char* script_name, int* len);
    static uint32_t static_card_reader(uint32_t code, void* data);
    static uint32_t static_message_handler(intptr_t pduel, uint32_t msg_type);

protected:
    static void _bind_methods();

public:
    YGOProBridge();
    ~YGOProBridge();

    void set_callbacks(const Callable& script_cb, const Callable& card_cb, const Callable& msg_cb);
    bool create_duel(int seed);
    void start_duel(int options);
    void end_duel();
    void set_player_info(int player_id, int lp, int start_count, int draw_count);
    void new_card(int code, int owner, int player_id, int location, int sequence, int position);
    void new_tag_card(int code, int owner, int location);
    int process();
    PackedByteArray get_message();
    PackedByteArray query_card(int player_id, int location, int sequence, int query_flag, bool use_cache);
    int query_field_count(int player_id, int location);
    PackedByteArray query_field_card(int player_id, int location, int query_flag, bool use_cache);
    void set_response_int(int value);
    void set_response_bytes(const PackedByteArray& data);
    int preload_script(const String& script_name);
};

} // namespace godot

#endif // YGOPRO_BRIDGE_H""",

    "src/ygopro_bridge.cpp": """#include "ygopro_bridge.h"
#include <godot_cpp/core/class_db.hpp>
#include <godot_cpp/variant/utility_functions.hpp>
#include <godot_cpp/variant/dictionary.hpp>
#include <cstring>
#include <vector>

#include "ocgapi.h"
#include "card_data.h"

using namespace godot;

YGOProBridge* YGOProBridge::active_instance = nullptr;
static std::vector<uint8_t> script_buffer;

YGOProBridge::YGOProBridge() {
    active_instance = this;
}

YGOProBridge::~YGOProBridge() {
    end_duel();
    if (active_instance == this) {
        active_instance = nullptr;
    }
}

void YGOProBridge::_bind_methods() {
    ClassDB::bind_method(D_METHOD("set_callbacks", "script_cb", "card_cb", "msg_cb"), &YGOProBridge::set_callbacks);
    ClassDB::bind_method(D_METHOD("create_duel", "seed"), &YGOProBridge::create_duel);
    ClassDB::bind_method(D_METHOD("start_duel", "options"), &YGOProBridge::start_duel);
    ClassDB::bind_method(D_METHOD("end_duel"), &YGOProBridge::end_duel);
    ClassDB::bind_method(D_METHOD("set_player_info", "player_id", "lp", "start_count", "draw_count"), &YGOProBridge::set_player_info);
    ClassDB::bind_method(D_METHOD("new_card", "code", "owner", "player_id", "location", "sequence", "position"), &YGOProBridge::new_card);
    ClassDB::bind_method(D_METHOD("new_tag_card", "code", "owner", "location"), &YGOProBridge::new_tag_card);
    ClassDB::bind_method(D_METHOD("process"), &YGOProBridge::process);
    ClassDB::bind_method(D_METHOD("get_message"), &YGOProBridge::get_message);
    ClassDB::bind_method(D_METHOD("query_card", "player_id", "location", "sequence", "query_flag", "use_cache"), &YGOProBridge::query_card);
    ClassDB::bind_method(D_METHOD("query_field_count", "player_id", "location"), &YGOProBridge::query_field_count);
    ClassDB::bind_method(D_METHOD("query_field_card", "player_id", "location", "query_flag", "use_cache"), &YGOProBridge::query_field_card);
    ClassDB::bind_method(D_METHOD("set_response_int", "value"), &YGOProBridge::set_response_int);
    ClassDB::bind_method(D_METHOD("set_response_bytes", "data"), &YGOProBridge::set_response_bytes);
    ClassDB::bind_method(D_METHOD("preload_script", "script_name"), &YGOProBridge::preload_script);
}

uint8_t* YGOProBridge::static_script_reader(const char* script_name, int* len) {
    if (!active_instance || !active_instance->script_reader_cb.is_valid()) {
        *len = 0;
        return nullptr;
    }
    PackedByteArray bytes = active_instance->script_reader_cb.call(String(script_name));
    *len = bytes.size();
    if (*len <= 0) {
        return nullptr;
    }
    script_buffer.resize(*len);
    std::memcpy(script_buffer.data(), bytes.ptr(), *len);
    return script_buffer.data();
}

uint32_t YGOProBridge::static_card_reader(uint32_t code, void* data) {
    card_data* cdata = static_cast<card_data*>(data);
    std::memset(cdata, 0, sizeof(card_data));
    if (!active_instance || !active_instance->card_reader_cb.is_valid()) {
        return 0;
    }
    Dictionary dict = active_instance->card_reader_cb.call((int64_t)code);
    if (dict.is_empty()) {
        return 0;
    }
    cdata->code = dict.get("id", code);
    cdata->alias = dict.get("alias", 0);
    uint64_t sc = (uint64_t)(int64_t)dict.get("setcode", 0);
for (int i = 0; i < 4; i++) {
    cdata->setcode[i] = (uint16_t)((sc >> (i * 16)) & 0xFFFF);
}

    cdata->type = dict.get("type", 0);
    cdata->level = dict.get("level", 0);
    cdata->attribute = dict.get("attribute", 0);
    cdata->race = dict.get("race", 0);
    cdata->attack = dict.get("atk", 0);
    cdata->defense = dict.get("def", 0);
    cdata->lscale = dict.get("lscale", 0);
    cdata->rscale = dict.get("rscale", 0);
    cdata->link_marker = dict.get("link_marker", 0);
    return 0;
}

uint32_t YGOProBridge::static_message_handler(intptr_t duel_ptr, uint32_t msg_type) {
    if (active_instance && active_instance->message_handler_cb.is_valid()) {
        char buf[1024] = {0};
        get_log_message(duel_ptr, buf);
        active_instance->message_handler_cb.call((int64_t)msg_type, String(buf));
    }
    return 0;
}

void YGOProBridge::set_callbacks(const Callable& script_cb, const Callable& card_cb, const Callable& msg_cb) {
    script_reader_cb = script_cb;
    card_reader_cb = card_cb;
    message_handler_cb = msg_cb;
    set_script_reader(&YGOProBridge::static_script_reader);
    set_card_reader((card_reader)&YGOProBridge::static_card_reader);
    set_message_handler(&YGOProBridge::static_message_handler);
}

bool YGOProBridge::create_duel(int seed) {
    end_duel();
    pduel = ::create_duel((uint_fast32_t)seed);
    return pduel != 0;
}

void YGOProBridge::start_duel(int options) {
    if (pduel) ::start_duel(pduel, (uint32_t)options);
}

void YGOProBridge::end_duel() {
    if (pduel) {
        ::end_duel(pduel);
        pduel = 0;
    }
}

void YGOProBridge::set_player_info(int player_id, int lp, int start_count, int draw_count) {
    if (pduel) ::set_player_info(pduel, player_id, lp, start_count, draw_count);
}

void YGOProBridge::new_card(int code, int owner, int player_id, int location, int sequence, int position) {
    if (pduel) ::new_card(pduel, code, owner, player_id, location, sequence, position);
}

void YGOProBridge::new_tag_card(int code, int owner, int location) {
    if (pduel) ::new_tag_card(pduel, code, owner, location);
}

int YGOProBridge::process() {
    if (!pduel) return 0;
    return (int)::process(pduel);
}

PackedByteArray YGOProBridge::get_message() {
    PackedByteArray result;
    if (!pduel) return result;
    uint8_t buf[4096];
    int32_t len = ::get_message(pduel, buf);
    if (len > 0) {
        result.resize(len);
        std::memcpy(result.ptrw(), buf, len);
    }
    return result;
}

PackedByteArray YGOProBridge::query_card(int player_id, int location, int sequence, int query_flag, bool use_cache) {
    PackedByteArray result;
    if (!pduel) return result;
    uint8_t buf[4096];
    int32_t len = ::query_card(pduel, player_id, location, sequence, query_flag, buf, use_cache ? 1 : 0);
    if (len > 0) {
        result.resize(len);
        std::memcpy(result.ptrw(), buf, len);
    }
    return result;
}

int YGOProBridge::query_field_count(int player_id, int location) {
    if (!pduel) return 0;
    return ::query_field_count(pduel, player_id, location);
}

PackedByteArray YGOProBridge::query_field_card(int player_id, int location, int query_flag, bool use_cache) {
    PackedByteArray result;
    if (!pduel) return result;
    uint8_t buf[16384];
    int32_t len = ::query_field_card(pduel, player_id, location, query_flag, buf, use_cache ? 1 : 0);
    if (len > 0) {
        result.resize(len);
        std::memcpy(result.ptrw(), buf, len);
    }
    return result;
}

void YGOProBridge::set_response_int(int value) {
    if (pduel) ::set_responsei(pduel, value);
}

void YGOProBridge::set_response_bytes(const PackedByteArray& data) {
    if (pduel && data.size() > 0) {
        ::set_responseb(pduel, const_cast<uint8_t*>(data.ptr()));
    }
}

int YGOProBridge::preload_script(const String& script_name) {
    if (!pduel) return 0;
    return ::preload_script(pduel, script_name.utf8().get_data());
}""",

    "src/register_types.cpp": """#include "ygopro_bridge.h"
#include <gdextension_interface.h>
#include <godot_cpp/core/defs.hpp>
#include <godot_cpp/godot.hpp>

using namespace godot;

void initialize_ygopro_module(ModuleInitializationLevel p_level) {
    if (p_level != MODULE_INITIALIZATION_LEVEL_SCENE) {
        return;
    }
    ClassDB::register_class<YGOProBridge>();
}

void uninitialize_ygopro_module(ModuleInitializationLevel p_level) {
    if (p_level != MODULE_INITIALIZATION_LEVEL_SCENE) {
        return;
    }
}

extern "C" {
GDExtensionBool GDE_EXPORT ygopro_library_init(
    GDExtensionInterfaceGetProcAddress p_get_proc_address,
    const GDExtensionClassLibraryPtr p_library,
    GDExtensionInitialization *r_initialization
) {
    godot::GDExtensionBinding::InitObject init_obj(p_get_proc_address, p_library, r_initialization);
    init_obj.register_initializer(initialize_ygopro_module);
    init_obj.register_terminator(uninitialize_ygopro_module);
    init_obj.set_minimum_library_initialization_level(MODULE_INITIALIZATION_LEVEL_SCENE);
    return init_obj.init();
}
}""",

    "SConstruct": """#!/usr/bin/env python
import os
import sys

env = SConscript("godot-cpp/SConstruct")

env.Append(CPPPATH=[
    "src/",
    "thirdparty/ygopro-core/",
    "thirdparty/lua/"
])

sources = Glob("src/*.cpp")
sources += Glob("thirdparty/ygopro-core/*.cpp")
sources += Glob("thirdparty/lua/*.c")

sources = [s for s in sources if os.path.basename(str(s)) not in ["lua.c", "luac.c"]]

if env["platform"] == "ios":
    library = env.StaticLibrary(
        "project/addons/ygopro_bridge/bin/ios/libygopro_bridge.{}.{}.a".format(
            env["platform"], env["target"]
        ),
        source=sources,
    )

Default(library)""",

    "ygopro_bridge.gdextension": """[configuration]

entry_symbol = "ygopro_library_init"
compatibility_minimum = "4.3"
reloadable = false

[libraries]

ios.debug.arm64 = "res://addons/ygopro_bridge/bin/ios/libygopro_bridge.ios.template_debug.arm64.a"
ios.release.arm64 = "res://addons/ygopro_bridge/bin/ios/libygopro_bridge.ios.template_release.arm64.a"
"""
}

for path, content in files.items():
    with open(path, "w", encoding="utf-8") as f:
        f.write(content.strip())
        f.write(chr(10))


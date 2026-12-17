#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#define BITFIELD_BIT(bit) (1u << (bit))
#define MIN2(first, second) ((first) < (second) ? (first) : (second))
#define MAX2(first, second) ((first) > (second) ? (first) : (second))
#define ARRAY_SIZE(values) (sizeof(values) / sizeof((values)[0]))
#define ACCESS_CAN_SPECULATE 1
#define align(value, unit) (((value) + (unit) - 1) / (unit) * (unit))

struct ir3_ubo_info { uint32_t block; };
struct ir3_ubo_range {
    struct ir3_ubo_info ubo;
    uint32_t start, end, offset;
    bool can_speculate;
};
struct ir3_ubo_analysis_state { struct ir3_ubo_range range[8]; int num_enabled; uint32_t size; };
struct ir3_const_state {
    struct ir3_ubo_analysis_state ubo_state;
    struct { uint32_t max_const_offset_vec4; } allocs;
    uint32_t num_ubos;
};
struct ir3_compiler { int gen; struct { bool push_ubo_with_preamble; } options; };
struct ir3_shader_variant { struct ir3_compiler *compiler; struct ir3_const_state constants; };
typedef struct { uint32_t block, start, end, access; } nir_intrinsic_instr;
typedef struct { nir_intrinsic_instr *loads; unsigned count; } Block;
typedef struct { Block *impl; bool is_preamble; } nir_shader;

#define ir3_const_state_mut(variant) (&(variant)->constants)
#define ir3_pointer_size(compiler) 2
#define ir3_const_reserve_space(allocs, kind, size, alignment) assert((size) == 0)
#define const_align_vec4(compiler) 1
#define ir3_const_state_get_free_space(...) 16
#define ir3_const_alloc(allocs, kind, size, alignment) (allocated += (size))
#define nir_foreach_function(function, shader) for (nir_shader *function = shader; function; function = NULL)
#define nir_foreach_block(block, implementation) for (Block *block = implementation; block; block = NULL)
#define nir_foreach_instr(instr, block) for (nir_intrinsic_instr *instr = (block)->loads; instr < (block)->loads + (block)->count; ++instr)
#define instr_is_load_ubo(instr) true
#define nir_instr_as_intrinsic(instr) (instr)
#define nir_intrinsic_access(instr) ((instr)->access)

static uint32_t allocated;

static bool get_ubo_info(nir_intrinsic_instr *load, struct ir3_ubo_info *info) {
    info->block = load->block;
    return true;
}

static bool get_ubo_load_range(nir_shader *shader, nir_intrinsic_instr *load, uint32_t alignment,
                               struct ir3_ubo_range *range) {
    range->start = load->start;
    range->end = load->end;
    return true;
}

#include "ranges.inc"

int main(void) {
    struct ir3_compiler compiler = {6, {true}};
    struct ir3_shader_variant variant = {.compiler = &compiler};
    struct ir3_ubo_analysis_state *state = &variant.constants.ubo_state;
    nir_intrinsic_instr loads[] = {{0, 0, 16, 1}, {0, 32, 48, 0}, {0, 16, 32, 1}, {1, 0, 16, 1}};
    Block block = {loads, ARRAY_SIZE(loads)};
    nir_shader shader = {&block, false};
    uint32_t buffers[2][12], uniforms[16];
    for (unsigned binding = 0; binding < 2; ++binding)
        for (unsigned word = 0; word < 12; ++word)
            buffers[binding][word] = 0x80000000u ^ (binding << 28) ^ (word * 0x1234567u);
    buffers[0][3] = 0x7fc12345u;
    ir3_shader_debug = IR3_DBG_NOEARLYPREAMBLE;
    assert(ir3_shader_debug_hash_key() == 0x20000);
    ir3_nir_analyze_ubo_ranges(&shader, &variant);
    assert(allocated == 4 && state->size == 64 && state->num_enabled == 2);
    assert(!state->range[0].can_speculate && state->range[1].can_speculate);
    for (int index = 0; index < state->num_enabled; ++index) {
        const struct ir3_ubo_range *range = &state->range[index];
        memcpy(uniforms + range->offset / 4, buffers[range->ubo.block] + range->start / 4, range->end - range->start);
    }
    for (unsigned index = 0; index < block.count; ++index) {
        nir_intrinsic_instr *load = &loads[index];
        struct ir3_ubo_range desired = {.start = load->start, .end = load->end};
        const struct ir3_ubo_range *range = get_existing_range(load, state, &desired);
        assert(range && range->offset + load->end - range->start <= sizeof uniforms);
        assert(!memcmp(uniforms + (range->offset + load->start - range->start) / 4,
                       buffers[load->block] + load->start / 4, load->end - load->start));
    }
    ir3_shader_debug |= IR3_DBG_NOUBOOPT;
    assert(ir3_shader_debug_hash_key() == 0x20200);
    allocated = 0;
    ir3_nir_analyze_ubo_ranges(&shader, &variant);
    assert(!allocated && !state->size && !state->num_enabled);
    for (unsigned index = 0; index < block.count; ++index) {
        struct ir3_ubo_range desired = {.start = loads[index].start, .end = loads[index].end};
        assert(!get_existing_range(&loads[index], state, &desired));
    }
    puts("PASS: gen6 IR3 range plan 64 -> 0 bytes, 16 words equal, guarded merge, distinct cache keys");
}

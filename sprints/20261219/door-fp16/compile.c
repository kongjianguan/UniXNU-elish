#include "freedreno_dev_info.h"
#include "ir3_compiler.h"
#include "ir3_nir.h"
#include "ir3_shader.h"
#include "compiler/spirv/nir_spirv.h"
#include "freedreno/isa/ir3-isa.h"

int main(int argc, char **argv)
{
   if (argc != 2)
      return 1;
   FILE *input = fopen(argv[1], "rb");
   if (!input || fseek(input, 0, SEEK_END))
      return 2;
   long size = ftell(input);
   if (size < 20 || size > 16 * 1024 * 1024 || size % 4 || fseek(input, 0, SEEK_SET))
      return 3;
   uint32_t *words = malloc(size);
   if (!words || fread(words, 1, size, input) != (size_t)size || words[0] != 0x07230203)
      return 4;
   fclose(input);
   glsl_type_singleton_init_or_ref();
   const struct fd_dev_id device = {.gpu_id = 650, .chip_id = 0x06050002};
   if (!fd_dev_is_supported(&device))
      return 5;
   const struct fd_dev_info info = fd_dev_info(&device);
   const struct ir3_compiler_options options = {
      .push_ubo_with_preamble = true, .disable_cache = true,
      .bindless_fb_read_descriptor = -1, .bindless_fb_read_slot = -1,
      .storage_16bit = info.props.storage_16bit, .storage_8bit = info.props.storage_8bit,
      .shared_push_consts = true,
   };
   struct ir3_compiler *compiler = ir3_compiler_create(NULL, &device, &info, &options);
   if (!compiler || compiler->gen != 6 || !compiler->mergedregs)
      return 6;
   const struct spirv_to_nir_options spirv = {
      .environment = NIR_SPIRV_VULKAN, .mediump_16bit_alu = true,
      .ubo_addr_format = nir_address_format_vec2_index_32bit_offset,
      .ssbo_addr_format = nir_address_format_vec2_index_32bit_offset,
      .phys_ssbo_addr_format = nir_address_format_64bit_global,
      .push_const_addr_format = nir_address_format_logical,
      .shared_addr_format = nir_address_format_32bit_offset,
      .global_addr_format = nir_address_format_64bit_global,
   };
   nir_shader *nir = spirv_to_nir(words, size / 4, NULL, MESA_SHADER_FRAGMENT, "main", &spirv,
                                  ir3_get_compiler_options(compiler));
   free(words);
   if (!nir || nir->info.num_ubos || nir->info.num_ssbos || nir->info.num_textures || nir->info.num_images)
      return 7;
   NIR_PASS(_, nir, nir_lower_variable_initializers, nir_var_function_temp);
   NIR_PASS(_, nir, nir_lower_returns);
   NIR_PASS(_, nir, nir_inline_functions);
   NIR_PASS(_, nir, nir_opt_copy_prop);
   NIR_PASS(_, nir, nir_opt_constant_folding);
   NIR_PASS(_, nir, nir_opt_deref);
   nir_remove_non_cmat_call_entrypoints(nir);
   if (!nir_shader_get_entrypoint(nir))
      return 9;
   NIR_PASS(_, nir, nir_lower_variable_initializers, nir_var_all);
   NIR_PASS(_, nir, nir_split_var_copies);
   NIR_PASS(_, nir, nir_split_per_member_structs);
   NIR_PASS(_, nir, nir_remove_dead_variables, nir_var_shader_in | nir_var_shader_out | nir_var_system_value,
            &(nir_remove_dead_variables_options){0});
   NIR_PASS(_, nir, nir_lower_global_vars_to_local);
   NIR_PASS(_, nir, nir_opt_find_array_copies);
   NIR_PASS(_, nir, nir_opt_copy_prop_vars);
   NIR_PASS(_, nir, nir_opt_dce);
   nir_shader_gather_info(nir, nir_shader_get_entrypoint(nir));
   NIR_PASS(_, nir, nir_split_var_copies);
   NIR_PASS(_, nir, nir_lower_var_copies);
   NIR_PASS(_, nir, nir_lower_mediump_vars, nir_var_function_temp | nir_var_shader_temp | nir_var_mem_shared);
   NIR_PASS(_, nir, nir_opt_copy_prop_vars);
   NIR_PASS(_, nir, nir_opt_combine_stores, nir_var_all);
   NIR_PASS(_, nir, nir_lower_system_values);
   NIR_PASS(_, nir, nir_lower_is_helper_invocation);
   struct ir3_optimize_options optimize = {0};
   ir3_optimize_loop(compiler, &optimize, nir);
   ir3_nir_lower_io_vars_to_temporaries(nir);
   nir_assign_io_var_locations(nir, nir_var_shader_in);
   nir_assign_io_var_locations(nir, nir_var_shader_out);
   ir3_nir_lower_io(nir);
   NIR_PASS(_, nir, nir_recompute_io_bases, nir_var_shader_in | nir_var_shader_out);
   nir_shader_gather_info(nir, nir_shader_get_entrypoint(nir));
   if (nir->num_outputs != 1)
      return 10;
   const struct ir3_shader_options config = {
      .api_wavesize = IR3_SINGLE_OR_DOUBLE, .real_wavesize = IR3_SINGLE_OR_DOUBLE,
      .nir_options = {.robust_modes = nir_var_mem_ubo | nir_var_mem_ssbo},
   };
   ir3_finalize_nir(compiler, &config.nir_options, nir);
   struct ir3_shader *shader = ir3_shader_from_nir(compiler, nir, &config);
   const struct ir3_shader_key key = {0};
   struct ir3_shader_variant *variant = ir3_shader_get_variant(shader, &key, false, false, NULL, NULL);
   if (!variant || !variant->bin || !variant->info.instrs_count)
      return 8;
   const struct ir3_info *stats = &variant->info;
   printf("{\"instructions\":%u,\"halfRegs\":%d,\"regs\":%d,\"cov\":%u,\"nops\":%u,"
          "\"preamble\":%u,\"waves\":%d,\"subgroup\":%u,\"merged\":%d}\n",
          stats->instrs_count, stats->max_half_reg + 1, stats->max_reg + 1, stats->cov_count,
          stats->nops_count, stats->preamble_instrs_count, stats->max_waves, stats->subgroup_size,
          variant->mergedregs);
   const struct isa_decode_options decode = {.gpu_id = 650, .show_errors = true};
   ir3_isa_disasm(variant->bin, stats->sizedwords * 4, stdout, &decode);
   ir3_shader_destroy(shader);
   glsl_type_singleton_decref();
   return 0;
}

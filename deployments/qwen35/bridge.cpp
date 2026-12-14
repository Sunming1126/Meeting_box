#include <cstddef>
#include <cstdio>
#include "rkllm.h"

using AppCallback = void (*)(const char*, int, float, int, float, int, float);
static LLMHandle model = nullptr;
static AppCallback output = nullptr;
static RKLLMCallback callbacks{};

static int on_result(RKLLMResult* result, void*, LLMCallState state) {
    if (output) {
        const RKLLMPerfStat perf = result ? result->perf : RKLLMPerfStat{};
        output(result && result->text ? result->text : "", static_cast<int>(state),
               perf.prefill_time_ms, perf.prefill_tokens, perf.generate_time_ms,
               perf.generate_tokens, perf.memory_usage_mb);
    }
    return 0;
}

extern "C" int bridge_init(const char* path, int context) {
    RKLLMParam param = rkllm_createDefaultParam();
    param.model_path = path;
    param.max_context_len = context;
    param.max_new_tokens = 512;
    param.skip_special_token = true;
    param.ignore_eos_token = false;
    param.is_async = false;
    param.n_keep = -1;
    param.top_k = 20;
    param.top_p = 0.9f;
    param.temperature = 0.7f;
    param.repeat_penalty = 1.05f;
    param.extend_param.embed_flash = 1;
    param.extend_param.enabled_cpus_num = 4;
    param.extend_param.enabled_cpus_mask = CPU4 | CPU5 | CPU6 | CPU7;
    param.extend_param.n_batch = 1;
    callbacks.result_callback = on_result;
    int result = rkllm_init(&model, &param, &callbacks);
    if (result != 0) return result;
    // The HTTP layer renders the verified text-only Qwen chat template.
    result = rkllm_set_chat_template(model, "", "", "");
    if (result != 0) { rkllm_destroy(model); model = nullptr; }
    return result;
}

extern "C" int bridge_run(const char* prompt, int limit, int thinking, float temperature, AppCallback callback) {
    if (!model) return -1;
    output = callback;
    int result = rkllm_clear_kv_cache(model, 0, nullptr, nullptr);
    if (result != 0) { output = nullptr; return result; }
    RKLLMInput input{};
    input.role = "user";
    input.enable_thinking = thinking != 0;
    input.input_type = RKLLM_INPUT_PROMPT;
    input.prompt_input = prompt;
    RKLLMSamplingParam sampling{};
    sampling.top_k = temperature <= 0 ? 1 : 20;
    sampling.top_p = 0.9f;
    sampling.temperature = temperature <= 0 ? 1.0f : temperature;
    sampling.repeat_penalty = 1.05f;
    RKLLMInferParam params{};
    params.mode = RKLLM_INFER_GENERATE;
    params.keep_history = 0;
    params.max_new_tokens = limit;
    params.sampling_params = &sampling;
    result = rkllm_run(model, &input, &params, nullptr);
    output = nullptr;
    return result;
}

extern "C" int bridge_abort() { return model ? rkllm_abort(model) : 0; }
extern "C" void bridge_destroy() { if (model) { rkllm_destroy(model); model = nullptr; } }

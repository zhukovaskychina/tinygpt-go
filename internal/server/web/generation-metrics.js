export function validGenerationMetrics(value) {
  return value && Number.isInteger(value.completion_tokens) && value.completion_tokens >= 0 &&
    Number.isFinite(value.elapsed_ms) && value.elapsed_ms > 0 &&
    Number.isFinite(value.tokens_per_second) && value.tokens_per_second >= 0 && typeof value.final === "boolean";
}

export function formatGenerationMetrics(value) {
  if (!validGenerationMetrics(value)) return "";
  return `${value.final ? "平均 " : ""}${value.tokens_per_second.toFixed(1)} token/s · ${value.completion_tokens} tokens · ${(value.elapsed_ms / 1000).toFixed(2)} s`;
}

export const generationMetricsDescription = "实际采样 token 数 ÷ 生成耗时（含首 token 等待，不含语音识别和播放）；结束时含 EOS/停止 token。";

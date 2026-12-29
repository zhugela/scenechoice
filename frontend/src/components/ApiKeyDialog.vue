<script setup lang="ts">
import { nextTick, onBeforeUnmount, ref, watch } from "vue";

import { clearStoredApiKey, readStoredApiKey, saveStoredApiKey } from "@/utils/apiKeyStorage";

const props = defineProps<{ open: boolean; hasApiKey: boolean }>();
const emit = defineEmits<{
  (event: "close"): void;
  (event: "saved", apiKey: string): void;
}>();
const apiKey = ref("");
const persist = ref(false);
const input = ref<HTMLInputElement | null>(null);

function syncForm(): void {
  const stored = readStoredApiKey();
  apiKey.value = stored.apiKey;
  persist.value = stored.persist;
}
function close(): void { emit("close"); }
function save(): void {
  const result = saveStoredApiKey(apiKey.value, persist.value);
  emit("saved", result.apiKey);
  close();
}
function clear(): void {
  clearStoredApiKey();
  apiKey.value = "";
  persist.value = false;
  emit("saved", "");
  close();
}
function onKeydown(event: KeyboardEvent): void {
  if (event.key === "Escape" && props.open) close();
}

watch(() => props.open, (open) => {
  if (typeof document === "undefined") return;
  document.body.style.overflow = open ? "hidden" : "";
  if (open) {
    syncForm();
    void nextTick(() => input.value?.focus());
  }
});
onBeforeUnmount(() => {
  document.removeEventListener("keydown", onKeydown);
  if (typeof document !== "undefined") document.body.style.overflow = "";
});
if (typeof document !== "undefined") document.addEventListener("keydown", onKeydown);
</script>

<template>
  <div v-if="open" class="api-key-layer" role="presentation" @click.self="close">
    <section class="api-key-dialog" role="dialog" aria-modal="true" aria-labelledby="api-key-title">
      <header class="api-key-head">
        <div>
          <span class="eyebrow">连接设置</span>
          <h2 id="api-key-title">自带 DeepSeek Key</h2>
        </div>
        <button class="ghost" type="button" aria-label="关闭密钥设置" @click="close">×</button>
      </header>
      <p class="api-key-copy">仅在生成自定义剧本或新旁白时随请求发往后端，服务端不落库不记日志；玩 3 部精选剧与推进选择无需填写。</p>
      <label class="api-key-label" for="deepseek-api-key">DeepSeek Key</label>
      <input id="deepseek-api-key" ref="input" v-model="apiKey" type="password" autocomplete="off" spellcheck="false" placeholder="粘贴你的 Key" />
      <label class="api-key-persist"><input v-model="persist" type="checkbox" /> 记住在本机浏览器（localStorage）</label>
      <div class="api-key-actions">
        <button class="ghost" type="button" :disabled="!hasApiKey && !apiKey" @click="clear">清除密钥</button>
        <span class="api-key-spacer"></span>
        <button class="ghost" type="button" @click="close">取消</button>
        <button class="primary api-key-save" type="button" @click="save">保存密钥</button>
      </div>
    </section>
  </div>
</template>

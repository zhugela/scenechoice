<script setup lang="ts">
import { onBeforeUnmount, ref, watch } from "vue";

const props = withDefaults(defineProps<{ active: boolean; resetKey: string; duration?: number }>(), { duration: 15 });
const remaining = ref(props.duration);
let timer: number | undefined;

function clearTimer(): void {
  if (timer !== undefined) window.clearInterval(timer);
  timer = undefined;
}
function reset(): void {
  clearTimer();
  remaining.value = props.duration;
  if (!props.active) return;
  timer = window.setInterval(() => {
    if (remaining.value > 0) remaining.value -= 1;
    else clearTimer();
  }, 1000);
}
watch(() => [props.active, props.resetKey, props.duration], reset, { immediate: true });
onBeforeUnmount(clearTimer);
</script>

<template>
  <div v-if="active" class="tension-bar" :class="{ expired: remaining === 0 }" role="status">
    <div class="tension-line"><i :style="{ width: `${(remaining / duration) * 100}%` }"></i></div>
    <span v-if="remaining > 0">给这一幕一个回答 · {{ remaining }}s</span>
    <span v-else>对方正在等你回答</span>
  </div>
</template>

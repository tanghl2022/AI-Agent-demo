<script setup lang="ts">
defineProps<{user:boolean;busy:boolean;draft:boolean;feedback:string;canRetry:boolean}>()
defineEmits(['copy','edit','retry'])
</script>
<template>
  <span class="chat-tools">
    <span role="status">{{feedback}}</span>
    <button type="button" title="复制" aria-label="复制" @click="$emit('copy')">
      <svg viewBox="0 0 24 24" aria-hidden="true"><rect x="8" y="8" width="12" height="13" rx="2"/><path d="M15 5V4a1 1 0 0 0-1-1H5a2 2 0 0 0-2 2v10a1 1 0 0 0 1 1h1"/></svg>
    </button>
    <button v-if="user" type="button" title="重新编辑" aria-label="重新编辑" :disabled="busy||draft" @click="$emit('edit')">
      <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 16 16 4a2.83 2.83 0 0 1 4 4L8 20l-5 1zM14 6l4 4"/></svg>
    </button>
    <button v-else-if="canRetry" type="button" title="重新生成（再次发送原问题）" aria-label="重新生成" :disabled="busy||draft" @click="$emit('retry')">
      <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 10a9 9 0 1 1 2 8M3 4v6h6"/></svg>
    </button>
  </span>
</template>
<style scoped>
.chat-tools { display:inline-flex;align-items:center;gap:2px;color:#526784 }
button { display:grid;place-items:center;width:26px;height:26px;padding:0;border:none;border-radius:6px;background:transparent;color:inherit;cursor:pointer }
button:hover,button:focus-visible { color:#174db4;background:#e4edfc }
button:disabled { opacity:.4;cursor:default }
svg { width:15px;height:15px;fill:none;stroke:currentColor;stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round }
@media (hover:none), (pointer:coarse) { button { width:36px;height:36px } }
</style>

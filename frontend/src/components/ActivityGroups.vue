<script setup lang="ts">
import {phases,cacheText,tokenText,type Group} from './activity'
defineProps<{title:string;rows:Group[];tools?:boolean;phase?:boolean}>()
</script>
<template>
  <h3>{{title}}</h3>
  <div class="scroll">
    <table>
      <thead><tr><th>{{title}}</th><th>{{tools?'调用次数':title==='请求接口'?'请求次数':'次数'}}</th>
        <template v-if="!tools"><th v-if="title==='请求接口'">模型调用</th><th>输入</th><th>其中缓存命中</th><th>输出</th><th>Token 合计</th><th>缺量次数</th></template>
        <th>失败</th><th>平均 ms</th><th>P50</th><th>P95</th><th>P99</th>
      </tr></thead>
      <tbody><tr v-for="r in rows" :key="r.name"><td>{{phase?phases[r.name]||r.name:r.name}}</td><td>{{r.count}}</td>
        <template v-if="!tools"><td v-if="title==='请求接口'">{{r.calls}}</td>
          <td>{{r.calls>r.missing?r.input:'—'}}</td><td>{{cacheText(r)}}</td><td>{{r.calls>r.missing?r.output:'—'}}</td><td><b>{{tokenText(r)}}</b></td><td>{{r.missing}}</td></template>
        <td>{{r.failed}}</td><td>{{r.avg}}</td><td>{{r.p50}}</td><td>{{r.p95}}</td><td>{{r.p99}}</td>
      </tr></tbody>
    </table>
    <p v-if="!rows.length">所选范围内没有记录</p>
  </div>
</template>

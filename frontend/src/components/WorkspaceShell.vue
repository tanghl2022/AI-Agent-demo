<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { apiHeaders, setCredential } from '../services/agent'
import { system, type Choice, type Login } from '../services/system'
import { activeMenu, authorizedMenus, icons, type Profile } from '../utils/navigation'

const props = defineProps<{ lab: boolean; loading: boolean }>()
const emit = defineEmits<{ reset: []; signedIn: [] }>()
const token = ref('')
const tenant = ref(props.lab ? 'sandbox' : '')
const username = ref(props.lab ? 'admin' : '')
const password = ref('')
const external = ref(false)
const choices = ref<Choice[]>([])
const selected = computed(() => choices.value.findIndex(c => c.warehouse === profile.value?.warehouse && c.role === profile.value?.role))
const profile = ref<Profile>()
const hash = ref(location.hash)
const menus = computed(() => profile.value ? authorizedMenus(profile.value) : [])
const groups = computed(() => [...new Set(menus.value.map(m => m.section))])
const folded=ref<string[]>([])
const secondary=['batches','verify','reviews','home','alerts','slow','supply','classification','trends','inbox','strategies','comparison','tenants','menus','dictionary','logins','access']
function groupItems(group:string,extra=false){
  return menus.value.filter(m=>m.section===group && secondary.includes(m.code)===extra)
}
function toggleGroup(group:string){
  folded.value=folded.value.includes(group)?folded.value.filter(g=>g!==group):[...folded.value,group]
}
const active = computed(() => activeMenu(menus.value, hash.value))
const open = ref(false)
const pending = ref(false)
const error = ref('')
function navigate() {
  hash.value = location.hash
  folded.value=folded.value.filter(g=>g!==active.value?.section)
  open.value = false
  if (active.value && location.hash !== '#/'+active.value.code)
    history.replaceState(null,'','#/'+active.value.code)
  window.scrollTo(0,0)
}
function clear() {
  profile.value = undefined
  choices.value = []
  setCredential('')
  password.value = token.value = ''
  emit('reset')
}
async function logout() {
  try {
    if (choices.value.length) await system('logout', {})
    error.value = ''
  } catch { error.value = '本地已退出，服务端会话撤销未确认。' }
  finally { clear() }
}
function expired() {
  clear()
  error.value = '登录已失效，请重新登录。'
}
function accept(data: Login) {
  setCredential(data.token)
  choices.value = data.choices
  profile.value = data.profile
  emit('reset')
  if (data.profile.permissions.includes('inventory:read')) emit('signedIn')
  navigate()
}
async function switchWarehouse(event: Event) {
  const select = event.target as HTMLSelectElement
  const choice = choices.value[Number(select.value)]
  select.value = String(selected.value)
  pending.value = true
  try {
    accept(await system<Login>('switch',{warehouse:choice.warehouse,role:choice.role}))
    error.value = ''
  } catch { error.value = '切换失败，请确认授权或重新登录。' }
  finally { pending.value = false }
}
async function connect(guest = false) {
  if (pending.value || props.loading) return
  pending.value = true
  error.value = ''
  try {
    if (!guest && !external.value) {
      accept(await system<Login>('login',{tenant:tenant.value,user:username.value,password:password.value}))
    } else {
      setCredential(guest ? '' : token.value)
      const res = await fetch('/api/agent/access',{headers:apiHeaders(),cache:'no-store'})
      if (!res.ok) throw Error('凭证无效或授权服务不可用。')
      profile.value = await res.json()
      navigate()
    }
    if (!menus.value.length) throw Error('当前身份没有可访问的页面。')
  } catch (reason) {
    clear()
    error.value = reason instanceof Error ? reason.message : '无法登录'
  } finally { pending.value = false; password.value = token.value = '' }
}
onMounted(() => {
  window.addEventListener('hashchange',navigate)
  window.addEventListener('session-expired',expired)
  if (props.lab) void connect(true)
})
onUnmounted(() => {
  window.removeEventListener('hashchange',navigate)
  window.removeEventListener('session-expired',expired)
})
</script>

<template>
  <div v-if="profile && active" class="shell">
    <aside :class="{open}">
      <div class="brand"><b>W</b><div>智能仓储<small>WMS · AI 工作台</small></div></div>
      <nav v-for="group in groups" :key="group">
        <button class="group" :aria-expanded="!folded.includes(group)" @click="toggleGroup(group)">{{ group }}<span aria-hidden="true">{{folded.includes(group)?'＋':'−'}}</span></button>
        <div v-show="!folded.includes(group)">
        <a v-for="m in groupItems(group)" :key="m.code"
           :href="'#/'+m.code" :aria-current="active.code === m.code ? 'page' : undefined" @click="open=false">
          <svg viewBox="0 0 24 24" aria-hidden="true"><path :d="icons[m.code]" /></svg>{{ m.label }}
        </a>
        <details v-if="groupItems(group,true).length" :open="groupItems(group,true).some(m=>m.code===active.code)">
          <summary>更多功能</summary>
          <a v-for="m in groupItems(group,true)" :key="m.code" :href="'#/'+m.code"
             :aria-current="active.code===m.code?'page':undefined" @click="open=false">
            <svg viewBox="0 0 24 24" aria-hidden="true"><path :d="icons[m.code]" /></svg>{{m.label}}
          </a>
        </details>
        </div>
      </nav>
      <div class="user">{{ profile.userName }}<small>{{ profile.roleName }} · {{ profile.tenantName }}</small></div>
    </aside>
    <button v-if="open" class="shade" aria-label="关闭导航" @click="open=false"></button>
    <div class="content">
      <header><button class="toggle" aria-label="打开导航" @click="open=true">☰</button>
        <span>{{ active.section }}　/　<b>{{ active.label }}</b></span>
        <select v-if="choices.length" aria-label="切换仓库和角色" class="scope" :value="selected"
          :disabled="loading || pending" @change="switchWarehouse">
          <option v-for="(c,index) in choices" :key="index" :value="index">{{ c.label }} · {{ c.warehouse }} / {{ c.role }}</option>
        </select>
        <span v-else class="scope">{{ profile.warehouseName }} · {{ profile.warehouse }}</span>
        <em v-if="lab">模拟数据 · {{ choices.length ? '临时管理库' : '只读演示 · 仅显示查询菜单' }}</em>
        <button :disabled="loading || pending" @click="logout">{{ lab && !choices.length ? '账号登录（管理员）' : '退出登录' }}</button>
      </header>
      <main>
        <h1>{{ active.label }}</h1>
        <p v-if="error" role="alert">{{ error }}</p>
        <slot :key="profile.tenant + '/' + profile.user + '/' + profile.warehouse + '/' + profile.role" :page="active.code" :profile="profile" :codes="menus.map(m => m.code)" />
      </main>
    </div>
  </div>
  <form v-else class="login" @submit.prevent="connect(false)">
    <h1>智能仓储工作台</h1>
    <template v-if="!external">
      <p v-if="lab">临时管理库 · 仅模拟数据<br/>sandbox / admin / Demo-Admin-2026<br/>调拨复核 · sandbox / checker / Demo-Check-2026</p>
      <label>租户编码<input v-model.trim="tenant" required maxlength="64" /></label>
      <label>用户账号<input v-model.trim="username" required maxlength="64" autocomplete="username" /></label>
      <label>密码<input v-model="password" type="password" required maxlength="128" autocomplete="current-password" /></label>
    </template>
    <input v-else v-model.trim="token" type="password" autocomplete="off" placeholder="访问令牌" required />
    <p role="alert">{{ error }}</p>
    <button :disabled="pending">{{ pending ? '正在读取授权…' : '登录' }}</button>
    <button v-if="lab" type="button" :disabled="pending" @click="connect(true)">返回只读演示</button>
    <button v-else type="button" @click="external=!external">{{ external ? '账号登录' : '企业令牌登录' }}</button>
  </form>
</template>

<style scoped>
.shell { min-height:100vh;background:#f8f6f3;color:#1d2935;font-size:14px }
aside { width:232px;position:fixed;inset:0 auto 0 0;background:white;border-right:1px solid #eeeae5;overflow:auto;display:flex;flex-direction:column;z-index:5 }
.brand,header { display:flex;align-items:center;gap:12px;min-height:72px;background:white;border-bottom:1px solid #eeeae5;padding:0 24px }
.brand { font-size:19px;font-weight:700 }
.brand b { background:#f58133;color:white;padding:9px 11px;border-radius:11px }
small { display:block;font-size:12px;color:#7a8794;margin-top:4px;font-weight:400 }
nav { margin:0 14px;padding:14px 0;border-bottom:1px solid #eef0f1 }
summary{cursor:pointer;color:#657a8e;font-size:13px;padding:10px 16px}
.group{display:flex;justify-content:space-between;width:100%;padding:6px 12px;border:0;font-size:14px;font-weight:700;color:#50677d}
a { display:flex;align-items:center;gap:13px;color:#475664;text-decoration:none;border-radius:8px;padding:12px 16px;margin:2px 0;position:relative }
a:hover { background:#faf7f4 }
a[aria-current] { background:#fff1e7;color:#cb560a;font-weight:600 }
a[aria-current]::before { content:"";position:absolute;left:0;height:19px;width:4px;background:#fa8736;border-radius:2px }
svg { width:18px;height:18px;stroke:currentColor;fill:none;stroke-width:1.7;stroke-linejoin:round;stroke-linecap:round }
.user { padding:20px 26px;margin-top:auto }
.content { margin-left:232px }
header { color:#76828d;flex-wrap:wrap;padding-block:10px }
header b,.scope {color:#263647}
.scope {margin-left:auto}
em {background:#fff1df;color:#a94f0e;border-radius:6px;padding:6px 9px;font-size:12px;font-style:normal}
main { padding:24px;max-width:1700px;margin:auto }
h1 {font-size:22px;line-height:1.1;border-left:5px solid #f58232;padding-left:10px;margin:2px 0 20px}
button,input,select {font:inherit;border:1px solid #dedede;background:white;padding:8px;border-radius:6px}
button {cursor:pointer}
.login {max-width:420px;margin:15vh auto;background:white;padding:30px;border-radius:15px}
.login input,.login button {width:100%;margin:6px 0 14px}
.login button+button {background:white;color:#8b400c;border:1px solid #ccc}
[role=alert]{color:#a12d20}
select {max-width:100%}
.login button {background:#bf540c;color:white;border:none}
.toggle,.shade {display:none}
@media(min-width:721px) and (max-width:1000px) {
  aside {width:180px}
  .content {margin-left:180px}
  .brand,header,main {padding:12px}
  nav {margin:0 8px}
  a {padding:10px;gap:8px}
}
@media(max-width:720px) {
  aside {transform:translateX(-100%)}
  aside.open {transform:none}
  .content {margin:0}
  .toggle,.shade {display:block}
  .shade {position:fixed;inset:0;background:#15223055;z-index:4}
  main,header {padding:14px}
}
</style>

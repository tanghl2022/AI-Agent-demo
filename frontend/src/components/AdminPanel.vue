<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { system } from '../services/system'
import type { Profile } from '../utils/navigation'

type Row = {id:string;label:string;enabled:boolean;category?:string;sort_order?:number;permission_code?:string;
  occurred_at?:string;actor?:string;warehouse?:string;event_name?:string;target?:string;succeeded?:boolean}
type Data = { rows:Row[]; warehouses?:Row[]; roles?:Row[];
  assignments?:{user_id:string;role_id:string;warehouse:string}[];
  menus?:{code:string;label:string;section_name:string}[]; grants?:{role_id:string;menu_code:string}[] }
const props = defineProps<{page:string;profile:Profile}>()
const data = ref<Data>({rows:[]})
const busy = ref(false)
const note = ref('')
const error = ref('')
const search = ref('')
const editor = ref<HTMLDialogElement>()
const logs = ['logins','operations'].includes(props.page)
const grantsOnly=props.page==='permissions'
const url = 'manage/' + (grantsOnly?'roles':props.page)
const blank = () => ({id:'',label:'',category:'',enabled:true,password:'',warehouse:'',role:'',
  menus:[] as string[],sortOrder:0,create:true})
const form = ref(blank())
const groups = computed(() => [...new Set(data.value.menus?.map(m=>m.section_name))])
const filtered = computed(() => data.value.rows.filter(r =>
  Object.values(r).join(' ').toLowerCase().includes(search.value.trim().toLowerCase())))
function assignments(id:string) {
  return data.value.assignments?.filter(a=>a.user_id===id) ?? []
}
function protectedRow(r:Row) {
  if (props.page==='tenants') return r.id===props.profile.tenant
  if (props.page==='users') return r.id===props.profile.user || assignments(r.id).some(a=>['tenant_admin','platform'].includes(a.role_id))
  return (grantsOnly||props.page==='roles') && ['platform','tenant_admin'].includes(r.id)
}
function children(group:string) { return data.value.menus?.filter(m=>m.section_name===group) ?? [] }
function selected(group:string) { return children(group).filter(m=>form.value.menus.includes(m.code)).length }
function groupChange(group:string) {
  const codes = children(group).map(m=>m.code)
  form.value.menus = selected(group)===codes.length ? form.value.menus.filter(c=>!codes.includes(c))
    : [...new Set([...form.value.menus,...codes])]
}
function edit(r?:Row) {
  error.value=note.value=''
  form.value=blank()
  if (r) Object.assign(form.value,{create:false,id:r.id,label:r.label,enabled:r.enabled,category:r.category??'',
    sortOrder:r.sort_order??0,menus:data.value.grants?.filter(g=>g.role_id===r.id).map(g=>g.menu_code)??[]})
  if (props.page==='tenants') form.value.warehouse='main'
  editor.value?.showModal()
}
function close() {
  editor.value?.close()
  form.value=blank()
  error.value=''
}
async function load() {
  busy.value=true
  error.value=''
  try { data.value=await system<Data>(url) }
  catch(e) { data.value={rows:[]}; error.value=(e as Error).message }
  finally { busy.value=false }
}
async function save() {
  if (busy.value) return
  const f=form.value
  if ((!f.enabled || (props.page==='users' && f.warehouse && !f.role)) &&
    !confirm('此操作将停用记录或撤销仓库授权，确认继续？')) return
  busy.value=true
  try {
    await system(url,f)
    note.value='已保存 ' + f.label
    close()
    await load()
  } catch(e) { error.value=(e as Error).message }
  finally { busy.value=false }
}
onMounted(load)
</script>

<template>
  <section class="admin">
    <div class="toolbar">
      <input type="search" v-model="search" aria-label="搜索记录" placeholder="搜索编码、名称或记录" />
      <span>{{ logs ? '最近 200 条 · ' : '' }}{{ filtered.length }} 条</span>
      <button :disabled="busy" @click="load">刷新</button>
      <button v-if="!logs && !grantsOnly && page!=='menus'" class="primary" :disabled="busy" @click="edit()">＋ 新增</button>
    </div>
    <p v-if="page==='menus'">仅维护已注册页面的显示名称、分组、顺序与启用状态。重新登录后刷新侧栏。</p>
    <p v-if="page==='roles'">维护角色名称、状态及初始权限。已有角色授权请进入权限管理。</p>
    <p v-if="grantsOnly">按角色分配菜单权限，保存后相关账号需要重新登录。</p>
    <p v-if="note" role="status">{{ note }}</p>
    <p v-if="error" role="alert">{{ error }}</p>
    <div class="scroll">
      <table v-if="logs">
        <thead><tr><th>时间</th><th>账号</th><th>仓库</th><th>事件</th><th>对象</th><th>结果</th></tr></thead>
        <tbody><tr v-for="r in filtered" :key="r.id">
          <td>{{ r.occurred_at ? new Date(r.occurred_at).toLocaleString() : '—' }}</td><td>{{ r.actor }}</td>
          <td>{{ r.warehouse }}</td><td>{{ r.event_name }}</td><td>{{ r.target }}</td>
          <td :class="{off: !r.succeeded}">{{ r.succeeded ? '成功':'失败' }}</td>
        </tr></tbody>
      </table>
      <table v-else>
        <thead><tr><th v-if="['menus','dictionary'].includes(page)">分组</th><th>编码</th><th>名称</th>
          <th v-if="page==='menus'">权限标识 / 排序</th><th v-if="page==='users'">仓库 / 角色</th>
          <th>状态</th><th>操作</th></tr></thead>
        <tbody><tr v-for="r in filtered" :key="(r.category??'')+'/'+r.id">
          <td v-if="['menus','dictionary'].includes(page)">{{ r.category }}</td>
          <td>{{ r.id }}</td><td>{{ r.label }}</td>
          <td v-if="page==='menus'">{{ r.permission_code }} / {{ r.sort_order }}</td>
          <td v-if="page==='users'">{{ assignments(r.id).map(a=>a.warehouse+' / '+a.role_id).join('，') || '未授权' }}</td>
          <td><span class="pill" :class="{off:!r.enabled}">{{ r.enabled ? '启用':'停用' }}</span></td>
          <td><span v-if="protectedRow(r)">受保护</span><button v-else :disabled="busy" @click="edit(r)">{{ grantsOnly?'分配权限':'编辑' }}</button></td>
        </tr></tbody>
      </table>
      <p v-if="!filtered.length">{{ busy?'正在加载…':'暂无匹配记录' }}</p>
    </div>
    <dialog ref="editor" @cancel.prevent="close" @close="form.password=''">
      <form @submit.prevent="save">
        <h2>{{ form.create?'新增':'编辑' }} · {{ profile.menus.find(m=>m.code===page)?.label }}</h2>
        <label v-if="page==='dictionary'||page==='menus'">分组
          <input v-model.trim="form.category" required maxlength="64" :disabled="page==='dictionary'&&!form.create"
            :placeholder="page==='dictionary'?'如 stock_status':'菜单分组名称'" /></label>
        <label v-if="!grantsOnly">编码<input v-model.trim="form.id" required maxlength="64" pattern="[A-Za-z0-9_\-]{1,64}" :disabled="!form.create" placeholder="字母、数字、下划线或短横线" /></label>
        <strong v-if="grantsOnly">{{form.label}} · {{form.id}}</strong>
        <label v-if="!grantsOnly">名称<input v-model.trim="form.label" required :maxlength="page==='menus'?64:128" /></label>
        <label v-if="page==='menus'">排序<input type="number" v-model.number="form.sortOrder" min="0" required /></label>
        <template v-if="page==='tenants' && form.create">
          <label>初始仓库编码<input v-model.trim="form.warehouse" required maxlength="64" /></label>
          <small>新租户的管理员账号为 admin。</small>
        </template>
        <template v-if="page==='users'">
          <label>仓库授权<select v-model="form.warehouse" :required="form.create"
              @change="form.role=assignments(form.id).find(a=>a.warehouse===form.warehouse)?.role_id??''">
            <option value="">{{ form.create?'选择仓库':'保持已有授权' }}</option>
            <option v-for="w in data.warehouses" :key="w.id" :value="w.id">{{ w.label }} · {{ w.id }}</option>
          </select></label>
          <label v-if="form.warehouse">该仓角色<select v-model="form.role" :required="form.create">
            <option value="">{{ form.create?'选择角色':'撤销该仓授权' }}</option>
            <option v-for="r in data.roles" :key="r.id" :value="r.id">{{ r.label }} · {{ r.id }}</option>
          </select></label>
          <small>每次只修改所选仓库的授权。没有可选角色时，请先创建业务角色。</small>
        </template>
        <label v-if="page==='users'||(page==='tenants'&&form.create)">{{ form.create?'初始密码':'重置密码（留空不改）' }}
          <input type="password" v-model="form.password" autocomplete="new-password" minlength="12" maxlength="128" placeholder="至少 12 位" :required="form.create" />
        </label>
        <fieldset v-if="grantsOnly || (page==='roles' && form.create)">
          <legend>菜单权限 · 已选 {{ form.menus.length }}</legend>
          <div v-for="group in groups" :key="group">
            <label><input type="checkbox" :checked="selected(group)===children(group).length"
              :indeterminate="selected(group)>0 && selected(group)<children(group).length" @change="groupChange(group)" />{{ group }}</label>
            <div class="children"><label v-for="m in children(group)" :key="m.code">
              <input type="checkbox" v-model="form.menus" :value="m.code" />{{ m.label }}</label></div>
          </div>
        </fieldset>
        <label v-if="!grantsOnly && !(page==='tenants'&&form.create)"><input type="checkbox" v-model="form.enabled" />启用</label>
        <p v-if="error" role="alert">{{ error }}</p>
        <footer><button type="button" @click="close" :disabled="busy">取消</button>
          <button class="primary" :disabled="busy || ((grantsOnly||page==='roles')&&form.enabled&&!form.menus.length)">保存</button></footer>
      </form>
    </dialog>
  </section>
</template>

<style scoped>
.admin,dialog {background:white;padding:22px;border-radius:14px;border:1px solid #eee7df;color:#223341}
.toolbar,footer,.children {display:flex;gap:10px;align-items:center;flex-wrap:wrap}
.toolbar span {margin-right:auto}
p,small,.toolbar span {color:#657685}
small {line-height:1.6}
.scroll {overflow:auto;margin-top:18px;max-height:68vh}
table {width:100%;border-spacing:0;text-align:left;white-space:nowrap}
th,td {padding:13px;border-bottom:1px solid #eee}
th {position:sticky;top:0;background:#faf8f6;color:#55636e}
button,input,select {font:inherit;border-radius:7px;background:white;border:1px solid #dcdfe3;padding:9px 12px;color:inherit;max-width:100%}
button {cursor:pointer}
button:disabled {opacity:.5;cursor:default}
.primary {background:#c4540a;border-color:#c4540a;color:white}
.pill {color:#136a4a;background:#ecf8f3;border-radius:6px;padding:4px 9px}
.off,[role=alert] {color:#ae3425;background:#fff3ec}
dialog {width:min(480px,95vw);max-height:86vh}
dialog::backdrop {background:#14223263}
h2 {font-size:18px;margin:0 0 18px}
label {display:block;margin:12px 0}
label input:not([type=checkbox]),select {display:block;width:100%;margin-top:6px}
fieldset {border:1px solid #ddd;border-radius:8px;margin:15px 0}
.children {padding-left:18px;border-left:2px solid #fee2ce}
.children label {margin:3px 0}
footer {justify-content:flex-end;padding-top:12px}
</style>

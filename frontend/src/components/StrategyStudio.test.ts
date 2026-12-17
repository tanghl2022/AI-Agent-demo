import {createSSRApp} from 'vue'
import {renderToString} from 'vue/server-renderer'
import {it,expect} from 'vitest'
import Studio from './StrategyStudio.vue'
import {icons} from '../utils/navigation'

it.each([['documents','预览切片'],['strategies','设为本库默认'],['comparison','对比前三条']])('%s 切片工作区',async(page,label)=>{
  const versions=[1,2].map(rev=>({rev,title:'制度',count:1,state:'draft'}))
  const html=await renderToString(createSSRApp(Studio,{page,versions,busy:false,call:async()=>[],refresh:async()=>{}}))
  expect(html).toContain(label)
  expect(icons[page]).toBeTruthy()
  expect(html).not.toContain('确认生成草稿')
})

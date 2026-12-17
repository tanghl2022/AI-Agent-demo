import {viewSources} from './views'
export interface Menu {code: string; label: string; section: string; permission: string}
export interface Profile {
  tenant: string; tenantName: string; warehouse: string; warehouseName: string
  user: string; userName: string; role: string; roleName: string; menus: Menu[]; permissions: string[]
}

export const icons: Record<string,string> = {
  receipts:'M4 4v16h16V4 M12 2v12 M8 10l4 4 4-4',
  shipments:'M4 4v16h16V4 M12 14V2 M8 6l4-4 4 4',
  holds:'M5 10h14v11H5z M8 10V7a4 4 0 1 1 8 0v3 M12 14v3',
  batches:'M3 5h6v6H3z M15 13h6v6h-6z M9 8h9v5',
  transferlog:'M3 7h17l-4-4 M21 17H4l4 4',
  counts:'M4 3h16v18H4z M8 9h8 M8 15h4',
  ledger:'M4 3h16v18H4z M8 8h8 M8 12h8 M8 16h4',
  posting:'M4 4h16v16H4z M7 12h10 M12 7v10',
  verify:'M4 3h16v18H4z M7 12l3 3 7-7',
  activity:'M3 20h18 M6 16V9 M12 16V4 M18 16v-5',
  classification:'M3 5h18 M3 12h13 M3 19h8',
  transfers:'M3 8h17l-4-4 M21 16H4l4 4',
  reviews:'M5 3h14v18H5z M8 12l3 3 5-6',
  decisions:'M3 7h17l-4-4 M21 17H4l4 4',
  inbox:'M3 4h18v16H3z M3 13h5l2 3h4l2-3h5',
  trends:'M3 3v18h18 M6 15l4-5 4 3 7-9',
  aistatus:'M5 5h14v14H5z M9 9h6v6H9z M9 2v3 M15 2v3 M9 19v3 M15 19v3',
  history:'M3 10a9 9 0 1 1 1 7 M3 4v6h6 M12 7v5l4 2',
  bases:'M3 5h18v15H3z M8 5v15 M13 9h5 M13 13h5',
  documents:'M5 3h9l5 5v13H5z M14 3v6h5 M9 13h6 M9 17h6',
  chunks:'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',
  retrieval:'M3 10a7 7 0 1 0 14 0a7 7 0 1 0-14 0 M15 15l6 6',
  versions:'M6 3h15v15H6z M3 7v14h14 M10 10l3 3 5-6',
  usage:'M3 3v18h18 M7 16l4-6 4 2 5-8',
  tenants:'M3 21h18 M6 21V3h12v18 M10 8h4 M10 12h4 M10 16h4',
  warehouses:'M2 21V8l10-5 10 5v13z M6 21V11h12v10 M6 15h12',
  users:'M12 3a4 4 0 1 0 .01 0 M4 21a8 8 0 0 1 16 0Z',
  roles:'M4 12a5 5 0 1 0 10 0 5 5 0 1 0-10 0 M14 12h8v4 M18 12v3',
  menus:'M3 5h4v4H3z M11 7h10 M3 15h4v4H3z M11 17h10',
  dictionary:'M4 3h16v18H4z M8 3v18 M12 8h4 M12 13h4',
  operations:'M4 3h16v18H4z M8 8h8 M8 12h8 M8 16h4',
  logins:'M12 3h9v18h-9 M2 12h13 M10 7l5 5-5 5',
  home:'M3 10 12 3l9 7v11h-7v-7h-4v7H3Z',
  alerts:'M4 18h16l-2-4V9a6 6 0 0 0-12 0v5z M10 21h4',
  slow:'M12 3a9 9 0 1 0 .01 0 M12 7v6l4 2',
  supply:'M2 6h12v11H2z M14 10h5l3 4v3h-8 M5 17a2 2 0 1 0 4 0 M16 17a2 2 0 1 0 4 0',
  report:'M3 3v18h18 M7 16v-5 M12 16V5 M17 16V8',
  chat:'M3 4h18v13H9l-6 4z M7 9h10 M7 13h5',
  knowledge:'M12 6Q7 3 2 5v14q5-2 10 1 5-3 10-1V5q-5-2-10 1v14',
  access:'M12 2 3 6v5q0 7 9 11 9-4 9-11V6z M8 12l3 3 5-6',
  monitor:'M2 4h20v14H2z M8 21h8 M5 11h4l2-4 3 8 2-4h3',
  request:'M4 3h16v18H4z M8 12h8 M12 8v8',
  approval:'M4 3h16v18H4z M8 12l3 3 6-7'
}

icons.simulation=icons.trends
icons.faq=icons.chat
icons.vectors=icons.activity
icons.evaluation=icons.verify
icons.permissions=icons.access
icons.parameters=icons.menus
icons.strategies=icons.chunks
icons.comparison=icons.retrieval
for(const [code,parent] of Object.entries(viewSources)) icons[code]=icons[parent]

export function authorizedMenus(profile: Profile) {
  return profile.menus.filter(m => Object.hasOwnProperty.call(icons, m.code)
    && profile.permissions.includes(m.permission)
    && (m.code !== 'freezes' || profile.permissions.some(p => p === 'freeze:request' || p === 'freeze:approve'))
    && (!['transferlog','executed'].includes(m.code) || profile.permissions.some(p => p === 'transfer:request' || p === 'transfer:approve')))
}
export function activeMenu(menus: Menu[], hash: string) {
  const code = hash.replace(/^#\/?/, '')
  return menus.find(m => m.code === code) ?? menus[0]
}

export const viewSources:Record<string,string>={
  areas:'ledger',
  shelves:'ledger',
  cells:'ledger',
  boxes:'ledger',
  materials:'ledger',
  receiptlines:'receipts',
  putaway:'receipts',
  shipmentlines:'shipments',
  picking:'shipments',
  stocks:'ledger',
  cellstock:'ledger',
  lotstock:'batches',
  boxstock:'ledger',
  movements:'ledger',
  freezes:'ledger',
  executed:'transferlog',
  countplan:'counts',
  countorders:'counts',
  allocation:'decisions'
}
export const viewCodes=Object.keys(viewSources)

import type { Fulfilment, ListingType, PricingUnit } from '../types/catalog'

const rupees = new Intl.NumberFormat('en-IN', {
  style: 'currency',
  currency: 'INR',
  maximumFractionDigits: 2,
  minimumFractionDigits: 0,
})

export function formatPrice(amount: string | number): string {
  return rupees.format(Number(amount))
}

const UNIT_SUFFIX: Record<PricingUnit, string> = {
  FIXED: '',
  PER_HOUR: ' / hour',
  PER_DAY: ' / day',
}

/** Products show the price; services show a starting price with its unit. */
export function formatListingPrice(price: string, pricingUnit: PricingUnit | null): string {
  if (pricingUnit === null) return formatPrice(price)
  return `From ${formatPrice(price)}${UNIT_SUFFIX[pricingUnit]}`
}

/** "Pickup" means different things for a product and a service. */
export function fulfilmentLabel(option: Fulfilment, type: ListingType): string {
  switch (option) {
    case 'pickup':
      return type === 'PRODUCT' ? 'Pickup' : "At the creator's place"
    case 'creator_delivery':
      return 'Delivered by the creator'
    case 'creator_travel':
      return 'Creator comes to you'
    case 'courier':
      return 'Courier'
    case 'online':
      return 'Online / remote'
  }
}

export function creatorPlace(creator: { area: string; city: string }): string {
  return [creator.area, creator.city].filter(Boolean).join(', ')
}

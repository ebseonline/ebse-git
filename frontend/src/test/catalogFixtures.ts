import type { Category, ListingCard, ListingDetail, MyListing, Page } from '../types/catalog'

export const categories: Category[] = [
  {
    name: 'Handmade',
    slug: 'handmade',
    kind: 'PRODUCT',
    is_featured: true,
    children: [{ name: 'Crochet', slug: 'crochet', kind: 'PRODUCT' }],
  },
  { name: 'Mehndi', slug: 'mehndi', kind: 'SERVICE', is_featured: true, children: [] },
]

const creator = {
  slug: 'asha-studio',
  display_name: 'Asha Studio',
  photo: null,
  is_verified: true,
  area: 'Kakkanad',
  city: 'Kochi',
  is_accepting_orders: true,
}

export function productCard(overrides: Partial<ListingCard> = {}): ListingCard {
  return {
    slug: 'crochet-teddy-1a2b3c4d',
    listing_type: 'PRODUCT',
    title: 'Crochet Teddy',
    price: '450.00',
    pricing_unit: null,
    is_customisable: true,
    is_featured: false,
    cover: 'http://api.test/media/teddy_thumb.jpg',
    category: { name: 'Crochet', slug: 'crochet', parent: { name: 'Handmade', slug: 'handmade', kind: 'PRODUCT' } },
    creator,
    fulfilment: ['pickup', 'courier'],
    distance_km: null,
    published_at: '2026-10-09T10:00:00Z',
    ...overrides,
  }
}

export function serviceCard(overrides: Partial<ListingCard> = {}): ListingCard {
  return {
    ...productCard(),
    slug: 'bridal-mehndi-5e6f7a8b',
    listing_type: 'SERVICE',
    title: 'Bridal Mehndi',
    price: '2000.00',
    pricing_unit: 'PER_HOUR',
    is_customisable: false,
    cover: null,
    category: { name: 'Mehndi', slug: 'mehndi', parent: null },
    fulfilment: ['creator_travel', 'online'],
    ...overrides,
  }
}

export function page<T>(results: T[], count = results.length): Page<T> {
  return { count, next: null, previous: null, results }
}

export function productDetail(overrides: Partial<ListingDetail> = {}): ListingDetail {
  const { cover: _cover, ...card } = productCard()
  void _cover
  return {
    ...card,
    description: 'Soft handmade teddy.',
    images: [
      { id: 'i1', image: 'http://api.test/media/a.jpg', thumbnail: 'http://api.test/media/a_thumb.jpg' },
      { id: 'i2', image: 'http://api.test/media/b.jpg', thumbnail: 'http://api.test/media/b_thumb.jpg' },
    ],
    service_radius_km: 15,
    product: { quantity: 5, delivery_charge: '60.00', is_customisable: true, customisation_details: 'Any colour.', preparation_days: 3 },
    service: null,
    ...overrides,
  }
}

export function myListing(overrides: Partial<MyListing> = {}): MyListing {
  return {
    id: '11111111-1111-1111-1111-111111111111',
    slug: 'crochet-teddy-1a2b3c4d',
    listing_type: 'PRODUCT',
    status: 'DRAFT',
    title: 'Crochet Teddy',
    description: 'Soft handmade teddy.',
    price: '450.00',
    category: { name: 'Crochet', slug: 'crochet', parent: { name: 'Handmade', slug: 'handmade', kind: 'PRODUCT' } },
    offers_pickup: true,
    offers_creator_delivery: false,
    offers_creator_travel: false,
    offers_courier: false,
    offers_online: false,
    images: [],
    product: { quantity: 5, delivery_charge: null, is_customisable: false, customisation_details: '', preparation_days: null },
    service: null,
    is_featured: false,
    moderation_note: '',
    published_at: null,
    created_at: '2026-10-09T10:00:00Z',
    updated_at: '2026-10-09T10:00:00Z',
    ...overrides,
  }
}

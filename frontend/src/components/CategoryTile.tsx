import { Link } from 'react-router-dom'

import type { Category } from '../types/catalog'

const KIND_LABEL = { PRODUCT: 'Products', SERVICE: 'Services', BOTH: 'Products & services' } as const

export function CategoryTile({ category }: { category: Category }) {
  return (
    <Link to={`/explore?category=${category.slug}`} className="category-tile">
      <span className="category-tile-initial" aria-hidden="true">
        {category.name.charAt(0)}
      </span>
      <span className="category-tile-name">{category.name}</span>
      <span className="category-tile-kind">{KIND_LABEL[category.kind]}</span>
    </Link>
  )
}

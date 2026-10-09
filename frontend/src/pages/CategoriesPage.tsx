import { Link } from 'react-router-dom'

import { PageLoader } from '../components/PageLoader'
import { EmptyState, ErrorState } from '../components/States'
import { useAsync } from '../hooks/useAsync'
import { getCategories } from '../services/catalog'
import type { Category } from '../types/catalog'

function CategoryGroup({ title, categories }: { title: string; categories: Category[] }) {
  if (categories.length === 0) return null
  return (
    <section className="category-group" aria-label={title}>
      <h2>{title}</h2>
      <div className="category-list">
        {categories.map((category) => (
          <div key={category.slug} className="category-block">
            <h3>
              <Link to={`/explore?category=${category.slug}`}>{category.name}</Link>
            </h3>
            {category.children.length > 0 && (
              <ul>
                {category.children.map((child) => (
                  <li key={child.slug}>
                    <Link to={`/explore?category=${child.slug}`}>{child.name}</Link>
                  </li>
                ))}
              </ul>
            )}
          </div>
        ))}
      </div>
    </section>
  )
}

export function CategoriesPage() {
  const { data, error, reload } = useAsync('categories', getCategories)

  if (error) return <ErrorState message={error.message} onRetry={reload} />
  if (!data) return <PageLoader />

  return (
    <section className="page">
      <h1>All categories</h1>
      {data.length === 0 ? (
        <EmptyState title="No categories yet" />
      ) : (
        <>
          <CategoryGroup title="Products" categories={data.filter((c) => c.kind !== 'SERVICE')} />
          <CategoryGroup title="Services" categories={data.filter((c) => c.kind !== 'PRODUCT')} />
        </>
      )}
    </section>
  )
}

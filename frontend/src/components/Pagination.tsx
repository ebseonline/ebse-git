interface Props {
  page: number
  pageSize: number
  count: number
  onChange: (page: number) => void
}

export function Pagination({ page, pageSize, count, onChange }: Props) {
  const pages = Math.max(1, Math.ceil(count / pageSize))
  if (pages <= 1) return null

  return (
    <nav className="pagination" aria-label="Pages">
      <button type="button" className="button button-secondary" onClick={() => onChange(page - 1)} disabled={page <= 1}>
        Previous
      </button>
      <span aria-current="page">
        Page {page} of {pages}
      </span>
      <button type="button" className="button button-secondary" onClick={() => onChange(page + 1)} disabled={page >= pages}>
        Next
      </button>
    </nav>
  )
}

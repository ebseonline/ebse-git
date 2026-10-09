/** Shown for approved creators (Approved = Verified Creator). `compact` shows the tick only. */
export function VerifiedBadge({ compact = false }: { compact?: boolean }) {
  return (
    <span
      className={`verified-badge${compact ? ' verified-badge-compact' : ''}`}
      title="Verified Creator: approved by EBSE"
    >
      <svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true">
        <path
          fill="currentColor"
          d="M8 0l1.9 1.4 2.3-.1.7 2.2 1.9 1.4-.8 2.1.8 2.1-1.9 1.4-.7 2.2-2.3-.1L8 16l-1.9-1.4-2.3.1-.7-2.2L1.2 11l.8-2.1L1.2 6.8l1.9-1.4.7-2.2 2.3.1L8 0zm-1 10.6l4.5-4.5-1.1-1.1L7 8.4 5.6 7 4.5 8.1 7 10.6z"
        />
      </svg>
      {compact ? <span className="visually-hidden">Verified Creator</span> : 'Verified Creator'}
    </span>
  )
}

import { useState } from 'react'
import { Link } from 'react-router-dom'

import { Photo } from '../components/Photo'
import { Alert } from '../components/Alert'
import { EmptyState, ErrorState } from '../components/States'
import { useAsync } from '../hooks/useAsync'
import { parseApiError } from '../services/errors'
import { getCart, removeCartItem, updateCartItem } from '../services/orders'
import type { Cart, CartItem } from '../types/orders'
import { formatPrice } from '../utils/format'

function ItemRow({ item, onCart }: { item: CartItem; onCart: (cart: Cart) => void }) {
  const [problem, setProblem] = useState<string | null>(null)
  const change = async (action: () => Promise<Cart>) => {
    setProblem(null)
    try {
      onCart(await action())
    } catch (error) {
      setProblem(parseApiError(error).message)
    }
  }
  const max = Math.max(1, Math.min(item.listing.stock, 100))
  return (
    <li className="cart-item">
      <Photo
        src={item.listing.image}
        className="cart-item-image"
        width={64}
        height={64}
        fallback={<span className="cart-item-image" aria-hidden="true" />}
      />
      <div className="cart-item-main">
        <Link to={`/l/${item.listing.slug}`}>{item.listing.title}</Link>
        <span className="muted">{formatPrice(item.listing.price)} each</span>
        {!item.listing.is_available && <span className="tag tag-warning">Not available right now</span>}
        {problem && <span className="field-error">{problem}</span>}
      </div>
      <label className="cart-item-qty">
        <span className="visually-hidden">Quantity of {item.listing.title}</span>
        <select
          value={item.quantity}
          onChange={(event) => change(() => updateCartItem(item.id, Number(event.target.value)))}
        >
          {Array.from({ length: Math.max(max, item.quantity) }, (_, i) => i + 1).map((n) => (
            <option key={n} value={n}>
              {n}
            </option>
          ))}
        </select>
      </label>
      <strong className="cart-item-amount">{formatPrice(item.amount)}</strong>
      <button
        type="button"
        className="button button-ghost button-small"
        onClick={() => change(() => removeCartItem(item.id))}
      >
        Remove
      </button>
    </li>
  )
}

export function CartPage() {
  const { data, error, reload } = useAsync('cart', getCart)
  const [updated, setUpdated] = useState<Cart | null>(null)
  const cart = updated ?? data

  if (error) return <ErrorState message={error.message} onRetry={reload} />
  if (!cart) return <p className="page muted">Loading your cart…</p>

  return (
    <section className="page narrow-page">
      <div className="page-heading">
        <h1>Cart</h1>
        <Link to="/orders">My orders</Link>
      </div>
      {cart.groups.length === 0 ? (
        <EmptyState title="Your cart is empty">
          <p>
            <Link to="/explore">Explore products</Link>
          </p>
        </EmptyState>
      ) : (
        <>
          {cart.groups.length > 1 && (
            <Alert tone="info">
              Your cart has products from {cart.groups.length} creators. Each creator is checked out and paid
              separately.
            </Alert>
          )}
          {cart.groups.map((group) => {
            const blocked = group.items.some((item) => !item.listing.is_available)
            return (
              <section
                key={group.creator.slug}
                className="card cart-group"
                aria-label={`From ${group.creator.display_name}`}
              >
                <h2>
                  From <Link to={`/c/${group.creator.slug}`}>{group.creator.display_name}</Link>
                </h2>
                <ul className="cart-items">
                  {group.items.map((item) => (
                    <ItemRow key={item.id} item={item} onCart={setUpdated} />
                  ))}
                </ul>
                <div className="cart-group-foot">
                  <span>
                    Items: <strong>{formatPrice(group.subtotal)}</strong>
                    <span className="muted"> · delivery and EBSE fee at checkout</span>
                  </span>
                  {blocked ? (
                    <span className="muted">Remove unavailable items to check out.</span>
                  ) : (
                    <Link to={`/checkout?creator=${group.creator.slug}`} className="button">
                      Check out
                    </Link>
                  )}
                </div>
              </section>
            )
          })}
        </>
      )}
    </section>
  )
}

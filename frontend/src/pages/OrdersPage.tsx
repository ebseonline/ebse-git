import { Link } from 'react-router-dom'

import { EmptyState, ErrorState } from '../components/States'
import { useAsync } from '../hooks/useAsync'
import { getMyOrders, getReceivedOrders } from '../services/orders'
import type { Order } from '../types/orders'
import { formatPrice } from '../utils/format'
import { formatDate, ORDER_STATUS, orderLineText } from '../utils/marketplace'

function OrderRow({ order, asCreator }: { order: Order; asCreator: boolean }) {
  const status = ORDER_STATUS[order.status]
  const items = order.lines.filter((line) => line.kind === 'ITEM' || line.kind === 'BASE')
  const title = order.quotation ? order.quotation.title : items.map(orderLineText).join(', ')
  return (
    <li>
      <Link to={asCreator ? `/creator/orders/${order.id}` : `/orders/${order.id}`} className="request-row">
        <span className="request-row-main">
          <strong>{title || `Order ${order.number}`}</strong>
          <span className="muted">
            {asCreator ? order.customer_name : order.creator.display_name} · {order.number} ·{' '}
            {formatDate(order.created_at)}
          </span>
        </span>
        <span className="request-row-side">
          <span className={`tag ${status.tone}`}>{asCreator ? status.creator : status.customer}</span>
          <span className="muted">{formatPrice(asCreator ? order.subtotal : order.total)}</span>
        </span>
      </Link>
    </li>
  )
}

function OrderList({ asCreator }: { asCreator: boolean }) {
  const { data, error, reload } = useAsync(
    asCreator ? 'orders-received' : 'my-orders',
    asCreator ? getReceivedOrders : getMyOrders,
  )
  if (error) return <ErrorState message={error.message} onRetry={reload} />
  if (!data) return <p className="muted">Loading orders…</p>
  if (data.length === 0) {
    return asCreator ? (
      <EmptyState title="No orders yet">
        <p>Paid orders for your products and services appear here.</p>
      </EmptyState>
    ) : (
      <EmptyState title="You haven't ordered anything yet">
        <p>
          <Link to="/explore">Explore products and services</Link>
        </p>
      </EmptyState>
    )
  }
  return (
    <ul className="request-list">
      {data.map((order) => (
        <OrderRow key={order.id} order={order} asCreator={asCreator} />
      ))}
    </ul>
  )
}

export function MyOrdersPage() {
  return (
    <section className="page narrow-page">
      <div className="page-heading">
        <h1>My orders</h1>
        <Link to="/cart">Cart</Link>
      </div>
      <OrderList asCreator={false} />
    </section>
  )
}

export function ReceivedOrdersPage() {
  return (
    <section className="page narrow-page">
      <div className="page-heading">
        <h1>Orders received</h1>
        <Link to="/creator">Creator dashboard</Link>
      </div>
      <p className="muted">Orders appear here once the customer has paid.</p>
      <OrderList asCreator />
    </section>
  )
}

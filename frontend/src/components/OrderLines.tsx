import { Link } from 'react-router-dom'

import type { OrderLine } from '../types/orders'
import { formatPrice } from '../utils/format'
import { orderLineText } from '../utils/marketplace'

interface Props {
  lines: OrderLine[]
  platformFee: string
  total: string
}

/** Items and charges, EBSE's fee as its own line, and the total. Every amount comes from the API. */
export function OrderLines({ lines, platformFee, total }: Props) {
  return (
    <table className="quotation-lines order-lines">
      <tbody>
        {lines.map((line, index) => (
          <tr key={index}>
            <th scope="row">
              {line.kind === 'ITEM' && line.listing ? (
                <Link to={`/l/${line.listing.slug}`}>{orderLineText(line)}</Link>
              ) : (
                orderLineText(line)
              )}
              {line.kind === 'ITEM' && (line.quantity > 1 || line.unit_label) && (
                <small>
                  {formatPrice(line.unit_price)}
                  {line.unit_label ? ` per ${line.unit_label}` : ' each'}
                </small>
              )}
            </th>
            <td>{formatPrice(line.amount)}</td>
          </tr>
        ))}
        <tr>
          <th scope="row">
            EBSE fee
            <small>A small fixed fee per order that keeps EBSE running.</small>
          </th>
          <td>{formatPrice(platformFee)}</td>
        </tr>
      </tbody>
      <tfoot>
        <tr>
          <th scope="row">Total</th>
          <td>{formatPrice(total)}</td>
        </tr>
      </tfoot>
    </table>
  )
}

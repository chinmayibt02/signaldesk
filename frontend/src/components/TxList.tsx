import type { Transaction } from '../api/types'
import { inr } from '../api/client'

type Props = {
  transactions: Transaction[]
}

export function TxList({ transactions }: Props) {
  if (!transactions.length) {
    return <div className="empty-state">No paper transactions yet.</div>
  }

  return (
    <ul className="tx-list">
      {transactions.slice(0, 8).map((tx, index) => {
        const ticker = tx.ticker || tx.symbol || 'TX'
        const side = (tx.side || '').toLowerCase()
        const qty = tx.quantity || tx.qty || ''
        const price = tx.price || ''
        const reason = tx.reason || tx.status || ''
        const amount = Number(price) * Number(qty || 0)
        const pos = side === 'sell'
        return (
          <li className="tx-item" key={`${ticker}-${index}`}>
            <div className="tx-icon">{ticker.slice(0, 2).toUpperCase()}</div>
            <div className="tx-meta">
              <strong>
                {side ? `${side.toUpperCase()} ` : ''}
                {ticker}
              </strong>
              <span>
                {qty ? `${qty} shares` : 'Order'}
                {reason ? ` · ${reason.replace(/_/g, ' ')}` : ''}
              </span>
            </div>
            <div className={`tx-amount${pos ? ' pos' : ''}`}>
              {Number.isFinite(amount) && amount > 0 ? inr(amount) : '—'}
            </div>
          </li>
        )
      })}
    </ul>
  )
}

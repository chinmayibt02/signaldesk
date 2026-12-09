import type { Holding } from '../api/types'

type Props = {
  holdings: Holding[]
  portfolioValue: number
}

export function HoldingsBars({ holdings, portfolioValue }: Props) {
  if (!holdings.length) {
    return <div className="empty-state">No holdings. Cash is the full paper account.</div>
  }

  const rows = holdings
    .map((item) => {
      const mark = Number(item.mark || item.average_price || 0)
      const value = mark * item.quantity
      const weight = portfolioValue > 0 ? value / portfolioValue : 0
      return { ...item, value, weight }
    })
    .sort((a, b) => b.weight - a.weight)

  const max = Math.max(...rows.map((row) => row.weight), 0.01)

  return (
    <div className="bar-rows">
      {rows.map((row, index) => (
        <div className="bar-row" key={row.ticker}>
          <span>{row.ticker.replace('.NS', '')}</span>
          <div className="bar-track">
            <div
              className={`bar-fill${index === 0 ? ' accent' : ''}`}
              style={{ width: `${(row.weight / max) * 100}%` }}
            />
          </div>
          <strong>{`${(row.weight * 100).toFixed(0)}%`}</strong>
        </div>
      ))}
    </div>
  )
}

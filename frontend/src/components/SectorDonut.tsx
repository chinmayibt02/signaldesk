import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip } from 'recharts'

const COLORS = ['#c6f04d', '#16382c', '#7aa6a0', '#f0c24b', '#5c6760', '#9fd36a']

type Props = {
  allocation: Record<string, number>
  centerLabel?: string
}

export function SectorDonut({ allocation, centerLabel }: Props) {
  const data = Object.entries(allocation).map(([name, value]) => ({
    name,
    value: Math.max(value, 0),
  }))
  const total = data.reduce((sum, item) => sum + item.value, 0)

  if (!data.length || total <= 0) {
    return <div className="empty-state">No sector allocation yet. Place a paper buy to populate this chart.</div>
  }

  return (
    <div style={{ width: '100%', height: 220, position: 'relative' }}>
      <ResponsiveContainer>
        <PieChart>
          <Pie
            data={data}
            dataKey="value"
            nameKey="name"
            innerRadius={58}
            outerRadius={82}
            paddingAngle={3}
            stroke="none"
          >
            {data.map((entry, index) => (
              <Cell key={entry.name} fill={COLORS[index % COLORS.length]} />
            ))}
          </Pie>
          <Tooltip
            formatter={(value) =>
              typeof value === 'number' ? `${(value * 100).toFixed(1)}%` : String(value ?? '')
            }
          />
        </PieChart>
      </ResponsiveContainer>
      <div
        style={{
          position: 'absolute',
          inset: 0,
          display: 'grid',
          placeItems: 'center',
          pointerEvents: 'none',
          textAlign: 'center',
        }}
      >
        <div>
          <div className="metric-label">Allocated</div>
          <div style={{ fontWeight: 800, fontSize: '1.15rem' }}>
            {centerLabel ?? `${(total * 100).toFixed(0)}%`}
          </div>
        </div>
      </div>
    </div>
  )
}

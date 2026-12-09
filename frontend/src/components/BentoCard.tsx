import type { CSSProperties, ReactNode } from 'react'

type Props = {
  children: ReactNode
  className?: string
  lime?: boolean
  style?: CSSProperties
}

export function BentoCard({ children, className = '', lime = false, style }: Props) {
  return (
    <section className={`bento-card${lime ? ' lime' : ''} ${className}`.trim()} style={style}>
      {children}
    </section>
  )
}

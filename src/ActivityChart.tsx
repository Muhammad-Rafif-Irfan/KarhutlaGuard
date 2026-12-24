import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'

type ActivityPoint = { name: string; value: number }

type ActivityChartProps = { data: ActivityPoint[] }

export function ActivityChart({ data }: ActivityChartProps) {
  return (
    <div className="recharts-wrap">
      <div className="recharts-canvas" role="img" aria-label="Synthetic activity index chart">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={data} margin={{ top: 12, right: 18, left: -18, bottom: 8 }}>
            <CartesianGrid stroke="#edf1ed" vertical={false} />
            <XAxis dataKey="name" tick={{ fill: '#89958b', fontSize: 10 }} axisLine={{ stroke: '#edf1ed' }} tickLine={false} />
            <YAxis domain={[0, 0.8]} ticks={[0, 0.2, 0.4, 0.6, 0.8]} tick={{ fill: '#a2aba3', fontSize: 9 }} axisLine={false} tickLine={false} />
            <Tooltip formatter={(value) => [Number(value).toFixed(2), 'Arbitrary index']} />
            <Bar dataKey="value" fill="#89a887" radius={[4, 4, 0, 0]} maxBarSize={34} />
          </BarChart>
        </ResponsiveContainer>
      </div>
      <p className="activity-note">Arbitrary unitless fixture values; not observations, probabilities, or risk scores.</p>
    </div>
  )
}

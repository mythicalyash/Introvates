export function Skeleton({
  rows = 3,
  compact = false,
}: {
  rows?: number
  compact?: boolean
}) {
  const rowKeys = Array.from({ length: rows }, (_, idx) => idx)
  return (
    <div
      className={`animate-pulse space-y-3 ${compact ? 'py-2' : 'py-4'}`}
      aria-busy="true"
      aria-label="Loading"
    >
      <div className="h-4 w-1/3 rounded-md bg-stone-200/80" />
      {rowKeys.map((k) => (
        <div
          key={k}
          className={`rounded-lg bg-stone-200/60 ${compact ? 'h-3' : 'h-7'}`}
        />
      ))}
    </div>
  )
}

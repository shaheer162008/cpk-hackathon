/** Counts compared by length, largest first. */
export function Bars({ rows, empty }: { rows: { name: string; count: number }[]; empty: string }) {
  const most = Math.max(1, ...rows.map((r) => r.count));
  if (rows.length === 0) return <p className="p-4 text-sm text-muted-foreground">{empty}</p>;
  return (
    <ul className="scroll-quiet grid min-h-0 grid-cols-[max-content_minmax(3rem,1fr)_max-content] items-center gap-x-4 gap-y-2.5 p-4 text-sm">
      {rows.map(({ name, count }) => (
        <li key={name} className="col-span-3 grid grid-cols-subgrid items-center">
          <span>{name}</span>
          <span className="h-1.5 overflow-hidden rounded-full bg-muted">
            <span
              className="block h-full rounded-full bg-black transition-[width] duration-300 ease-out"
              style={{ width: `${(count / most) * 100}%` }}
            />
          </span>
          <span className="text-right font-medium tabular-nums">{count}</span>
        </li>
      ))}
    </ul>
  );
}

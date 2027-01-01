interface ModeBadgeProps {
  simulated: boolean;
  provider: string;
}

export function ModeBadge({ simulated, provider }: ModeBadgeProps) {
  if (simulated) {
    return (
      <span
        data-testid="mode-badge"
        className="inline-flex items-center gap-2 rounded-full border border-amber-400/50 bg-amber-500/20 px-3 py-1 text-xs font-semibold tracking-wide text-amber-200"
      >
        <span className="h-2 w-2 rounded-full bg-amber-400" aria-hidden="true" />
        DEMO MODE – simulated ({provider})
      </span>
    );
  }
  return (
    <span
      data-testid="mode-badge"
      className="inline-flex items-center gap-2 rounded-full border border-emerald-400/50 bg-emerald-500/15 px-3 py-1 text-xs font-semibold tracking-wide text-emerald-200"
    >
      <span className="h-2 w-2 rounded-full bg-emerald-400" aria-hidden="true" />
      LOCAL – live Docker ({provider})
    </span>
  );
}

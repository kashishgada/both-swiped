"use client";

/*
 * A tappable chip multi-select, used for both languages and genres on the setup
 * screen. Generic over the id type (string for language codes, number for genre
 * ids) so one component serves both without duplication.
 *
 * Big touch targets and wrapping rows: this is the main thing a thumb interacts
 * with on the setup screen, so chips are generously sized for phones.
 */
export function MultiSelectChips<Id extends string | number>({
  options,
  selected,
  onToggle,
}: {
  options: { id: Id; label: string }[];
  selected: Set<Id>;
  onToggle: (id: Id) => void;
}) {
  return (
    <div className="flex flex-wrap gap-2">
      {options.map((option) => {
        const isOn = selected.has(option.id);
        return (
          <button
            key={String(option.id)}
            type="button"
            aria-pressed={isOn}
            onClick={() => onToggle(option.id)}
            className={
              "rounded-full border px-4 py-2 text-sm font-medium transition " +
              "active:scale-95 " +
              (isOn
                ? "border-rose bg-rose text-white shadow-sm shadow-rose/30"
                : "border-ink/15 bg-surface/70 text-ink hover:border-rose/50")
            }
          >
            {option.label}
          </button>
        );
      })}
    </div>
  );
}

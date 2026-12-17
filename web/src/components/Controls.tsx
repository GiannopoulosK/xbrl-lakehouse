import { FIRST_YEAR } from "../lib/hooks";

/** A few exclusive choices, shown side by side. */
export function Segmented<T extends string>({
  label,
  value,
  options,
  onChange,
}: {
  label: string;
  value: T;
  options: readonly (readonly [T, string])[];
  onChange: (value: T) => void;
}) {
  return (
    <fieldset className="field segmented">
      <legend>{label}</legend>
      <div>
        {options.map(([option, text]) => (
          <button
            key={option}
            type="button"
            aria-pressed={option === value}
            onClick={() => onChange(option)}
          >
            {text}
          </button>
        ))}
      </div>
    </fieldset>
  );
}

export function YearsControl({
  value,
  onChange,
}: {
  value: string | null;
  onChange: (value: string | null) => void;
}) {
  return (
    <Segmented
      label="Fiscal years"
      value={value === "all" ? "all" : "recent"}
      options={[
        ["recent", `Since ${FIRST_YEAR}`],
        ["all", "All"],
      ]}
      onChange={(next) => onChange(next === "all" ? "all" : null)}
    />
  );
}
